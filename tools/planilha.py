"""Converte a planilha "Pregões, IRPs e contratos" (resultado de spreadsheets.get com
includeGridData, campos formattedValue e hyperlink) nos JSON usados pela ferramenta.

Uso: python3 planilha.py <dump_sheets.json> <pregoes_planilha.json> <planilha_extra.json>
Correções conhecidas de links da planilha ficam em CORRECOES.
"""
import json, re, sys

CORRECOES = {
    'Pr 41/2025': (352, 'Link da planilha aponta para o Pr 44/2025 (sequencial 402); sequencial correto no PNCP: 352'),
}


def main():
    src, out_p, out_x = sys.argv[1:4]
    d = json.load(open(src, encoding='utf-8'))
    d = d.get('content', d)
    sheets = {s['properties']['title']: s for s in d['sheets']}

    def rows(title):
        s = sheets.get(title)
        if not s:
            return []
        res = []
        for r in s['data'][0].get('rowData', []):
            v = r.get('values', [])
            res.append(([(c.get('formattedValue') or '') for c in v], [c.get('hyperlink') or '' for c in v]))
        return res

    out = []
    for i, (vals, links) in enumerate(rows('Pregões 2026')):
        vals = vals + [''] * 14
        if not vals[1].strip() or vals[7].strip() not in ('Vigente', 'Encerrado'):
            continue
        ed = next((l for l in links if '/editais/' in l), '')
        at = next((l for l in links if '/atas/' in l), '')
        m = re.search(r'editais/(\d{14})/(\d{4})/0*(\d+)', ed) or re.search(r'atas/(\d{14})/(\d{4})/0*(\d+)', at)
        p = dict(linha=i + 1, pregao=' '.join(vals[1].split()), objeto=' '.join(vals[2].split()), modalidade=vals[3], tipo=vals[4],
                 vigencia=vals[5], situacao=vals[7].strip(), homologado=vals[8].strip(), empenhado=vals[9].strip(), exec=vals[10],
                 obs=' '.join(vals[12].split()), edital=ed, ata=at,
                 cnpj=m.group(1) if m else '', ano=int(m.group(2)) if m else 0, seq=int(m.group(3)) if m else 0)
        if p['pregao'] in CORRECOES:
            p['seq'], p['correcao'] = CORRECOES[p['pregao']]
        out.append(p)
    json.dump(out, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False)

    irps = []
    for vals, _ in rows('IRPs 2026')[1:]:
        r = [x.strip() for x in vals] + [''] * 12
        if r[1]:
            irps.append(dict(irp=r[1], objeto=r[2], oficio=r[3], abertura=r[4], encerramento=r[5], status=r[7], pregao=r[8], obs=r[9]))
    ct_rows = rows('Contratos')
    contratos = []
    if len(ct_rows) > 3:
        head = [x.strip() for x in ct_rows[2][0]]
        for vals, _ in ct_rows[3:]:
            r = [x.strip() for x in vals] + [''] * 30
            if r[5] or r[6]:
                contratos.append({h: r[i] for i, h in enumerate(head) if h})
    json.dump({'irps': irps, 'contratos': contratos}, open(out_x, 'w', encoding='utf-8'), ensure_ascii=False)
    print(len(out), 'pregões;', len(irps), 'IRPs;', len(contratos), 'contratos')


if __name__ == '__main__':
    main()
