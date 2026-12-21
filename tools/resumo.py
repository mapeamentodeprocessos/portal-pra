"""Resumo semanal do Portal de dados da PRA, em Markdown: atas que vencem, IRPs abertas,
contratos que encerram e o resultado da atualização. Usado pela rotina do GitHub para o
resumo da execução e para o aviso (issue) que chega por e-mail a quem acompanha o repositório.

Uso: python3 -I resumo.py <pasta_do_site> [relatorio.json]
"""
import datetime as dt
import json
import os
import sys

HOJE = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)).date()


def data_br(s):
    try:
        return dt.datetime.strptime(str(s).strip()[:10], '%d/%m/%Y').date()
    except ValueError:
        return None


def main():
    site = sys.argv[1]
    rel = {}
    if len(sys.argv) > 2 and os.path.exists(sys.argv[2]):
        rel = json.load(open(sys.argv[2], encoding='utf-8'))
    D = json.load(open(os.path.join(site, 'data', 'pregoes.json'), encoding='utf-8'))
    M = json.load(open(os.path.join(site, 'data', 'meta.json'), encoding='utf-8'))
    L = [f'# Portal de dados da PRA – resumo de {HOJE.strftime("%d/%m/%Y")}', '']

    atas = []
    for r in D:
        if r.get('situacao') != 'Vigente':
            continue
        v = data_br(r.get('vigencia'))
        if v and 0 <= (v - HOJE).days <= 60:
            atas.append(((v - HOJE).days, r))
    atas.sort(key=lambda x: x[0])
    L.append('## Atas que vencem em até 60 dias')
    L += [f'- **{"⚠️ " if d <= 30 else ""}{r["pregao"] if str(r["pregao"]).startswith("Pr") else "Pr " + str(r["pregao"])}** – {r["objeto"][:90]} · vence em {r["vigencia"]} ({d} dias)' for d, r in atas] or ['- Nenhuma.']

    irps = [i for i in M.get('irps', []) if (data_br(i.get('encerramento')) or dt.date.min) >= HOJE]
    L += ['', '## IRPs abertas']
    L += [f'- IRP {i.get("irp")} – {i.get("objeto", "")[:90]} · até {i.get("encerramento")}' for i in irps] or ['- Nenhuma.']

    cons = []
    for c in M.get('contratos', []):
        f = data_br(c.get('Atual Encerramento')) or data_br(c.get('Encerramento Original'))
        if f and 0 <= (f - HOJE).days <= 90:
            cons.append(((f - HOJE).days, c, f))
    cons.sort(key=lambda x: x[0])
    L += ['', '## Contratos que encerram em até 90 dias']
    L += [f'- Contrato {c.get("Contrato")} – {str(c.get("Empresa", ""))[:60]} · {c.get("Objeto", "")[:70]} · {f.strftime("%d/%m/%Y")} ({d} dias)' for d, c, f in cons] or ['- Nenhum.']

    if rel:
        L += ['', '## Atualização dos dados']
        novos = rel.get('novos') or []
        L.append(f'- Pregões novos: {len(novos) if isinstance(novos, list) else novos}')
        for k, nome in (('sigov', 'SIGov'), ('sipacIntegracao', 'SIPAC'), ('portalDadosAbertos', 'Portal da Transparência'), ('tesouroGerencial', 'Tesouro Gerencial')):
            v = rel.get(k)
            if isinstance(v, dict) and (v.get('erro') or v.get('erros')):
                L.append(f'- {nome}: falhou ({str(v.get("erro") or v.get("erros"))[:160]})')
            elif v is not None:
                L.append(f'- {nome}: ok')
        pn = rel.get('pncp') or {}
        if pn:
            if pn.get('mantidosDaUltimaColeta'):
                L.append(f"- PNCP: não respondeu ({rel.get('pncpAcesso', '?')}); mantidos os dados da última coleta boa para {pn['mantidosDaUltimaColeta']} pregões")
            else:
                L.append(f"- PNCP: ok ({pn.get('coletadosAgora', 0)} pregões coletados)")
        if rel.get('ocr') is not None:
            L.append(f'- Páginas escaneadas lidas por OCR: {rel["ocr"]}')
        c = rel.get('conferencia') or {}
        if c:
            L.append(f'- Autoconferência: {c.get("paginasOk", "?")} de {c.get("paginasTotal", "?")} páginas aprovadas')
        cat = rel.get('catalogo') or {}
        if cat:
            L.append(f'- Classificador: {cat.get("termosBase", "?")} termos na base, {cat.get("historico", "?")} itens no histórico')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
