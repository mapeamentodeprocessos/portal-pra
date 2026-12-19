"""Integra os empenhos do SIGov/UFPB (painel público de execução orçamentária, dados SIAFI)
aos pregões da ferramenta.

Uso: python3 sigov.py <sigov.json> <pncp.json> <data/pregoes.json>   (altera pregoes.json no lugar)

sigov.json = {"rows": {ne: {...lista pública...}}, "cred": {"id/ano": [grupos com itens]}, "pag": {ne: [[data, doc, obs, valor]]}}
"""
import json, re, sys
from collections import defaultdict

sg_p, pncp_p, preg_p = sys.argv[1:4]
SG = json.load(open(sg_p, encoding='utf-8'))
PN = json.load(open(pncp_p, encoding='utf-8'))
R = json.load(open(preg_p, encoding='utf-8'))

RE_ITEM = re.compile(r'item\s*compra\s*:?\s*0*(\d+)', re.I)
RE_NF = re.compile(r'(?:NF-?E?|NFS-?E|NOTA\s+FISCAL(?:\s+ELETR[OÔ]NICA)?|N\.?\s?F\.?)\s*(?:N[º°O.]*\s*)?[:.]?\s*(\d{1,10})(?:[^\d/]{0,25}?)(?:DE|EM|EMITIDA EM|,)?\s*(\d{2}/\d{2}/\d{4})', re.I)
RE_NF2 = re.compile(r'(?:NF-?E?|NOTA\s+FISCAL|N\.?\s?F\.?)\s*(?:N[º°O.]*\s*)?[:.]?\s*(\d{1,10})', re.I)


def compra_key(info):
    m = re.match(r'\s*(\d{6})(\d{2})(\d{5})(\d{4})', info or '')
    if not m:
        return None
    return (m.group(1), int(m.group(3)), int(m.group(4)))


# Chaves de compra de cada registro: (uasg, numero, ano)
def keys_registro(r):
    o = PN.get(r['id']) or {}
    c = o.get('compra') or {}
    ks = set()
    uasg = str(((c.get('unidadeOrgao') or {}).get('codigoUnidade')) or '')
    num = c.get('numeroCompra')
    ano = c.get('anoCompra')
    if num and ano:
        ks.add((uasg or None, int(num), int(ano)))
    m = re.search(r'compra=(\d{6})(\d{2})(\d{5})(\d{4})', c.get('linkSistemaOrigem') or '')
    if m:
        ks.add((m.group(1), int(m.group(3)), int(m.group(4))))
    if not ks:
        m = re.search(r'(\d{1,5})\s*/\s*(\d{4})', r['pregao'])
        if m:
            n = int(m.group(1))
            ks.add(('153065' if r['id'].startswith('24098477000110') else None, n if n >= 90000 else 90000 + n, int(m.group(2))))
    return ks


idx = defaultdict(list)
for i, r in enumerate(R):
    for (u, n, a) in keys_registro(r):
        idx[(n, a)].append((u, i))



def nfs(pag):
    out = []
    for d, obs in pag:
        o = (obs or '').upper()
        for m in RE_NF.finditer(o):
            x = [m.group(1).lstrip('0') or '0', m.group(2)]
            if x not in out:
                out.append(x)
    if not out:
        for d, obs in pag:
            m = RE_NF2.search((obs or '').upper())
            if m:
                out.append([m.group(1).lstrip('0') or '0', None])
                break
    return out


ligados = 0
for r in R:
    r['empenhos'] = []
    r['execItem'] = {}
    r['exec'] = None

# formato compacto: [ne, dt, cnpj, fav, ugr, nd, valor, liquidado, pago, info_compra, itens[[n,q,vu,op]], pag[[data, obs]]]
for rec in SG:
    ne, dt, cnpj, fav, ugr, nd, val, liq, pago, info, itens_raw, pag = rec
    k = compra_key(info)
    if not k:
        continue
    cands = idx.get((k[1], k[2]), [])
    alvo = [i for (u, i) in cands if u == k[0]] or [i for (u, i) in cands if not u]
    if not alvo:
        continue
    r = R[alvo[0]]
    itens = defaultdict(lambda: [0, None])
    for n, q, vu, op in itens_raw:
        if n is None:
            continue
        sinal = -1 if (op or '').upper() == 'A' else 1
        itens[n][0] += sinal * (q or 0)
        itens[n][1] = vu or itens[n][1]
    e = {'ne': ne, 'dt': dt, 'ugr': ugr, 'fav': fav, 'cnpj': cnpj, 'nd': nd,
         'itens': [[n, round(v[0], 3), v[1]] for n, v in sorted(itens.items())],
         'valor': val, 'liq': liq, 'pago': round(pago or 0, 2), 'nf': nfs(pag),
         'pagto': sorted({p[0] for p in pag}, key=lambda s: s[-4:] + s[3:5] + s[:2])[-1:] if pag else []}
    r['empenhos'].append(e)
    for n, q, vu in e['itens']:
        r['execItem'][str(n)] = round(r['execItem'].get(str(n), 0) + q, 3)
    ligados += 1

for r in R:
    es = r['empenhos']
    es.sort(key=lambda e: (e['dt'] or '')[-4:] + (e['dt'] or '')[3:5] + (e['dt'] or '')[:2], reverse=True)
    if es:
        r['exec'] = {'nNE': len(es), 'empenhado': round(sum(e['valor'] or 0 for e in es), 2), 'liquidado': round(sum(e['liq'] or 0 for e in es), 2),
                     'pago': round(sum(e['pago'] or 0 for e in es), 2), 'unidades': len({e['ugr'] for e in es})}

json.dump(R, open(preg_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('empenhos ligados a pregões:', ligados, 'de', len(SG), '| pregões com empenhos:', sum(1 for r in R if r['empenhos']),
      '| NE com nota fiscal:', sum(1 for r in R for e in r['empenhos'] if e['nf']))
