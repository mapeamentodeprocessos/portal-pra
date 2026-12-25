"""Monta os arquivos do módulo de execução orçamentária (dados do Tesouro Gerencial publicados no
painel Power BI da PRA/UFPB) a partir da extração bruta.

Uso: python3 -I bi.py <bi_raw.json> <pasta data/bi>
bi_raw.json = {ano: {rap: {c, d, r}, emp: {NE: {mod, comp, sub: {cod: valor}}}, itens: {NE: [[desc, data, op, qtd, vu, total]]}},
               meta: {disp: {c, d, r}, siglas: [[cod, nome, sigla]], sub: {cod: nome}, atualizado}}

Gera:
  meta.json        dicionários globais, crédito disponível, siglas, resumo por exercício e por UGR
  ANO.json         uma linha por empenho e exercício (valores do exercício e dos restos a pagar),
                   com modalidade, código da compra e subelementos
  itens_ANO.json   itens de cada empenho (descrição, data, operação, valor unitário, quantidade e total, nesta ordem)
"""
import json, os, sys

src, out = sys.argv[1:3]
O = json.load(open(src, encoding='utf-8'))
os.makedirs(out, exist_ok=True)

# colunas de texto codificadas com dicionário global (mesmos índices em todos os anos)
TXT = ['UG Executora', 'Unidade Orçamentária', 'UG Responsável', 'Centros de Ensino e Unidades Administrativas',
       'Fontes Próprias ou Outras Fontes', 'Natureza Despesa', 'PI', 'PTRES', 'Fonte', 'Resultado Lei',
       'Emenda Parlamentar', 'Tipo Favorecido', 'Favorecido', 'Código Favorecido', 'Modalidade']
NUM = {'Despesa Empenhada (29)': 'emp', 'Despesa Empenhada a Liquidar (30)': 'aliq', 'Despesas Liquidadas (31)': 'liq',
       'Despesas Liquidadas a pagar (32)': 'liqap', 'Despesas Pagas (34)': 'pag',
       'RPP Inscritos (35)': 'rppi', 'RPP Reinscritos (36)': 'rppr', 'RPP Cancelados (37)': 'rppc', 'RPP Pagos (38)': 'rppp', 'RPP a Pagar (39)': 'rppa',
       'RPNP Inscritos (40)': 'rpnpi', 'RPNP Reinscritos (41)': 'rpnpr', 'RPNP Cancelados (42)': 'rpnpc', 'RPNP a Liquidar (43)': 'rpnpal',
       'RPNP Liquidados (44)': 'rpnpl', 'RPNP Pagos (46)': 'rpnpp', 'RPNP a Pagar (47)': 'rpnpa',
       'RAP Inscritos Líquidos de Cancelamentos (49)': 'rapil', 'RAP (50) (RPP+RPNP Inscritos e Reinscritos)': 'rap',
       'RAP Cancelados (51)': 'rapc', 'RAP Pagos (52)': 'rapp', 'RAP a Pagar (53)': 'rapa',
       'Liquidações Totais Exercício e RAP (55)': 'liqt', 'Pagamentos Totais - Exercício e RAP (56)': 'pagt'}
DICT = {k: [] for k in TXT}
IDX = {k: {} for k in TXT}


def cod(col, v):
    if v is None or v == '':
        return -1
    m = IDX[col]
    if v not in m:
        m[v] = len(DICT[col])
        DICT[col].append(v)
    return m[v]


SUB = O['meta'].get('sub', {})
COLS = ['ano', 'ne', 'anoNE', 'mes'] + [c for c in TXT] + list(NUM.values()) + ['comp', 'sub']
resumo = {}
por_ugr = {}
anos = sorted(a for a in O if a.isdigit())
for a in anos:
    R = O[a]['rap']
    c = R['c']
    ix = {n: i for i, n in enumerate(c)}

    def val(row, n):
        i = ix[n]
        v = row[i]
        if str(i) in R['d']:
            v = R['d'][str(i)][v] if v >= 0 else None
        if n in NUM and isinstance(v, str):
            try:
                v = float(v.rstrip('DLM'))
            except ValueError:
                v = 0
        return v

    EMP = O[a]['emp']
    rows = []
    for row in R['r']:
        ne = val(row, 'Nota de Empenho')
        e = EMP.get(ne) or {}
        r = [int(a), ne, int(val(row, 'Ano Emissão Empenho') or a), int(val(row, 'Número do Mês') or 0)]
        for col in TXT:
            if col == 'Modalidade':
                r.append(cod(col, e.get('mod')))
            else:
                r.append(cod(col, val(row, col)))
        for n in NUM:
            v = val(row, n) or 0
            r.append(round(v, 2) if v else 0)
        r.append(e.get('comp') or '')
        r.append([[k, v] for k, v in (e.get('sub') or {}).items() if v])
        rows.append(r)
        s = resumo.setdefault(a, {k: 0 for k in NUM.values()})
        for n, k in NUM.items():
            s[k] = round(s[k] + (val(row, n) or 0), 2)
        ug = val(row, 'UG Responsável')
        u = por_ugr.setdefault(a, {}).setdefault(ug, [0, 0, 0, 0])
        u[0] += val(row, 'Despesa Empenhada (29)') or 0
        u[1] += val(row, 'Liquidações Totais Exercício e RAP (55)') or 0
        u[2] += val(row, 'Pagamentos Totais - Exercício e RAP (56)') or 0
        u[3] += val(row, 'RAP a Pagar (53)') or 0
    json.dump({'ano': int(a), 'rows': rows}, open(os.path.join(out, f'{a}.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, separators=(',', ':'))
    it = O[a].get('itens') or {}
    if it:
        json.dump(it, open(os.path.join(out, f'itens_{a}.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))

meta = O['meta']
json.dump({'atualizado': meta.get('atualizado'), 'anos': [int(a) for a in anos], 'anosItens': [int(a) for a in anos if O[a].get('itens')],
           'cols': COLS, 'txt': TXT, 'num': list(NUM.values()), 'dict': DICT, 'sub': SUB,
           'siglas': meta.get('siglas', []), 'disp': meta.get('disp'), 'resumo': resumo,
           'porUGR': {a: {k: [round(x, 2) for x in v] for k, v in d.items()} for a, d in por_ugr.items()}},
          open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print('anos:', anos, '| linhas:', {a: len(O[a]['rap']['r']) for a in anos})
