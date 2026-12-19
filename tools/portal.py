"""Acrescenta aos empenhos as datas de liquidação (recebimento atestado), de pagamento e a nota fiscal
citada na ordem bancária, obtidas na API oficial do Portal da Transparência.

Uso: python3 portal.py <portal.json> <data/pregoes.json>   (altera pregoes.json no lugar)
portal.json = {NE: {"rel": [[data, fase, documento, valor], ...], "obs": "observação da OB"}}
  (aceita também o formato antigo {NE: [[data, "L"|"P", documento, valor], ...]})
Endpoints: /api-de-dados/despesas/documentos-relacionados?codigoDocumento={NE}&fase=1
           /api-de-dados/despesas/documentos/{OB}   (cabeçalho chave-api-dados)
"""
import json, re, sys

pt_p, preg_p = sys.argv[1:3]
PT = json.load(open(pt_p, encoding='utf-8'))
R = json.load(open(preg_p, encoding='utf-8'))

RE_NF = re.compile(r'(?:NF-?E?|NFS-?E|NOTA\s+FISCAL(?:\s+ELETR[OÔ]NICA)?|N\.?\s?F\.?)\s*(?:N[º°O.]*\s*)?[:.]?\s*(\d{1,10})(?:[^\d/]{0,25}?)(?:DE|EM|EMITIDA EM|,)?\s*(\d{2}/\d{2}/\d{4})', re.I)


def key(d):
    return d[-4:] + d[3:5] + d[:2]


def norm(v):
    if isinstance(v, list):
        return [[d[0], 'L' if d[1] == 'L' else 'P', d[2], d[3]] for d in v], ''
    rel = [[d[0], 'L' if str(d[1]).lower().startswith('liq') else ('P' if str(d[1]).lower().startswith('pag') else 'E'), d[2], d[3]] for d in v.get('rel', [])]
    return rel, v.get('obs') or ''


n = nf = 0
for r in R:
    for e in r.get('empenhos', []):
        v = PT.get(e['ne'])
        if v is None:
            continue
        docs, obs = norm(v)
        liq = sorted((d[0] for d in docs if d[1] == 'L' and d[0]), key=key)
        pg = sorted((d[0] for d in docs if d[1] == 'P' and d[0]), key=key)
        if liq:
            e['liqDt'] = liq[0]
        if pg:
            e['pgDt'] = pg[0]
        for m in RE_NF.finditer((obs or '').upper()):
            x = [m.group(1).lstrip('0') or '0', m.group(2)]
            e.setdefault('nf', [])
            if x not in e['nf']:
                e['nf'].append(x)
                nf += 1
        n += 1
json.dump(R, open(preg_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(n, 'empenhos consultados;', sum(1 for r in R for e in r.get('empenhos', []) if e.get('liqDt')), 'com liquidação;', nf, 'notas fiscais novas')
