"""Atualização automática da ferramenta de pregões da DIPA/UFPB, de ponta a ponta.

Uso: python3 -I atualizar.py --sheets sheets.json --estado DIR --anterior pregoes_atual.json --saida DIR

  --sheets    resposta de spreadsheets.get da planilha de pregões (ver ATUALIZAR.md)
  --estado    pasta com o estado salvo no artifact (tools/estado/*.json); pode estar vazia
  --anterior  o data/pregoes.json publicado hoje, usado como base de comparação
  --saida     pasta onde ficam os arquivos a publicar, já com os caminhos do artifact
              (data/pregoes.json, data/meta.json, data/textos/*.json, tools/estado/*.json)
              e o relatorio.json com o resumo da execução

Fontes: Google Sheets (lido antes, pelo conector), PNCP, SIGov/UFPB (dados SIAFI), site da PRA,
SIPAC público (processos e contratos) e arquivos de dados abertos do Portal da Transparência
(liquidações e pagamentos; sem chave). SIPAC e Portal são complementares: se falharem, o resto segue.
Nada é gravado em --saida se uma fonte essencial falhar ou devolver bem menos dados que a base atual.
"""
import argparse, gzip, json, os, shutil, subprocess, sys, time
import urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor

T = os.path.dirname(os.path.abspath(__file__))


def run(*args):
    t0 = time.time()
    p = subprocess.run([sys.executable, '-I', *args], capture_output=True, text=True)
    out = (p.stdout or '').strip().splitlines()
    print(f'[{os.path.basename(args[0])}] {time.time() - t0:.0f}s ·', out[-1] if out else '', flush=True)
    if p.returncode != 0:
        raise SystemExit(f'falhou: {os.path.basename(args[0])}\n{(p.stderr or p.stdout)[-1500:]}')
    return out[-1] if out else ''


def sonda_pncp():
    url = 'https://pncp.gov.br/api/pncp/v1/orgaos/24098477000110/compras/2026/287/arquivos'
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={'Accept': '*/*', 'User-Agent': 'DIPA-UFPB-coletor/1.0'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return f'{r.status}'
        except urllib.error.HTTPError as e:
            ultimo = f'HTTP {e.code}'
        except Exception as e:
            ultimo = type(e).__name__ + ': ' + str(e)[:120]
        time.sleep(5)
    return ultimo


def carregar(p, padrao):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return padrao


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sheets', required=True)
    ap.add_argument('--estado', required=True)
    ap.add_argument('--anterior', required=True)
    ap.add_argument('--saida', required=True)
    ap.add_argument('--pncp-cache', default='', help='pncp.json.gz da última coleta boa: usado se o PNCP não responder')
    ap.add_argument('--site', default='', help='cópia do painel publicado (index.html, lib/, data/): ativa a autoconferência')
    a = ap.parse_args()
    W = os.path.join(a.saida, '_trabalho')
    os.makedirs(W, exist_ok=True)
    est = lambda n: os.path.join(a.estado, n)
    rel = {'inicio': time.strftime('%d/%m/%Y %H:%M')}

    ANT = carregar(a.anterior, [])
    base_docs = sum(1 for r in ANT if r.get('docs') or r.get('itens'))

    # 1. Planilha
    plan, extra = os.path.join(W, 'pregoes_planilha.json'), os.path.join(W, 'planilha_extra.json')
    run(os.path.join(T, 'planilha.py'), a.sheets, plan, extra)
    P = carregar(plan, [])
    if len(P) < 0.8 * max(1, len(ANT)):
        raise SystemExit(f'a planilha trouxe {len(P)} pregões, a base tem {len(ANT)}: leitura incompleta, nada publicado')

    # 2. Coletas em paralelo (cada fonte num servidor diferente, cada uma com o seu ritmo)
    pncp, sg, pra = os.path.join(W, 'pncp.json'), os.path.join(W, 'sigov.json'), os.path.join(W, 'pra.json')
    sg_est, pra_est = os.path.join(W, 'sigov_pag.json'), os.path.join(W, 'pra_atas.json')
    pt_est, sp_est = os.path.join(W, 'portal_est.json'), os.path.join(W, 'sipac_est.json')
    for nome, dest in (('sigov_pag.json', sg_est), ('pra_atas.json', pra_est), ('portal.json', pt_est), ('sipac.json', sp_est)):
        shutil.copy(est(nome), dest) if os.path.exists(est(nome)) else open(dest, 'w').write('{}')
    rel['pncpAcesso'] = sonda_pncp()
    pncp_ok = rel['pncpAcesso'].startswith('200')
    with ThreadPoolExecutor(4) as ex:
        f_pn = ex.submit(run, os.path.join(T, 'coletor.py'), plan, pncp) if pncp_ok else None
        f_sg = ex.submit(run, os.path.join(T, 'sigov_coletor.py'), sg, sg_est)
        f_pr = ex.submit(run, os.path.join(T, 'pra_coletor.py'), pra, pra_est)
        f_pt = ex.submit(run, os.path.join(T, 'portal_coletor.py'), a.anterior, pt_est)
        res = {}
        try:  # fonte complementar: falha não impede a atualização
            rel['portalDadosAbertos'] = json.loads(f_pt.result())
        except (SystemExit, ValueError) as e:
            rel['portalDadosAbertos'] = {'erro': str(e)[-300:]}
        for nome, f in (('pncpColeta', f_pn), ('sigov', f_sg), ('pra', f_pr)):
            if f is None:
                res[nome] = '{}'
                continue
            try:
                res[nome] = f.result()
            except SystemExit as e:
                raise SystemExit(f'{nome}: {e}')
    rel['sigov'], rel['pra'] = json.loads(res['sigov']), json.loads(res['pra'])
    PN = carregar(pncp, {}) if pncp_ok else {}
    tem = lambda v: bool(v and (v.get('arquivos') or v.get('itens')))
    coletados = sum(1 for v in PN.values() if tem(v))
    usados_cache = 0
    if coletados < 0.9 * base_docs and a.pncp_cache and os.path.exists(a.pncp_cache):
        # PNCP fora do ar ou bloqueado: mantém os dados da última coleta boa para os pregões que vieram vazios
        with gzip.open(a.pncp_cache, 'rt', encoding='utf-8') as fh:
            CACHE = json.load(fh)
        for k, v in CACHE.items():
            if not tem(PN.get(k)) and tem(v):
                PN[k] = v
                usados_cache += 1
        json.dump(PN, open(pncp, 'w', encoding='utf-8'), ensure_ascii=False)
    com_dados = sum(1 for v in PN.values() if tem(v))
    rel['pncp'] = {'pregoes': len(PN), 'comDados': com_dados, 'coletadosAgora': coletados, 'mantidosDaUltimaColeta': usados_cache}
    if coletados >= 0.9 * base_docs:  # coleta nova e completa: vira o novo cache
        os.makedirs(os.path.join(a.saida, 'cache'), exist_ok=True)
        with gzip.open(os.path.join(a.saida, 'cache', 'pncp.json.gz'), 'wt', encoding='utf-8') as fh:
            json.dump(PN, fh, ensure_ascii=False)
    try:
        rel['ocr'] = json.loads(res['pncpColeta']).get('ocr')
    except (ValueError, AttributeError):
        pass
    if com_dados < 0.9 * base_docs:
        raise SystemExit(f'PNCP devolveu dados de {com_dados} pregões (base atual: {base_docs}): nada publicado')

    # 3. Processamento base
    D = os.path.join(W, 'data')
    run(os.path.join(T, 'processar.py'), pncp, plan, D, extra)
    preg, meta = os.path.join(D, 'pregoes.json'), os.path.join(D, 'meta.json')

    # 4. SIGov (empenhos, itens empenhados, pagamentos e notas fiscais)
    rel['sigovIntegracao'] = run(os.path.join(T, 'sigov.py'), sg, pncp, preg)

    # 5. Site da PRA
    rel['praIntegracao'] = run(os.path.join(T, 'pra.py'), pra, pncp, preg, meta)

    # 5b. SIPAC público (processos de recebimento e de compra, contratos) — complementar
    sp = os.path.join(W, 'sipac.json')
    try:
        rel['sipac'] = json.loads(run(os.path.join(T, 'sipac_coletor.py'), preg, sp, sp_est))
        rel['sipacIntegracao'] = run(os.path.join(T, 'sipac.py'), sp, preg, meta)
    except (SystemExit, ValueError) as e:
        rel['sipac'] = {'erro': str(e)[-300:]}
        E = carregar(sp_est, {})  # mantém o que já foi coletado nas semanas anteriores
        if E.get('proc'):
            json.dump({'proc': {k: v for k, v in E['proc'].items() if v.get('det')}, 'contratos': E.get('contratos', [])},
                      open(sp, 'w', encoding='utf-8'), ensure_ascii=False)
            rel['sipacIntegracao'] = run(os.path.join(T, 'sipac.py'), sp, preg, meta) + ' (dados da coleta anterior)'

    # 5c. Execução orçamentária (Tesouro Gerencial, pelo painel Power BI público da PRA) — complementar
    try:
        rel['tesouroGerencial'] = json.loads(run(os.path.join(T, 'bi_coletor.py'), os.path.join(W, 'bi_raw.json')))
        run(os.path.join(T, 'bi.py'), os.path.join(W, 'bi_raw.json'), os.path.join(a.saida, 'publicar', 'data', 'bi'))
        rel['catalogo'] = json.loads(run(os.path.join(T, 'catalogo.py'), os.path.join(a.saida, 'publicar', 'data', 'bi'), os.path.join(T, 'catalogo_base.txt'),
                                         os.path.join(a.saida, 'publicar', 'data', 'catalogo.json')))
    except (SystemExit, ValueError) as e:
        rel['tesouroGerencial'] = {'erro': str(e)[-300:]}

    # 6. Datas de liquidação (Portal: API guardada + dados abertos) + pagamentos e NF do SIGov
    PT = carregar(pt_est, {})
    SGP = carregar(sg_est, {})
    junto = {ne: {'rel': list(v.get('rel', [])) if isinstance(v, dict) else v, 'obs': (v.get('obs') or '') if isinstance(v, dict) else ''}
             for ne, v in PT.items() if not ne.startswith('_')}
    for ne, v in SGP.items():
        x = junto.setdefault(ne, {'rel': [], 'obs': ''})
        for d, obs, doc, val in v.get('pag', []):
            if not any(r[2] == doc for r in x['rel']):
                x['rel'].append([d, 'Pagamento', doc, val])
            if obs and obs not in x['obs']:
                x['obs'] = (x['obs'] + ' | ' + obs).strip(' |')
    pt = os.path.join(W, 'portal.json')
    json.dump(junto, open(pt, 'w', encoding='utf-8'), ensure_ascii=False)
    rel['datas'] = run(os.path.join(T, 'portal.py'), pt, preg)

    # 7. Conferência final e montagem da pasta de publicação
    R = carregar(preg, [])
    eq = [e for r in R for e in r.get('empenhos', []) if e.get('nd') == '449052']
    rel['resultado'] = {'pregoes': len(R), 'empenhos': sum(len(r.get('empenhos', [])) for r in R),
                        'equipamentos': len(eq), 'comNF': sum(1 for e in eq if e.get('nf')), 'comLiquidacao': sum(1 for e in eq if e.get('liqDt')),
                        'anterior': {'pregoes': len(ANT), 'empenhos': sum(len(r.get('empenhos', [])) for r in ANT)}}
    if rel['resultado']['empenhos'] < 0.9 * rel['resultado']['anterior']['empenhos']:
        raise SystemExit(f"empenhos caíram de {rel['resultado']['anterior']['empenhos']} para {rel['resultado']['empenhos']}: nada publicado")
    ids_ant = {r['id'] for r in ANT}
    rel['novos'] = [r.get('pregao') for r in R if r['id'] not in ids_ant]

    PUB = os.path.join(a.saida, 'publicar')
    os.makedirs(os.path.join(PUB, 'data', 'textos'), exist_ok=True)
    os.makedirs(os.path.join(PUB, 'tools', 'estado'), exist_ok=True)
    shutil.copy(preg, os.path.join(PUB, 'data', 'pregoes.json'))
    shutil.copy(meta, os.path.join(PUB, 'data', 'meta.json'))
    for f in os.listdir(os.path.join(D, 'textos')):
        shutil.copy(os.path.join(D, 'textos', f), os.path.join(PUB, 'data', 'textos', f))
    shutil.copy(sg_est, os.path.join(PUB, 'tools', 'estado', 'sigov_pag.json'))
    shutil.copy(pra_est, os.path.join(PUB, 'tools', 'estado', 'pra_atas.json'))
    shutil.copy(pt_est, os.path.join(PUB, 'tools', 'estado', 'portal.json'))
    shutil.copy(sp_est, os.path.join(PUB, 'tools', 'estado', 'sipac.json'))
    # 8. Autoconferência: abre o painel como ficará e confere números e páginas antes de liberar
    if a.site:
        C = os.path.join(a.saida, 'conferencia')
        p = subprocess.run([sys.executable, '-I', os.path.join(T, 'conferir.py'), '--site', a.site, '--novo', PUB, '--saida', C],
                           capture_output=True, text=True, timeout=1800)
        rel['conferencia'] = carregar(os.path.join(C, 'conferencia.json'), {'ok': False, 'falhas': [(p.stderr or p.stdout)[-500:]]})
        if p.returncode != 0:
            shutil.rmtree(os.path.join(a.saida, 'publicar_bloqueado'), ignore_errors=True)
            os.rename(PUB, os.path.join(a.saida, 'publicar_bloqueado'))
            json.dump(rel, open(os.path.join(a.saida, 'relatorio.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            raise SystemExit('autoconferência reprovou a atualização, nada publicado: ' + ' | '.join(rel['conferencia'].get('falhas', []))[:1500])
    rel['fim'] = time.strftime('%d/%m/%Y %H:%M')
    json.dump(rel, open(os.path.join(a.saida, 'relatorio.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(rel, ensure_ascii=False))


if __name__ == '__main__':
    main()
