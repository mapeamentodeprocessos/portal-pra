"""Integra os posts de pregões do site da PRA/UFPB (https://www.pra.ufpb.br/pregoes/) e os contatos
das atas consolidadas publicadas lá.

Uso: python3 pra.py <pra.json> <pncp.json> <data/pregoes.json> <data/meta.json>  (altera os dois JSON no lugar)
pra.json = {"posts": [{u, t, pub, s, h, proc, atas, links}], "cont": {cnpj: {emails, fones, rep, end, fonte}}}
"""
import json, re, sys

pra_p, pncp_p, preg_p, meta_p = sys.argv[1:5]
P = json.load(open(pra_p, encoding='utf-8'))
PN = json.load(open(pncp_p, encoding='utf-8'))
R = json.load(open(preg_p, encoding='utf-8'))
M = json.load(open(meta_p, encoding='utf-8'))

ks = {}
for i, r in enumerate(R):
    c = (PN.get(r['id']) or {}).get('compra') or {}
    if c.get('numeroCompra'):
        ks.setdefault((int(c['numeroCompra']), int(c['anoCompra'])), i)
    for m in re.finditer(r'(?:Contrata[çc][ãa]o:?\s*)(\d{1,4})\s*/\s*(\d{4})', r['pregao']):
        ks.setdefault((90000 + int(m.group(1)), int(m.group(2))), i)
    m = re.search(r'(\d{1,5})\s*/\s*(\d{4})', r['pregao'])
    if m:
        n = int(m.group(1))
        ks.setdefault((n if n >= 90000 else 90000 + n, int(m.group(2))), i)
    if r.get('processo'):
        ks.setdefault(('proc', re.sub(r'\D', '', r['processo'])), i)

posts = []
for p in P['posts']:
    i = None
    for m in re.finditer(r'(\d{2,5})/(\d{4})', p['t'] or ''):
        n = int(m.group(1))
        i = ks.get((n if n >= 90000 else 90000 + n, int(m.group(2))))
        if i is not None:
            break
    if i is None and p.get('proc'):
        i = ks.get(('proc', re.sub(r'\D', '', p['proc'])))
    ed = next((l[1] for l in p['links'] if re.search(r'edital', l[0] + l[1], re.I)), None)
    at = next((l[1] for l in p['links'] if re.search(r'ata', l[0], re.I) and l[1].lower().endswith('.pdf')), None)
    e = {'t': p['t'], 'u': p['u'], 'pub': p.get('pub'), 'sessao': p.get('s'), 'hora': p.get('h'), 'processo': p.get('proc'),
         'edital': ed, 'ata': at, 'id': R[i]['id'] if i is not None else None, 'pregao': R[i]['pregao'] if i is not None else None}
    posts.append(e)
    if i is not None:
        R[i].setdefault('pra', [])
        if not any(x['u'] == e['u'] for x in R[i]['pra']):
            R[i]['pra'].append({k2: e[k2] for k2 in ('t', 'u', 'sessao', 'edital', 'ata', 'processo')})

novos = 0
for r in R:
    for f in r['fornecedores']:
        c = P['cont'].get(re.sub(r'\D', '', f.get('cnpj') or ''))
        if not c:
            continue
        x = f.get('contato') or {'emails': [], 'fones': [], 'rep': None, 'end': None, 'ata': None}
        antes = bool(x['emails'] or x['fones'])
        for e in c['emails']:
            if e not in x['emails']:
                x['emails'].append(e)
        for t in c['fones']:
            if t not in x['fones']:
                x['fones'].append(t)
        x['rep'] = x.get('rep') or c.get('rep')
        x['end'] = x.get('end') or c.get('end')
        x['fontePRA'] = True
        f['contato'] = x
        novos += 0 if antes else 1

M['pra'] = posts
json.dump(R, open(preg_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump(M, open(meta_p, 'w', encoding='utf-8'), ensure_ascii=False)
print(len(posts), 'posts;', sum(1 for p in posts if p['id']), 'ligados a pregões da base;', sum(1 for p in posts if not p['id']), 'fora da base;', novos, 'fornecedores ganharam contato')
