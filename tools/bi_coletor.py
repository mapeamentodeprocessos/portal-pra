"""Coleta os dados do painel Power BI público da PRA/UFPB (Relatório da Execução Orçamentária,
fonte Tesouro Gerencial, atualização diária às 7h30) pela mesma API pública que o próprio painel usa.

Uso: python3 -I bi_coletor.py <saida bi_raw.json> [anos, padrão: últimos 6] [anos com itens, padrão: últimos 4]
Depois: python3 -I bi.py bi_raw.json data/bi

Endereço necessário na rede: wabi-brazil-south-b-primary-api.analysis.windows.net
"""
import json, sys, time, urllib.request, urllib.error
from datetime import date, datetime, timezone

KEY = '72e0335b-cbac-4234-abd5-880714ab573b'
TENANT = '1291348c-cb24-449f-a348-5eeab49b2aee'
BASE = 'https://wabi-brazil-south-b-primary-api.analysis.windows.net'
H = {'X-PowerBI-ResourceKey': KEY, 'Content-Type': 'application/json', 'User-Agent': 'DIPA-UFPB-painel/1.0'}

RAPC = ['Ano Lançamento', 'Nota de Empenho', 'Ano Emissão Empenho', 'Número do Mês', 'UG Executora', 'Unidade Orçamentária',
        'UG Responsável', 'Centros de Ensino e Unidades Administrativas', 'Fontes Próprias ou Outras Fontes', 'Natureza Despesa',
        'PI', 'PTRES', 'Fonte', 'Resultado Lei', 'Emenda Parlamentar', 'Tipo Favorecido', 'Favorecido', 'Código Favorecido',
        'sum:Despesa Empenhada (29)', 'sum:Despesa Empenhada a Liquidar (30)', 'sum:Despesas Liquidadas (31)',
        'sum:Despesas Liquidadas a pagar (32)', 'sum:Despesas Pagas (34)', 'sum:RPP Inscritos (35)', 'sum:RPP Reinscritos (36)',
        'sum:RPP Cancelados (37)', 'sum:RPP Pagos (38)', 'sum:RPP a Pagar (39)', 'sum:RPNP Inscritos (40)', 'sum:RPNP Reinscritos (41)',
        'sum:RPNP Cancelados (42)', 'sum:RPNP a Liquidar (43)', 'sum:RPNP Liquidados (44)', 'sum:RPNP Pagos (46)', 'sum:RPNP a Pagar (47)',
        'sum:RAP Inscritos Líquidos de Cancelamentos (49)', 'sum:RAP (50) (RPP+RPNP Inscritos e Reinscritos)', 'sum:RAP Cancelados (51)',
        'sum:RAP Pagos (52)', 'sum:RAP a Pagar (53)', 'sum:Liquidações Totais Exercício e RAP (55)', 'sum:Pagamentos Totais - Exercício e RAP (56)']
EMPC = ['Nota de Empenho', 'Número Mês', 'Código Natureza Despesa Detalhada', 'Natureza Despesa Detalhada', 'Modalidade Licitação',
        'Número do Pregão', 'CNPJ Fornecedor', 'sum:Despesas Empenhadas']
ITC = ['Nota de Empenho', 'Descrição do Item Empenhado', 'NE Item - Data Operação', 'NE Item - Operação', 'sum:Quantidade Empenhada',
       'Valor Unitário do Item', 'sum:Quant. X Valor Unitário']
DISPC = ['Ano Lançamento', 'Código Unidade Orçamentária', 'Unidade Orçamentária', 'UG Executora', 'Código UG Responsável', 'UG Responsável',
         'Tipo UGR', 'Código PI', 'Nome PI', 'Código Natureza de Despesa', 'Natureza de Despesa', 'Célula Orçamentária', 'PTRES',
         'Código Fonte Recursos Detalhada', 'Fonte Recursos Detalhada', 'Fontes de Crédito Disponível', 'sum:Crédito Disponível']


def http(url, body=None, tries=4):
    for t in range(tries):
        try:
            req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=H,
                                         method='POST' if body is not None else 'GET')
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403, 404):
                raise
            time.sleep(10 * (t + 1))
        except Exception:
            time.sleep(10 * (t + 1))
    raise SystemExit('Power BI não respondeu: ' + url)


MODEL = {}


def modelo():
    m = http(f'{BASE}/public/reports/{KEY}/modelsAndExploration?preferReadOnlySession=true')
    mod = m['models'][0]
    MODEL.update(id=mod['id'], atualizado=mod.get('LastRefreshTime') or mod.get('lastRefreshTime'))
    return MODEL


def consulta(ent, cols, where=None, count=10000, restart=None):
    sel = []
    for c in cols:
        if c.startswith('sum:'):
            sel.append({'Aggregation': {'Expression': {'Column': {'Expression': {'SourceRef': {'Source': 't'}}, 'Property': c[4:]}}, 'Function': 0}, 'Name': c})
        else:
            sel.append({'Column': {'Expression': {'SourceRef': {'Source': 't'}}, 'Property': c}, 'Name': 't.' + c})
    q = {'Version': 2, 'From': [{'Name': 't', 'Entity': ent, 'Type': 0}], 'Select': sel}
    if where:
        q['Where'] = where
    win = {'Count': count}
    if restart:
        win['RestartTokens'] = restart
    body = {'version': '1.0.0', 'queries': [{'Query': {'Commands': [{'SemanticQueryDataShapeCommand': {'Query': q, 'Binding': {
        'Primary': {'Groupings': [{'Projections': list(range(len(cols)))}]}, 'DataReduction': {'DataVolume': 6, 'Primary': {'Window': win}},
        'Version': 1}, 'ExecutionMetricsKind': 1}}]}}], 'cancelQueries': [], 'modelId': MODEL['id']}
    r = http(f'{BASE}/public/reports/querydata?synchronous=true', body)
    ds = r['results'][0]['result']['data']['dsr']['DS'][0]
    vd = ds.get('ValueDicts') or {}
    n = len(cols)
    prev, schema, out = [None] * n, None, []
    for row in ds['PH'][0].get('DM0', []):
        schema = row.get('S', schema)
        C, R, Z = row.get('C', []), row.get('R', 0), row.get('Ø', 0)
        ci, cur = 0, []
        for i in range(n):
            if (R >> i) & 1:
                cur.append(prev[i])
                continue
            if (Z >> i) & 1:
                cur.append(None)
                continue
            v = C[ci]
            ci += 1
            dn = schema[i].get('DN') if schema and i < len(schema) else None
            if dn and dn in vd and isinstance(v, int):
                v = vd[dn][v]
            cur.append(v)
        prev = cur
        out.append(cur)
    return out, ds.get('RT')


def tudo(ent, cols, where=None):
    rows, rt, k = [], None, 0
    while True:
        r, rt = consulta(ent, cols, where, restart=rt)
        rows += r
        k += 1
        if not rt or k > 40:
            return rows


def onde(col, val):
    return [{'Condition': {'In': {'Expressions': [{'Column': {'Expression': {'SourceRef': {'Source': 't'}}, 'Property': col}}],
                                  'Values': [[{'Literal': {'Value': val}}]]}}}]


def enc(rows, cols):
    num = [c.startswith('sum:') for c in cols]
    is_str = [not num[i] and any(isinstance(x[i], str) for x in rows) for i in range(len(cols))]
    maps = [dict() for _ in cols]
    out = []
    for x in rows:
        o = []
        for i, v in enumerate(x):
            if not is_str[i]:
                try:
                    v = round(float(str(v).rstrip('DLM')) if isinstance(v, str) else (v or 0), 2)
                except ValueError:
                    v = 0
                o.append(v)
            elif v is None:
                o.append(-1)
            else:
                o.append(maps[i].setdefault(v, len(maps[i])))
        out.append(o)
    return {'c': [c[4:] if c.startswith('sum:') else c for c in cols], 'd': {str(i): list(maps[i]) for i in range(len(cols)) if is_str[i]}, 'r': out}


def main():
    saida = sys.argv[1]
    ult = date.today().year
    anos = [str(a) for a in range(ult - (int(sys.argv[2]) if len(sys.argv) > 2 else 6) + 1, ult + 1)]
    n_it = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    modelo()
    O = {}
    sub = {}
    for a in anos:
        rap = tudo('BD_Execucao dos RAP', RAPC, onde('Ano Lançamento', f"'{a}'"))
        emp = {}
        for ne, mes, cs, ns, mod, comp, cnpj, v in tudo('BD_valorempenhado', EMPC, onde('Ano Lançamento', f"'{a}'")):
            x = emp.setdefault(ne, {'mod': mod, 'comp': (comp or '').split(' ')[0], 'sub': {}})
            if cs:
                x['sub'][cs] = round(x['sub'].get(cs, 0) + (v or 0), 2)
                sub[cs] = ns
        itens = {}
        if int(a) > ult - n_it:
            for ne, desc, dt, op, q, vu, tot in tudo('Empenhos por NE tipo', ITC, onde('Ano Lançamento', f'{a}L')):
                d = datetime.fromtimestamp(dt / 1000, timezone.utc).strftime('%Y-%m-%d') if isinstance(dt, (int, float)) else None
                itens.setdefault(ne, []).append([desc, d, (op or ' ')[0], q, vu, tot])
        O[a] = {'rap': enc(rap, RAPC), 'emp': emp, 'itens': itens}
        print(a, len(rap), 'empenhos', sum(len(v) for v in itens.values()), 'itens', flush=True)
    disp = tudo('BD_Disponivel', DISPC)
    sig = tudo('Siglas_UGR', ['Código UG Responsável', 'UG Responsável', 'UGR'])
    O['meta'] = {'disp': enc(disp, DISPC), 'siglas': sig, 'sub': sub, 'atualizado': MODEL.get('atualizado')}
    if sum(len(O[a]['rap']['r']) for a in anos) < 1000:
        raise SystemExit('poucos registros retornados pelo Power BI: nada gravado')
    json.dump(O, open(saida, 'w', encoding='utf-8'), ensure_ascii=False)
    print(json.dumps({'atualizado': MODEL.get('atualizado'), 'anos': anos, 'credito': len(disp)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
