"""Integra os dados do portal público do SIPAC aos pregões e empenhos da ferramenta.

Uso: python3 -I sipac.py <sipac.json> <data/pregoes.json> <data/meta.json>   (altera os dois JSON no lugar)
sipac.json = {"proc": {numero: {id, assunto, cnpj, ne:[...], nf:[...], tipo: receb|compra, preg, det:{...}}},
              "contratos": [...], "coletado": "dd/mm/aaaa hh:mm"}

- Empenho: e.receb = processos de recebimento/pagamento ligados a ele (autuação = entrada no almoxarifado,
  atestado de recebimento, notas fiscais citadas no assunto, onde o processo está e documentos públicos).
  Notas fiscais do SIPAC entram em e.nf quando ainda não estavam lá (sem data, que só a OB traz).
- Pregão: r.sipac = processo de compra (situação, localização, documentos e últimas movimentações).
- meta.contratosSipac = contratos publicados no portal público do SIPAC.
"""
import json, re, sys

sp_p, preg_p, meta_p = sys.argv[1:4]
S = json.load(open(sp_p, encoding='utf-8'))
R = json.load(open(preg_p, encoding='utf-8'))
M = json.load(open(meta_p, encoding='utf-8'))
URL = 'https://sipac.ufpb.br/public/jsp/processos/processo_detalhado.jsf?id='


def resumo(num, v, ndocs=40, nmov=12):
    d = v.get('det') or {}
    mov = d.get('mov') or []
    ult = mov[-1] if mov else None
    return {'p': num, 'url': URL + str(v.get('id')), 'aut': (d.get('autuacao') or '')[:10], 'ass': (d.get('assunto') or v.get('assunto') or '')[:300],
            'st': d.get('status'), 'onde': ult[2] if ult else d.get('origem'), 'desde': (ult[0] if ult else d.get('autuacao') or '')[:10],
            'rec': bool(ult and ult[3]), 'atest': d.get('atestado'), 'nf': v.get('nf') or [],
            'docs': [x for x in (d.get('docs') or []) if x[3]][:ndocs], 'ndocs': len(d.get('docs') or []),
            'mov': [[m[0][:10], m[1], m[2]] for m in mov[-nmov:]]}


por_ne = {}
for num, v in S.get('proc', {}).items():
    if v.get('tipo') == 'receb' and v.get('det'):
        for ne in v.get('ne', []):
            por_ne.setdefault(ne, []).append(num)

lig = nfnovas = 0
for r in R:
    for e in r.get('empenhos', []):
        ps = por_ne.get(e['ne'])
        e.pop('receb', None)
        if not ps:
            continue
        e['receb'] = [resumo(p, S['proc'][p], ndocs=8, nmov=4) for p in sorted(ps)]
        lig += 1
        e.setdefault('nf', [])
        conhecidas = {x[0] for x in e['nf']}
        for rb in e['receb']:
            for n in rb['nf']:
                if n and n not in conhecidas:
                    e['nf'].append([n, None])
                    conhecidas.add(n)
                    nfnovas += 1
    r.pop('sipac', None)

compra = 0
for num, v in S.get('proc', {}).items():
    if v.get('tipo') == 'compra' and v.get('det') and v.get('preg'):
        r = next((x for x in R if x['id'] == v['preg']), None)
        if r is not None:
            r.setdefault('sipac', []).append(resumo(num, v))
            compra += 1

M['contratosSipac'] = S.get('contratos', [])
M['sipacColetado'] = S.get('coletado')
json.dump(R, open(preg_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump(M, open(meta_p, 'w', encoding='utf-8'), ensure_ascii=False)
print(f'{lig} empenhos ligados a processos do SIPAC; {nfnovas} notas fiscais novas; {compra} processos de compra; {len(M["contratosSipac"])} contratos')
