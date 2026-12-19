"""Coleta as liquidações e pagamentos dos empenhos da ferramenta nos arquivos de dados abertos do
Portal da Transparência (download diário, sem chave de API).

Uso: python3 -I portal_coletor.py <data/pregoes.json> <estado_portal.json> [dias]

- Baixa os pacotes diários de "Documentos de empenho, liquidação e pagamento"
  (https://portaldatransparencia.gov.br/download-de-dados/despesas/AAAAMMDD) dos dias ainda não lidos
  (no máximo [dias], padrão 10), um de cada vez, para um arquivo temporário que é apagado em seguida.
- Lê só: Liquidacao, Liquidacao_EmpenhosImpactados, Pagamento e Pagamento_EmpenhosImpactados,
  e guarda apenas o que se refere aos empenhos da ferramenta.
- Acrescenta ao estado (mesmo formato do portal.py): {NE: {"rel": [[data, fase, documento, valor]], "obs": "..."}}
  e registra em "_dias" os dias já processados.
Os nomes das colunas são localizados por palavras-chave, para tolerar pequenas mudanças de layout.
Fonte não essencial: se o download falhar, o script termina sem erro e informa o motivo.
"""
import csv, io, json, os, re, sys, tempfile, time, unicodedata, urllib.request, urllib.error, zipfile
from datetime import date, timedelta

URL = 'https://portaldatransparencia.gov.br/download-de-dados/despesas/%s'
csv.field_size_limit(10 ** 8)


def norm(s):
    s = unicodedata.normalize('NFKD', s or '').encode('ascii', 'ignore').decode().lower()
    return re.sub(r'[^a-z0-9]+', ' ', s).strip()


def col(header, *palavras, evitar=()):
    for i, h in enumerate(header):
        n = norm(h)
        if all(p in n for p in palavras) and not any(e in n for e in evitar):
            return i
    return None


def baixar(dia, destino):
    req = urllib.request.Request(URL % dia, headers={'User-Agent': 'Mozilla/5.0 (DIPA-UFPB ferramenta de pregoes)'})
    with urllib.request.urlopen(req, timeout=600) as r, open(destino, 'wb') as f:
        ctype = r.headers.get('Content-Type', '')
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    with open(destino, 'rb') as f:
        if f.read(2) != b'PK':
            raise ValueError(f'resposta não é um arquivo zip ({ctype or "sem tipo"}); o site pode ter pedido verificação')


def ler(z, sufixo):
    nome = next((n for n in z.namelist() if n.lower().endswith(sufixo.lower() + '.csv')), None)
    if not nome:
        return None, iter(())
    f = io.TextIOWrapper(z.open(nome), encoding='latin-1', newline='')
    rd = csv.reader(f, delimiter=';', quotechar='"')
    return next(rd, []), rd


def processar(caminho, nes, EST):
    z = zipfile.ZipFile(caminho)
    achados = {'liq': 0, 'pag': 0}
    for fase, base in (('Liquidação', 'Liquidacao'), ('Pagamento', 'Pagamento')):
        # empenhos impactados: documento -> empenhos da ferramenta
        h, rd = ler(z, f'_{base}_EmpenhosImpactados')
        if h is None:
            raise ValueError(f'arquivo {base}_EmpenhosImpactados ausente no pacote')
        c_doc = col(h, 'codigo', base.lower()[:5])
        c_ne = col(h, 'codigo', 'empenho')
        c_val = col(h, 'valor')
        if c_doc is None or c_ne is None:
            raise ValueError(f'colunas não reconhecidas em {base}_EmpenhosImpactados: {h[:6]}')
        doc_ne = {}
        for row in rd:
            if len(row) <= max(c_doc, c_ne):
                continue
            ne = row[c_ne].strip()
            if ne in nes:
                doc_ne.setdefault(row[c_doc].strip(), []).append((ne, row[c_val].strip() if c_val is not None and c_val < len(row) else ''))
        if not doc_ne:
            continue
        # documentos: data e observação
        h, rd = ler(z, f'_{base}')
        c_doc2 = col(h, 'codigo', base.lower()[:5], evitar=('resumido',)) if h else None
        c_dt = col(h, 'data', 'emissao') if h else None
        c_obs = col(h, 'observ') if h else None
        if c_doc2 is None or c_dt is None:
            raise ValueError(f'colunas não reconhecidas em {base}: {(h or [])[:6]}')
        for row in rd:
            if len(row) <= max(c_doc2, c_dt):
                continue
            doc = row[c_doc2].strip()
            if doc not in doc_ne:
                continue
            dt = row[c_dt].strip()[:10]
            obs = row[c_obs].strip() if c_obs is not None and c_obs < len(row) else ''
            for ne, val in doc_ne[doc]:
                x = EST.setdefault(ne, {'rel': [], 'obs': ''})
                if not any(r[2] == doc for r in x['rel']):
                    x['rel'].append([dt, fase, doc, val])
                    achados['liq' if fase == 'Liquidação' else 'pag'] += 1
                if fase == 'Pagamento' and obs and obs not in x['obs']:
                    x['obs'] = (x['obs'] + ' | ' + obs).strip(' |')
    return achados


def main():
    preg_p, est_p = sys.argv[1:3]
    max_dias = int(sys.argv[3]) if len(sys.argv) > 3 else 10
    R = json.load(open(preg_p, encoding='utf-8'))
    nes = {e['ne'] for r in R for e in r.get('empenhos', [])}
    try:
        EST = json.load(open(est_p, encoding='utf-8'))
    except FileNotFoundError:
        EST = {}
    feitos = set(EST.get('_dias', []))
    hoje = date.today()
    pendentes = [(hoje - timedelta(days=k)).strftime('%Y%m%d') for k in range(max_dias + 3, 0, -1)]
    pendentes = [d for d in pendentes if d not in feitos][-max_dias:]
    rel = {'dias': [], 'erros': [], 'liquidacoes': 0, 'pagamentos': 0}
    for dia in pendentes:
        tmp = tempfile.NamedTemporaryFile(suffix='.zip', delete=False).name
        try:
            baixar(dia, tmp)
            a = processar(tmp, nes, EST)
            rel['liquidacoes'] += a['liq']
            rel['pagamentos'] += a['pag']
            rel['dias'].append(dia)
            feitos.add(dia)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                feitos.add(dia)  # dia sem arquivo (fim de semana/feriado)
            else:
                rel['erros'].append(f'{dia}: HTTP {e.code}')
        except Exception as e:
            rel['erros'].append(f'{dia}: {str(e)[:160]}')
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        if len(rel['erros']) >= 2 and not rel['dias']:
            break  # fonte indisponível: não insistir
        time.sleep(2)
    EST['_dias'] = sorted(feitos)[-120:]
    json.dump(EST, open(est_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(json.dumps(rel, ensure_ascii=False))


if __name__ == '__main__':
    main()
