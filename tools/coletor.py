"""Coletor do PNCP para a ferramenta de pregões da DIPA/UFPB.

Uso: python3 coletor.py <pregoes_planilha.json> <saida.json>

Para cada pregão da planilha (cnpj/ano/sequencial), baixa do PNCP:
documentos da contratação (PDF ou ZIP com PDFs/DOCX), itens, resultados
(fornecedores vencedores) e atas (vigência, arquivos e contatos dos fornecedores).
Gera o mesmo formato produzido pela coleta feita no navegador, que o
processar.py transforma nos arquivos da página.
Requer acesso de rede a pncp.gov.br e o pacote pypdf.
"""
import io, json, os, re, sys, time, zipfile
import urllib.request, urllib.error

API = 'https://pncp.gov.br/api/pncp/v1/orgaos/'
CONSULTA = 'https://pncp.gov.br/api/consulta/v1/orgaos/'


def get(url, binary=False, tries=8):
    for t in range(tries):
        try:
            req = urllib.request.Request(url, headers={'Accept': '*/*', 'User-Agent': 'DIPA-UFPB-coletor/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r:
                if r.status == 204:
                    return None
                data = r.read()
                return data if binary else json.loads(data.decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(min(60, 8 * (t + 1)) if e.code == 429 else 2)
        except Exception:
            time.sleep(2)
    return None


OCR = {'paginas': 0, 'docs': 0}
OCR_MAX = 60  # páginas lidas por OCR em cada documento


def ocr_pagina(pdf, n):
    """Lê o texto de uma página escaneada (imagem) com o Tesseract em português."""
    import shutil, subprocess, tempfile
    if not (shutil.which('pdftoppm') and shutil.which('tesseract')):
        return ''
    with tempfile.TemporaryDirectory() as d:
        img = os.path.join(d, 'p')
        r = subprocess.run(['pdftoppm', '-r', '200', '-gray', '-f', str(n), '-l', str(n), '-png', '-singlefile', pdf, img],
                           capture_output=True, timeout=120)
        if r.returncode or not os.path.exists(img + '.png'):
            return ''
        r = subprocess.run(['tesseract', img + '.png', '-', '-l', 'por', '--psm', '3'], capture_output=True, timeout=180)
        return re.sub(r'[ \t]+', ' ', r.stdout.decode('utf-8', 'ignore')) if r.returncode == 0 else ''


def pdf_pages(data):
    from pypdf import PdfReader
    import tempfile
    rd = PdfReader(io.BytesIO(data))
    out = []
    for p in rd.pages:
        try:
            out.append(re.sub(r'[ \t]+', ' ', p.extract_text() or ''))
        except Exception:
            out.append('')
    vazias = [i for i, t in enumerate(out) if len(t.strip()) < 60][:OCR_MAX]
    if vazias:  # páginas sem texto: documento escaneado ou anexo em imagem
        with tempfile.NamedTemporaryFile(suffix='.pdf') as f:
            f.write(data)
            f.flush()
            lidas = 0
            for i in vazias:
                t = ocr_pagina(f.name, i + 1)
                if len(t.strip()) > len(out[i].strip()) + 40:
                    out[i] = t
                    lidas += 1
            if lidas:
                OCR['paginas'] += lidas
                OCR['docs'] += 1
    return out


def docx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    x = z.read('word/document.xml').decode('utf-8', 'ignore')
    x = x.replace('</w:p>', '\n')
    x = re.sub(r'<[^>]+>', '', x)
    return x.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')


def file_entry(meta):
    e = {'titulo': meta.get('titulo'), 'tipo': meta.get('tipoDocumentoNome'), 'url': meta.get('url'), 'seq': meta.get('sequencialDocumento')}
    data = get(meta['url'], binary=True)
    if data is None:
        e['erro'] = 'download'
        return e
    if data[:5] == b'%PDF-':
        try:
            e['paginas'] = pdf_pages(data)
        except Exception as err:
            e['erro'] = str(err)[:80]
    elif data[:2] == b'PK':
        e['zip'] = []
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            for n in z.namelist():
                if n.endswith('/'):
                    continue
                ent = {'nome': n}
                try:
                    if n.lower().endswith('.pdf'):
                        ent['paginas'] = pdf_pages(z.read(n))
                    elif n.lower().endswith('.docx'):
                        ent['paginas'] = [docx_text(z.read(n))]
                    else:
                        ent['erro'] = 'formato'
                except Exception as err:
                    ent['erro'] = str(err)[:80]
                e['zip'].append(ent)
        except Exception as err:
            e['erro'] = 'zip:' + str(err)[:80]
    else:
        e['erro'] = 'formato'
    return e


def norm_t(t):
    t = re.sub(r'[ \t]+', ' ', t)
    t = re.sub(r'(\d) ?- ?(\d)', r'\1-\2', t)
    t = re.sub(r'(\d) ?\. ?(\d)', r'\1.\2', t)
    t = re.sub(r'(\d) ?/ ?(\d)', r'\1/\2', t)
    t = re.sub(r'E ?- ?mail', 'E-mail', t, flags=re.I)
    t = re.sub(r' ?@ ?', '@', t)
    return re.sub(r'\s*\n\s*', ' ', t)


RE_CNPJ = re.compile(r'\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\b\d{14}\b')
RE_MAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
RE_FONE = re.compile(r'(?:telefone|tel\.?|fone|cel\.?|celular|whatsapp|contato)s?:?\s*((?:\(?\d{2}\)?\s?)?[\d.\- ]{8,14}\d)', re.I)
RE_REP1 = re.compile(r"representante(?: legal)?:?\s*(?:o\(a\) |o |a )?(?:Sr\.?\(?a?\)?\.?\s*)?([A-ZÀ-Ú][A-Za-zÀ-ú.' ]{4,60}?)(?=[,.;]|\s(?:CPF|RG|portador)|$)", re.I)
RE_REP2 = re.compile(r'representad[ao] (?:neste ato )?(?:legalmente )?(?:pel[oa] )?(?:\(a\) )?(?:Sr\.?\(?a?\)?\.?\s*)?([A-ZÀ-Ú][A-Za-zÀ-ú ]{4,60}?)(?=[,.;]|\s(?:CPF|RG|portador))')
RE_END = re.compile(r'(?:endereço|sediada|com sede|estabelecida)(?: n[ao]| em| à)?:?\s*(.{10,170}?)(?=,?\s*(?:telefone|tel\.|fone|cel|e-mail|representa|neste ato|cep \d|$))', re.I | re.S)


def contatos(pages):
    T = norm_t('\n'.join(pages))
    seen = {}
    for m in RE_CNPJ.finditer(T):
        cnpj = re.sub(r'\D', '', m.group(0))
        if cnpj.startswith('24098477'):
            continue
        w = T[max(0, m.start() - 260): m.start() + 650]
        after = T[m.start(): m.start() + 650]
        s = seen.setdefault(cnpj, {'cnpj': cnpj, 'emails': [], 'fones': [], 'rep': None, 'end': None, 'nome': None})
        for e in RE_MAIL.findall(after):
            e = e.lower().rstrip('.')
            if not re.search(r'ufpb|gov\.br', e) and e not in s['emails']:
                s['emails'].append(e)
        for fm in RE_FONE.finditer(after):
            d = re.sub(r'\D', '', fm.group(1))
            if 10 <= len(d) <= 11:
                f = f'({d[:2]}) {d[2:7]}-{d[7:]}' if len(d) == 11 else f'({d[:2]}) {d[2:6]}-{d[6:]}'
                if f not in s['fones']:
                    s['fones'].append(f)
        rp = RE_REP1.search(after) or RE_REP2.search(w)
        if not s['rep'] and rp:
            s['rep'] = rp.group(1).strip()
        en = RE_END.search(after)
        if not s['end'] and en:
            s['end'] = en.group(1).strip()
    return [{**s, 'emails': s['emails'][:4], 'fones': s['fones'][:4]} for s in seen.values() if s['emails'] or s['fones'] or s['rep']]


def coletar(c, a, s):
    k = f'{c}/{a}/{s}'
    o = {'id': k}
    o['compra'] = get(f'{CONSULTA}{c}/compras/{a}/{s}')
    o['arquivos'] = [file_entry(d) for d in (get(f'{API}{c}/compras/{a}/{s}/arquivos') or [])]
    itens = []
    for pg in range(1, 20):
        r = get(f'{API}{c}/compras/{a}/{s}/itens?pagina={pg}&tamanhoPagina=500') or []
        itens += r
        if len(r) < 500:
            break
    res = {}
    for it in itens:
        if it.get('temResultado'):
            res[it['numeroItem']] = get(f"{API}{c}/compras/{a}/{s}/itens/{it['numeroItem']}/resultados") or []
    o['itens'] = [{'n': it['numeroItem'], 'd': it.get('descricao'), 'u': it.get('unidadeMedida'), 'q': it.get('quantidade'),
                   've': it.get('valorUnitarioEstimado'), 'sit': it.get('situacaoCompraItemNome'), 'inf': it.get('informacaoComplementar'),
                   'r': [{'f': x.get('nomeRazaoSocialFornecedor'), 'cnpj': x.get('niFornecedor'), 'vu': x.get('valorUnitarioHomologado'),
                          'vt': x.get('valorTotalHomologado'), 'q': x.get('quantidadeHomologada'), 'dt': x.get('dataResultado')}
                         for x in res.get(it['numeroItem'], [])]} for it in itens]
    atas = []
    lst = get(f'{API}{c}/compras/{a}/{s}/atas') or {}
    for at in (lst.get('data') if isinstance(lst, dict) else lst) or []:
        sa = int(str(at.get('numeroControlePNCP', '')).split('-')[-1] or 0) or at.get('sequencialAta')
        e = {'num': at.get('numeroAtaRegistroPreco'), 'ini': at.get('dataVigenciaInicio'), 'fim': at.get('dataVigenciaFim'),
             'ass': at.get('dataAssinatura'), 'canc': at.get('cancelado'), 'seq': sa, 'arqs': [], 'contatos': []}
        for f in get(f'{API}{c}/compras/{a}/{s}/atas/{sa}/arquivos') or []:
            e['arqs'].append({'t': f.get('titulo'), 'u': f.get('url')})
            data = get(f['url'], binary=True)
            if not data:
                continue
            pages = []
            try:
                if data[:5] == b'%PDF-':
                    pages = pdf_pages(data)
                elif data[:2] == b'PK':
                    z = zipfile.ZipFile(io.BytesIO(data))
                    for n in z.namelist():
                        if n.lower().endswith('.pdf'):
                            pages += pdf_pages(z.read(n))
            except Exception as err:
                e['err'] = str(err)[:60]
            e['pags'] = e.get('pags', 0) + len(pages)
            e['contatos'] += contatos(pages)
        atas.append(e)
    o['atas'] = atas
    return o


def main():
    plan, saida = sys.argv[1:3]
    P = json.load(open(plan, encoding='utf-8'))
    ids = []
    for p in P:
        if p.get('seq'):
            k = (p['cnpj'], p['ano'], p['seq'])
            if k not in ids:
                ids.append(k)
    OUT = {}
    for i, (c, a, s) in enumerate(ids, 1):
        try:
            OUT[f'{c}/{a}/{s}'] = coletar(c, a, s)
        except Exception as err:
            OUT[f'{c}/{a}/{s}'] = {'id': f'{c}/{a}/{s}', 'erro': str(err)[:200], 'arquivos': [], 'itens': []}
        print(f'{i}/{len(ids)} {c}/{a}/{s}', flush=True)
        time.sleep(0.5)
    json.dump(OUT, open(saida, 'w', encoding='utf-8'), ensure_ascii=False)
    print(json.dumps({'pregoes': len(OUT), 'comDocumentos': sum(1 for v in OUT.values() if v.get('arquivos')),
                      'semCompra': sum(1 for v in OUT.values() if not v.get('compra')),
                      'ocr': OCR}))


if __name__ == '__main__':
    main()
