"""Coleta os posts de pregões do site da PRA/UFPB (API pública do WordPress) e os contatos dos
fornecedores nas atas consolidadas publicadas lá, no formato lido pelo pra.py.

Uso: python3 -I pra_coletor.py <saida_pra.json> <estado_atas_pra.json>
O estado guarda os contatos já extraídos de cada PDF de ata, para baixar só as atas novas.
"""
import html, json, re, sys, time, urllib.request, urllib.error
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from coletor import pdf_pages, contatos  # noqa: E402

API = 'https://www.pra.ufpb.br/wp-json/wp/v2/'
MESES = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']


def get(url, binary=False, tries=4):
    for t in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'DIPA-UFPB-ferramenta-pregoes/1.0'})
            with urllib.request.urlopen(req, timeout=120) as r:
                d = r.read()
            return d if binary else json.loads(d.decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (400, 404):
                return None
            time.sleep(3 * (t + 1))
        except Exception:
            time.sleep(3 * (t + 1))
    return None


def texto(h):
    h = re.sub(r'<br\s*/?>|</p>|</td>|</li>', '\n', h, flags=re.I)
    return html.unescape(re.sub(r'<[^>]+>', '', h))


def parse(p):
    c = p['content']['rendered']
    tx = texto(c)
    m = lambda rx: (re.search(rx, tx, re.I) or [None, None])[1]
    links = []
    for a in re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', c, re.I | re.S):
        href = html.unescape(a.group(1))
        if 'wp-content/uploads' in href:
            links.append([texto(a.group(2)).strip(), re.sub(r'^http://', 'https://', href)])
    y, mo, d = p['date'][:10].split('-')
    return {'u': p['link'], 't': texto(p['title']['rendered']).strip(), 'pub': f'{int(d)} de {MESES[int(mo) - 1]} de {y}',
            's': m(r'Data da sess[ãa]o:?\s*(\d{2}/\d{2}/\d{4})'), 'h': m(r'Hor[áa]rio:?\s*(\d{1,2}[:h]\d{2}h?)'),
            'proc': m(r'(\d{5}\.?\d{4,6}/\d{4}-\d{2})'), 'atas': bool(re.search(r'atas? de registro', tx, re.I)), 'links': links}


def main():
    saida, estado_p = sys.argv[1:3]
    try:
        EST = json.load(open(estado_p, encoding='utf-8'))
    except FileNotFoundError:
        EST = {}
    cats = get(API + 'categories?slug=pregoes-e-dispensa') or []
    cat = cats[0]['id'] if cats else 3
    posts = []
    for pg in range(1, 30):
        lote = get(f'{API}posts?categories={cat}&per_page=100&page={pg}&_fields=link,title,date,content')
        if not lote:
            break
        posts += [parse(p) for p in lote]
        if len(lote) < 100:
            break
    if not posts:
        raise SystemExit('site da PRA não respondeu: nada gravado')

    cont = {}
    novas = 0
    for p in posts:
        for rot, u in p['links']:
            if not (re.search(r'\bata', rot, re.I) and u.lower().endswith('.pdf')):
                continue
            if u not in EST:
                data = get(u, binary=True)
                if not data or data[:5] != b'%PDF-':
                    continue
                try:
                    EST[u] = contatos(pdf_pages(data))
                except Exception:
                    EST[u] = []
                novas += 1
            for c in EST[u]:
                x = cont.setdefault(c['cnpj'], {'cnpj': c['cnpj'], 'emails': [], 'fones': [], 'rep': None, 'end': None, 'fonte': []})
                for k in ('emails', 'fones'):
                    for v in c.get(k) or []:
                        if v not in x[k]:
                            x[k].append(v)
                x['rep'] = x['rep'] or c.get('rep')
                x['end'] = x['end'] or c.get('end')
                if p['t'][:40] not in x['fonte']:
                    x['fonte'].append(p['t'][:40])
    json.dump({'posts': posts, 'cont': cont}, open(saida, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(EST, open(estado_p, 'w', encoding='utf-8'), ensure_ascii=False)
    print(json.dumps({'posts': len(posts), 'atasNovas': novas, 'fornecedoresComContato': len(cont)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
