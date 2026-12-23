"""Atualização diária só da execução orçamentária (Tesouro Gerencial, pelo painel Power BI público da PRA).

O painel do Tesouro Gerencial é atualizado todo dia de manhã; o resto das fontes segue na rodada semanal.
Este script baixa o painel, monta data/bi e data/catalogo.json, confere se os números fazem sentido,
abre o portal com os dados novos (autoconferência) e só então deixa os arquivos prontos para gravar.

Uso: python3 -I atualizar_tesouro.py --saida <pasta> --site <pasta do portal>
Sai com código 0 e escreve <saida>/status.txt com "novo", "igual" ou o motivo de não gravar.
"""
import argparse, json, os, shutil, subprocess, sys, time

T = os.path.dirname(os.path.abspath(__file__))


def run(*args, timeout=1800):
    t0 = time.time()
    p = subprocess.run([sys.executable, '-I', *args], capture_output=True, text=True, timeout=timeout)
    out = (p.stdout or '').strip().splitlines()
    print(f'[{os.path.basename(args[0])}] {time.time() - t0:.0f}s ·', out[-1][:300] if out else '', flush=True)
    if p.returncode != 0:
        raise SystemExit(f'falhou: {os.path.basename(args[0])}\n{(p.stderr or p.stdout)[-1500:]}')
    return out[-1] if out else ''


def carregar(p, padrao):
    try:
        return json.load(open(p, encoding='utf-8'))
    except Exception:
        return padrao


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--saida', required=True)
    ap.add_argument('--site', required=True)
    a = ap.parse_args()
    W = os.path.join(a.saida, '_trabalho')
    PUB = os.path.join(a.saida, 'publicar')
    BI = os.path.join(PUB, 'data', 'bi')
    for d in (W, BI):
        os.makedirs(d, exist_ok=True)
    status = lambda s: open(os.path.join(a.saida, 'status.txt'), 'w', encoding='utf-8').write(s)

    velho = carregar(os.path.join(a.site, 'data', 'bi', 'meta.json'), {})
    tg = json.loads(run(os.path.join(T, 'bi_coletor.py'), os.path.join(W, 'bi_raw.json')))
    if tg.get('atualizado') and tg['atualizado'] == velho.get('atualizado'):
        print('Tesouro Gerencial sem atualização nova desde', tg['atualizado'])
        return status('igual')
    run(os.path.join(T, 'bi.py'), os.path.join(W, 'bi_raw.json'), BI)
    run(os.path.join(T, 'catalogo.py'), BI, os.path.join(T, 'catalogo_base.txt'), os.path.join(PUB, 'data', 'catalogo.json'))

    # Sanidade: um painel incompleto não pode substituir dados bons
    novo = carregar(os.path.join(BI, 'meta.json'), {})
    falhas = []
    if not novo.get('disp', {}).get('r'):
        falhas.append('crédito disponível veio vazio')
    for ano in velho.get('anos', []):
        if ano not in novo.get('anos', []):
            falhas.append(f'exercício {ano} sumiu')
            continue
        n_v = len(carregar(os.path.join(a.site, 'data', 'bi', f'{ano}.json'), {}).get('rows', []))
        n_n = len(carregar(os.path.join(BI, f'{ano}.json'), {}).get('rows', []))
        if n_v and n_n < 0.9 * n_v:
            falhas.append(f'exercício {ano}: {n_n} linhas, antes {n_v}')
    if falhas:
        print('Não gravado:', '; '.join(falhas))
        return status('não gravado: ' + '; '.join(falhas))

    C = os.path.join(a.saida, 'conferencia')
    p = subprocess.run([sys.executable, '-I', os.path.join(T, 'conferir.py'), '--site', a.site, '--novo', PUB, '--saida', C],
                       capture_output=True, text=True, timeout=1800)
    conf = carregar(os.path.join(C, 'conferencia.json'), {'ok': False, 'falhas': [(p.stderr or p.stdout)[-500:]]})
    print('autoconferência:', json.dumps({k: conf.get(k) for k in ('ok', 'paginasOk', 'paginasTotal', 'falhas')}, ensure_ascii=False))
    if p.returncode != 0 or not conf.get('ok'):
        shutil.rmtree(PUB, ignore_errors=True)
        return status('não gravado: autoconferência reprovou: ' + ' | '.join(conf.get('falhas', []))[:800])
    status('novo ' + str(tg.get('atualizado')))


if __name__ == '__main__':
    main()
