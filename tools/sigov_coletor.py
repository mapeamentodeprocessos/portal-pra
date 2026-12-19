"""Coleta os empenhos do painel público do SIGov/UFPB (dados SIAFI) no formato compacto usado pelo sigov.py.

Uso: python3 -I sigov_coletor.py <saida_sigov.json> <estado_pagamentos.json> [anos separados por vírgula]

- Lista os empenhos por natureza (material permanente e material de consumo) de cada ano
  (padrão: ano atual e anterior) e abre cada célula de crédito para ler itens e código da compra.
- Consulta os pagamentos (ordem bancária, com número e data da nota fiscal) só dos empenhos de
  material permanente que tiveram pagamento novo desde a última coleta. O histórico fica no arquivo
  de estado, que é lido e regravado a cada execução.
- O servidor limita a 30 requisições por minuto: o coletor espera 2,1 s entre chamadas e, diante de
  HTTP 429, aguarda um minuto e tenta de novo.
"""
import html, json, re, sys, time, urllib.parse, urllib.request, urllib.error
from datetime import date

BASE = 'https://sigov.ufpb.br/sistemacodeor/painel-execucao/publico/dados-execucao'
NATUREZAS = ['EQUIPAMENTOS E MATERIAL PERMANENTE', 'MATERIAL DE CONSUMO']
PAUSA = 2.1
MAX_PAG = int(__import__('os').environ.get('SIGOV_MAX_PAGAMENTOS', '300'))
_ultimo = [0.0]
stats = {'req': 0, 'erros': 0, '429': 0}


def get(url, as_json=False, tries=6):
    for t in range(tries):
        espera = PAUSA - (time.time() - _ultimo[0])
        if espera > 0:
            time.sleep(espera)
        _ultimo[0] = time.time()
        stats['req'] += 1
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'DIPA-UFPB-ferramenta-pregoes/1.0', 'Accept': '*/*'})
            with urllib.request.urlopen(req, timeout=90) as r:
                txt = r.read().decode('utf-8', 'replace')
            return json.loads(txt) if as_json else txt
        except urllib.error.HTTPError as e:
            if e.code == 429:
                stats['429'] += 1
                time.sleep(65)
                continue
            if e.code == 404:
                return None
            time.sleep(5)
        except Exception:
            time.sleep(5)
    stats['erros'] += 1
    return None


RE_ITEM = re.compile(r'item\s*compra\s*:?\s*0*(\d+)', re.I)


def compacto(g, cred, pag):
    itens = []
    for it in g.get('itens') or []:
        m = RE_ITEM.search(it.get('descricao') or '')
        op = (it.get('operacao') or 'I')[:1].upper()
        itens.append([int(m.group(1)) if m else None, it.get('qtde') or 0, it.get('valor_unit'), op])
    h = g.get('hist') or {}
    return [g.get('ne_ccor'), g.get('data_primeira'), g.get('favorecido_codigo'), g.get('favorecido_nome'),
            re.sub(r'^(\d+) - ', r'\1 ', cred.get('ugr') or ''), (cred.get('nd') or '')[:6], g.get('total'), h.get('liquidadas') or 0, h.get('pagas') or 0,
            (g.get('ne_info_complementar') or '').split(' ')[0], itens, pag]


def main():
    saida, estado_p = sys.argv[1:3]
    hoje = date.today().year
    anos = [int(a) for a in sys.argv[3].split(',')] if len(sys.argv) > 3 else [hoje - 1, hoje]
    try:
        EST = json.load(open(estado_p, encoding='utf-8'))
    except FileNotFoundError:
        EST = {}

    creditos = {}
    for ano in anos:
        for nd in NATUREZAS:
            for p in range(1, 200):
                q = urllib.parse.urlencode({'visao': 'empenhos', 'ano': ano, 'nd': nd, 'page': p})
                t = get(f'{BASE}/creditos?{q}')
                if t is None:
                    raise SystemExit(f'SIGov não respondeu na lista {ano}/{nd}/página {p}')
                m = re.findall(r'abrirEmpenhos\((\d+),\s*(\d+)\)', t)
                if not m:
                    break
                for cid, ca in m:
                    creditos[(cid, ca)] = 1
            print(f'lista {ano} {nd[:12]}: {len(creditos)} células de crédito até aqui', flush=True)

    grupos = {}
    falhas = 0
    for i, (cid, ca) in enumerate(creditos, 1):
        j = get(f'{BASE}/{ca}/credito/{cid}/empenhos', as_json=True)
        if not j:
            falhas += 1
            continue
        cred = j.get('credito') or {}
        for g in j.get('grupos') or []:
            if g.get('ne_ccor'):
                grupos[g['ne_ccor']] = (g, cred)
        if i % 50 == 0:
            print(f'células {i}/{len(creditos)} · empenhos {len(grupos)}', flush=True)
    if falhas > len(creditos) * 0.05:
        raise SystemExit(f'{falhas} de {len(creditos)} células de crédito falharam: coleta incompleta, nada gravado')

    # pagamentos: só material permanente com valor pago diferente do que já está no estado
    fila = [ne for ne, (g, c) in grupos.items()
            if (c.get('nd') or '').startswith('449052') and ((g.get('hist') or {}).get('pagas') or 0) > 0
            and abs((EST.get(ne) or {}).get('pago', -1) - ((g.get('hist') or {}).get('pagas') or 0)) > 0.005]
    feitos = 0
    for ne in fila[:MAX_PAG]:
        pag = []
        ok = True
        for tipo in ('pago', 'rp'):
            j = get(f'{BASE}/empenho/{ne}/pagamentos?tipo={tipo}', as_json=True)
            if j is None:
                ok = False
                break
            for it in j.get('itens') or []:
                pag.append([it.get('data'), it.get('observacao') or '', it.get('documento'), it.get('valor')])
        if ok:
            EST[ne] = {'pago': (grupos[ne][0].get('hist') or {}).get('pagas') or 0, 'pag': pag}
            feitos += 1

    out = [compacto(g, c, [[p[0], p[1]] for p in (EST.get(ne) or {}).get('pag', [])]) for ne, (g, c) in grupos.items()]
    json.dump(out, open(saida, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(EST, open(estado_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(json.dumps({'empenhos': len(out), 'celulas': len(creditos), 'pagamentosConsultados': feitos,
                      'pagamentosPendentes': max(0, len(fila) - feitos), **stats}, ensure_ascii=False))


if __name__ == '__main__':
    main()
