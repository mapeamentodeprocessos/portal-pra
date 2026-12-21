"""Autoconferência do Painel de dados da PRA antes de publicar.

Uso: python3 -I conferir.py --site DIR --novo DIR --saida DIR

  --site   cópia do painel publicado hoje (index.html, lib/, data/…): é a base de comparação
  --novo   pasta com os arquivos que a atualização quer publicar (saida/publicar)
  --saida  onde gravar conferencia.json e as fotos de cada página (fotos/*.jpg)

Monta o painel como ficará depois da publicação (o publicado com os arquivos novos por cima),
abre cada página num navegador sem janela e confere:
  - números: exercícios encerrados não podem perder empenhos; o exercício atual não pode cair mais de 5%;
    nenhum arquivo de exercício pode perder mais de 10% das linhas;
  - páginas: carregam sem erro de programa, mostram o conteúdo esperado (indicadores, tabelas, cartões)
    e não exibem NaN, undefined, Infinity ou [object …];
  - celular: nenhuma página principal fica mais larga que a tela.
Sai com código 1 se houver alguma falha, e então nada deve ser publicado.
Precisa de: pip install playwright --break-system-packages e python3 -m playwright install chromium
(se o navegador não puder ser instalado, a parte das páginas é pulada e isso vira um aviso).
"""
import argparse, functools, http.server, json, os, re, shutil, sys, tempfile, threading, time

RUIM = re.compile(r'\bNaN\b|\bundefined\b|\bInfinity\b|\[object \w+\]')


def carregar(p, padrao=None):
    try:
        return json.load(open(p, encoding='utf-8'))
    except (FileNotFoundError, ValueError):
        return padrao


def montar(site, novo):
    """Cópia temporária do painel com os arquivos novos por cima."""
    D = tempfile.mkdtemp(prefix='painel-')
    for raiz, base in ((site, False), (novo, True)):
        if not raiz or not os.path.isdir(raiz):
            continue
        for dp, _, fs in os.walk(raiz):
            rel = os.path.relpath(dp, raiz)
            if rel.split(os.sep)[0] in ('tools', 'saida', '_trabalho'):
                continue
            os.makedirs(os.path.join(D, rel), exist_ok=True)
            for f in fs:
                dst = os.path.join(D, rel, f)
                if os.path.exists(dst):
                    os.remove(dst)
                try:
                    os.link(os.path.join(dp, f), dst)
                except OSError:
                    shutil.copy(os.path.join(dp, f), dst)
    return D


def conferir_numeros(site, D, falhas, avisos):
    velho, novo = carregar(os.path.join(site, 'data/bi/meta.json'), {}), carregar(os.path.join(D, 'data/bi/meta.json'), {})
    if not novo:
        falhas.append('data/bi/meta.json ausente ou ilegível')
        return {}
    res = {}
    anos = sorted(int(a) for a in novo.get('anos', []))
    atual = max(anos) if anos else None
    for a in anos:
        n = (novo.get('resumo', {}).get(str(a)) or {}).get('emp') or 0
        v = (velho.get('resumo', {}).get(str(a)) or {}).get('emp') or 0
        res[a] = {'empenhado': round(n, 2), 'antes': round(v, 2)}
        if v and n < v * (0.95 if a == atual else 0.98):
            falhas.append(f'empenhado de {a} caiu de R$ {v:,.0f} para R$ {n:,.0f}'.replace(',', '.'))
        rn = carregar(os.path.join(D, f'data/bi/{a}.json'), {})
        rv = carregar(os.path.join(site, f'data/bi/{a}.json'), {})
        ln = len(rn.get('rows', rn) if isinstance(rn, dict) else rn)
        lv = len(rv.get('rows', rv) if isinstance(rv, dict) else rv)
        res[a]['linhas'], res[a]['linhasAntes'] = ln, lv
        if lv and ln < 0.9 * lv:
            falhas.append(f'exercício {a}: linhas caíram de {lv} para {ln}')
    P = carregar(os.path.join(D, 'data/pregoes.json'), [])
    if not P:
        falhas.append('data/pregoes.json ausente ou vazio')
    sem = [r.get('pregao') for r in P if not r.get('objeto')]
    if len(sem) > 0.1 * max(1, len(P)):
        avisos.append(f'{len(sem)} pregões sem objeto')
    return res


class Quieto(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def servir(D):
    h = functools.partial(Quieto, directory=D)
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), h)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def conferir_paginas(D, fotos, falhas, avisos):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        avisos.append('playwright não instalado: páginas não conferidas')
        return []
    P = carregar(os.path.join(D, 'data/pregoes.json'), [])
    preg = '#pregao-' + P[0]['id'].replace('/', '-') if P else None
    # rota, seletor que precisa existir, quantidade mínima, clique opcional para descer um nível
    R = [('capa', '#capa .kp-cap', 5, None), ('docs', '#docs-app .dg-tipo', 10, None), ('inicio', '#ini .kpi b', 6, None), ('inicio', '.ciclo .cp', 7, None), ('mapa', '#mapa tbody tr', 10, None), ('atas', '#ats tbody tr', 10, None), ('catalogo', '#cat .kpi b', 4, None), ('chat', '#wa-list .wa-m', 1, None), ('catalogo', '.csl .cso', 30, None), ('analises', '#anl .ec canvas', 6, None),
         ('busca', '#list > *', 1, None), ('bi-unidades', '#bib .bcard', 2, None),
         ('bi-empenhos', '#bib table tbody tr', 5, None), ('bi-itens', '#bib .bcard, #bib table', 1, None),
         ('bi-modalidade', '#bib .bcard', 1, None), ('bi-centros', '#bib table tbody tr', 5, None),
         ('bi-rap', '#bib .bcard', 1, None), ('bi-credito', '#bib .bcard, #bib table', 1, None),
         ('unidades', '#ent .uc', 10, '#ent .uc'), ('fornecedores', '#ent table tbody tr', 10, '#ent table tbody a'),
         ('painel', '#v-painel table, #v-painel .card', 1, None), ('fontes', '#fon table tbody tr', 5, None)]
    if preg:
        R.append((preg[1:], '#v-pregao h1, #v-pregao h2', 1, None))
    pags = []
    srv = servir(D)
    base = f'http://127.0.0.1:{srv.server_address[1]}/index.html'
    try:
        with sync_playwright() as pw:
            try:
                b = pw.chromium.launch()
            except Exception as e:
                avisos.append(f'navegador indisponível ({str(e)[:120]}): páginas não conferidas')
                return []
            for largura, altura, tipo in ((1280, 800, 'tela'), (420, 860, 'celular')):
                pg = b.new_page(viewport={'width': largura, 'height': altura})
                pg.add_init_script("try{localStorage.setItem('pra-pref','{\"guia\":1}')}catch(e){}")
                erros = []
                pg.on('pageerror', lambda e: erros.append(str(e)[:300]))
                pg.on('console', lambda m: m.type == 'error' and '127.0.0.1' in (m.location or {}).get('url', '127.0.0.1')
                      and 'Failed to load resource' not in m.text and erros.append(m.text[:300]))
                pg.goto(base + '#inicio', wait_until='domcontentloaded')
                pg.wait_for_timeout(2500)
                rotas = R if tipo == 'tela' else [r for r in R if r[0] in ('inicio', 'mapa', 'analises', 'busca', 'bi-empenhos', 'unidades', 'fornecedores')][::1]
                vistas = set()
                for n, (rota, sel, minimo, clique) in enumerate(rotas):
                    if tipo == 'celular' and rota in vistas:
                        continue
                    vistas.add(rota)
                    t0 = time.time()
                    antes = len(erros)
                    pg.evaluate(f"location.hash={json.dumps('#' + rota)}")
                    ok, msg = True, ''
                    try:
                        pg.wait_for_function('([s,m])=>document.querySelectorAll(s).length>=m', arg=[sel, minimo], timeout=25000)
                    except Exception:
                        ok, msg = False, f'esperava ao menos {minimo} de "{sel}", achou {pg.evaluate("s=>document.querySelectorAll(s).length", sel)}'
                    if ok and clique:
                        try:
                            pg.click(clique, timeout=5000)
                            pg.wait_for_function("()=>document.querySelector('#ent .hero h1')?.textContent.trim().length>1", timeout=25000)
                            pg.wait_for_timeout(600)
                        except Exception:
                            ok, msg = False, f'a página de detalhe aberta a partir de "{clique}" não carregou'
                    pg.wait_for_timeout(700)
                    texto = pg.evaluate("()=>[...document.querySelectorAll('main > section')].filter(s=>!s.hidden).map(s=>s.innerText).join('\\n')")
                    ruim = RUIM.findall(texto)
                    if ruim:
                        ok, msg = False, (msg + ' · ' if msg else '') + 'texto com ' + ', '.join(sorted(set(ruim)))
                    if len(erros) > antes:
                        ok, msg = False, (msg + ' · ' if msg else '') + 'erro de programa: ' + erros[antes]
                    larg = pg.evaluate('document.documentElement.scrollWidth-innerWidth')
                    if tipo == 'celular' and larg > 2:
                        ok, msg = False, (msg + ' · ' if msg else '') + f'página {larg}px mais larga que a tela'
                    foto = os.path.join(fotos, f'{tipo}-{n:02d}-{re.sub(r"[^a-z0-9-]+", "-", rota)[:40]}.jpg')
                    pg.screenshot(path=foto, type='jpeg', quality=70)
                    pags.append({'tipo': tipo, 'rota': rota, 'ok': ok, 'msg': msg, 'seg': round(time.time() - t0, 1), 'foto': os.path.relpath(foto, os.path.dirname(fotos))})
                    if not ok:
                        falhas.append(f'{tipo} #{rota}: {msg}')
                pg.close()
            b.close()
    finally:
        srv.shutdown()
    return pags


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--site', required=True)
    ap.add_argument('--novo', default='')
    ap.add_argument('--saida', required=True)
    a = ap.parse_args()
    fotos = os.path.join(a.saida, 'fotos')
    os.makedirs(fotos, exist_ok=True)
    falhas, avisos = [], []
    D = montar(a.site, a.novo)
    try:
        if not os.path.exists(os.path.join(D, 'index.html')):
            falhas.append('index.html do painel não encontrado em --site')
        num = conferir_numeros(a.site, D, falhas, avisos)
        pags = conferir_paginas(D, fotos, falhas, avisos) if not falhas else []
    finally:
        shutil.rmtree(D, ignore_errors=True)
    r = {'ok': not falhas, 'quando': time.strftime('%d/%m/%Y %H:%M'), 'falhas': falhas, 'avisos': avisos,
         'numeros': num, 'paginas': pags, 'paginasOk': sum(p['ok'] for p in pags), 'paginasTotal': len(pags)}
    json.dump(r, open(os.path.join(a.saida, 'conferencia.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: r[k] for k in ('ok', 'falhas', 'avisos', 'paginasOk', 'paginasTotal')}, ensure_ascii=False))
    sys.exit(0 if r['ok'] else 1)


if __name__ == '__main__':
    main()
