"""Processa o JSON coletado do PNCP e gera os arquivos de dados da página.
Uso: python3 -I processar.py <pncp_pregoes_ufpb.json> <pregoes_planilha.json> <saida_dir> [planilha_extra.json] [atas.json]
"""
import json, re, sys, os, hashlib, unicodedata
from collections import defaultdict

src, plan, out = sys.argv[1:4]
OUT = json.load(open(src, encoding='utf-8'))
PLAN = json.load(open(plan, encoding='utf-8'))
EXTRA = json.load(open(sys.argv[4], encoding='utf-8')) if len(sys.argv) > 4 else {'irps': [], 'contratos': []}
if len(sys.argv) > 5:  # atas coletadas à parte (coleta pelo navegador)
    for k, v in json.load(open(sys.argv[5], encoding='utf-8')).items():
        if k in OUT and v.get('atas') is not None:
            OUT[k]['atas'] = v['atas']
import datetime
def fone_fmt(f):
    d = re.sub(r'\D', '', f)
    if len(d) == 11: return f'({d[:2]}) {d[2:7]}-{d[7:]}'
    if len(d) == 10: return f'({d[:2]}) {d[2:6]}-{d[6:]}'
    return f
def contratos_de(compra, pregao_txt):
    num = str((compra or {}).get('numeroCompra') or '')
    ano = str((compra or {}).get('anoCompra') or '')
    res = []
    for c in EXTRA.get('contratos', []):
        m = re.match(r'0*(\d+)\s*/\s*(\d{4})', c.get('Nº da Modalidade', ''))
        if m and num and int(m.group(1)) == int(num) and m.group(2) == ano:
            res.append({k: c.get(k, '') for k in ['Contrato', 'Empresa', 'Objeto', 'Encerramento Original', 'Atual Encerramento', 'Gestor(es)', 'Contato dos Gestores', 'Fiscal(is)', 'Contatos dos(as) Fiscais', 'Valor Total Atual do Contrato', 'INSTALAÇÃO/GARANTIA/TREINAMENTO', 'Nº do Processo']})
    return res
os.makedirs(os.path.join(out, 'textos'), exist_ok=True)

def norm(s):
    s = unicodedata.normalize('NFD', s.lower())
    return ''.join(c for c in s if unicodedata.category(c) != 'Mn')

def clean(t):
    t = t.replace('\u00ad', '')
    t = re.sub(r'\s*\n\s*', '\n', t)
    t = re.sub(r'(\w) - (\w)', r'\1-\2', t)
    t = re.sub(r'[ \t]{2,}', ' ', t)
    return t.strip()

def docs_of(o):
    """Lista plana de documentos com páginas: (titulo, url, paginas)."""
    res = []
    for a in o.get('arquivos', []):
        if a.get('paginas'):
            res.append({'titulo': a.get('titulo') or a.get('tipo'), 'tipo': a.get('tipo'), 'url': a['url'], 'paginas': a['paginas']})
        for z in a.get('zip') or []:
            if z.get('paginas'):
                res.append({'titulo': os.path.basename(z['nome']), 'tipo': a.get('tipo'), 'url': a['url'], 'zip': a.get('titulo'), 'paginas': z['paginas']})
    return res

def paragraphs(text):
    """Quebra o texto de uma página em blocos de ~250-900 caracteres."""
    lines = [l.strip() for l in clean(text).split('\n') if l.strip()]
    blocks, cur = [], ''
    for l in lines:
        starts_new = bool(re.match(r'^(\d+(\.\d+)+\.?|[IVX]+\s*[-–.]|[a-z]\))\s', l)) or l.isupper()
        if cur and (starts_new and len(cur) > 200 or len(cur) > 900):
            blocks.append(cur); cur = l
        else:
            cur = (cur + ' ' + l).strip()
    if cur: blocks.append(cur)
    return blocks

# Padrões de campos (palavras normalizadas, sem acento)
CAMPOS = {
    'garantia': {
        'must': [r'garantia'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*(meses|mes|anos?)', r'prazo de garantia', r'garantia (minima|legal|do fabricante|de fabrica|contratual do produto)', r'on[- ]?site', r'balcao', r'defeito', r'vicio'],
        'malus': [r'garantia de (execucao|proposta)', r'seguro[- ]garantia', r'fianca bancaria', r'caucao', r'art\.? ?96', r'garantia contratual de', r'conta vinculada', r'garantia da execucao'],
    },
    'assistencia': {
        'must': [r'assistencia tecnica|chamado|atendimento tecnico|suporte tecnico|manutencao corretiva|rede autorizada|registro de ocorrencias|meios para contato'],
        'bonus': [r'horas', r'registro de ocorrencias|meios para contato|abertura de chamado|notificad', r'dias (uteis|corridos)', r'e-?mail', r'telefone|0800', r'prazo', r'garantia'],
        'malus': [],
    },
    'entrega': {
        'must': [r'prazo de entrega|entrega do(s)? (bem|bens|objeto|material|materiais|produto)|devera(o)? ser entregue|entregue(s)? (no|em|na)|entrega sera'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*dias', r'nota de empenho|empenho', r'local', r'almoxarifado', r'horario'],
        'malus': [],
    },
    'local': {
        'must': [r'local de entrega|endereco|almoxarifado central|campus i'],
        'bonus': [r'cidade universitaria|joao pessoa|cep|horario|segunda'],
        'malus': [],
    },
    'substituicao': {
        'must': [r'substitui|refazimento|reparad|corrigid'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*dias', r'prazo', r'defeito|vicio|desconformidade|rejeitad|recusad'],
        'malus': [],
    },
    'recebimento': {
        'must': [r'recebid[oa]s? (provisoriamente|definitivamente)|recebimento (provisorio|definitivo)'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*dias'],
        'malus': [],
    },
    'pagamento': {
        'must': [r'pagamento'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*dias', r'nota fiscal', r'liquidacao', r'atestad'],
        'malus': [r'pagamento antecipado'],
    },
    'vigencia': {
        'must': [r'vigencia da ata|prazo de vigencia|validade da ata|vigencia de'],
        'bonus': [r'\d+\s*\(?[a-z ]*\)?\s*(meses|ano)', r'prorrog'],
        'malus': [],
    },
    'sancoes': {
        'must': [r'multa'],
        'bonus': [r'%|por cento', r'atraso', r'moratoria', r'compensatoria'],
        'malus': [],
    },
}

def score(bn, spec):
    if not any(re.search(p, bn) for p in spec['must']): return 0
    s = 1 + sum(2 for p in spec['bonus'] if re.search(p, bn))
    s -= sum(4 for p in spec['malus'] if re.search(p, bn))
    if len(bn) < 80: s -= 1
    return s

RE_MESES = re.compile(r'garantia[^.;]{0,160}?(\d{1,3})\s*\(\s*([a-z ]+?)\s*\)\s*(meses|mes|anos?|dias)')
RE_MESES2 = re.compile(r'garantia[^.;]{0,160}?(\d{1,3})\s*(meses|mes|anos?)')
RE_EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
RE_DIAS = re.compile(r'(\d{1,3})\s*\(\s*[a-z ]+?\s*\)\s*dias\s*(uteis|corridos)?|(\d{1,3})\s*dias\s*(uteis|corridos)?')

def garantia_valor(blocks_n):
    cand = defaultdict(int)
    for bn in blocks_n:
        if any(re.search(p, bn) for p in CAMPOS['garantia']['malus']): continue
        for m in RE_MESES.finditer(bn):
            n = int(m.group(1)); u = m.group(3)
            meses = n * 12 if u.startswith('ano') else (n if u.startswith('mes') else None)
            if meses and 1 <= meses <= 120: cand[meses] += 1
        for m in RE_MESES2.finditer(bn):
            n = int(m.group(1)); u = m.group(2)
            meses = n * 12 if u.startswith('ano') else n
            if 1 <= meses <= 120: cand[meses] += 1
    return sorted(cand.items(), key=lambda x: (-x[1], -x[0]))

def dias_valor(blocks_n):
    cand = defaultdict(int)
    for bn in blocks_n:
        for m in RE_DIAS.finditer(bn):
            n = int(m.group(1) or m.group(3)); u = m.group(2) or m.group(4) or ''
            if 1 <= n <= 120: cand[(n, u)] += 1
    return sorted(cand.items(), key=lambda x: -x[1])

plan_by = defaultdict(list)
for p in PLAN:
    if p.get('seq'):
        plan_by[f"{p['cnpj']}/{p['ano']}/{p['seq']}"].append(p)

registros, chunk_store, chunk_ids = [], {}, {}
for k, o in OUT.items():
    ps = plan_by.get(k) or [{}]
    docs = docs_of(o)
    # Blocos com localização
    allb = []
    for di, d in enumerate(docs):
        for pi, pg in enumerate(d['paginas']):
            for b in paragraphs(pg):
                if len(b) < 40: continue
                allb.append((di, pi + 1, b, norm(b)))
    campos = {}
    for c, spec in CAMPOS.items():
        sc = [(score(bn, spec), di, pg, b) for di, pg, b, bn in allb]
        sc = [x for x in sc if x[0] >= 3]
        sc.sort(key=lambda x: -x[0])
        seen, top = set(), []
        for s, di, pg, b in sc:
            h = norm(b)[:120]
            if h in seen: continue
            seen.add(h); top.append({'t': b[:700], 'd': di, 'p': pg, 's': s})
            if len(top) >= 4: break
        campos[c] = top
    gar_n = [bn for di, pg, b, bn in allb if 'garantia' in bn]
    gv = garantia_valor(gar_n)
    ent_n = [bn for di, pg, b, bn in allb if score(bn, CAMPOS['entrega']) >= 3]
    ev = dias_valor(ent_n)
    emails = sorted({e.lower().rstrip('.') for _, _, b, _ in allb for e in RE_EMAIL.findall(b)})
    emails = [e for e in emails if not re.search(r'(example|exemplo|gov\.br$)', e) or 'ufpb' in e][:15]
    # Itens / fornecedores
    itens = o.get('itens') or []
    forn = defaultdict(lambda: {'itens': [], 'total': 0.0, 'cnpj': ''})
    for it in itens:
        for r in it.get('r') or []:
            f = forn[r['f']]; f['cnpj'] = r.get('cnpj') or ''; f['itens'].append(it['n']); f['total'] += r.get('vt') or 0
    compra = o.get('compra') or {}
    # Atas e contatos dos fornecedores (por CNPJ)
    atas = [a for a in (o.get('atas') or []) if not a.get('canc')]
    cont = {}
    for a in atas:
        for c in a.get('contatos') or []:
            x = cont.setdefault(c['cnpj'], {'emails': [], 'fones': [], 'rep': None, 'end': None, 'ata': a.get('num')})
            for e in c.get('emails') or []:
                if e not in x['emails']: x['emails'].append(e)
            for f in c.get('fones') or []:
                f = fone_fmt(f)
                if f not in x['fones']: x['fones'].append(f)
            x['rep'] = x['rep'] or c.get('rep'); x['end'] = x['end'] or c.get('end')
    # Texto completo para busca: blocos deduplicados entre pregões
    tx = []
    for di, pg, b, bn in allb:
        h = hashlib.md5(bn.encode()).hexdigest()[:12]
        tx.append([di, pg, b])
    fn = k.replace('/', '_') + '.json'
    json.dump({'docs': [{'titulo': d['titulo'], 'url': d['url'], 'zip': d.get('zip'), 'n': len(d['paginas'])} for d in docs], 'b': tx}, open(os.path.join(out, 'textos', fn), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    for p in ps:
        registros.append({
            'id': k, 'arquivo': fn,
            'pregao': p.get('pregao') or compra.get('numeroCompra') or k,
            'objeto': p.get('objeto') or compra.get('objetoCompra', ''),
            'modalidade': p.get('modalidade', ''), 'tipo': p.get('tipo', ''),
            'vigencia': p.get('vigencia', ''), 'situacao': p.get('situacao', ''),
            'homologado': p.get('homologado', ''), 'empenhado': p.get('empenhado', ''), 'exec': p.get('exec', ''),
            'obs': p.get('obs', ''), 'correcao': p.get('correcao'),
            'linkEdital': p.get('edital') or f"https://pncp.gov.br/app/editais/{k}", 'linkAta': p.get('ata', ''),
            'numeroCompra': compra.get('numeroCompra'), 'processo': compra.get('processo'),
            'linkSistema': compra.get('linkSistemaOrigem'),
            'abertura': compra.get('dataAberturaProposta'), 'encerramentoProposta': compra.get('dataEncerramentoProposta'),
            'objetoPNCP': (compra.get('objetoCompra') or '')[:600],
            'docs': [{'titulo': d['titulo'], 'url': d['url'], 'zip': d.get('zip'), 'n': len(d['paginas'])} for d in docs],
            'garantiaMeses': [m for m, _ in gv[:3]],
            'entregaDias': [f"{n} dias {u}".strip() for (n, u), _ in ev[:2]],
            'campos': campos, 'emails': emails,
            'nItens': len(itens), 'nHomologados': sum(1 for i in itens if i.get('r')),
            'itens': [{'n': i['n'], 'd': (i.get('d') or '')[:220], 'u': i.get('u'), 'q': i.get('q'), 'sit': i.get('sit'),
                       'r': [{'f': r['f'], 'vu': r.get('vu'), 'q': r.get('q')} for r in (i.get('r') or [])]} for i in itens],
            'fornecedores': sorted([{'nome': n, 'cnpj': v['cnpj'], 'itens': sorted(set(v['itens'])), 'total': round(v['total'], 2), 'contato': cont.get(re.sub(r'\D', '', v['cnpj'] or ''))} for n, v in forn.items()], key=lambda x: -x['total']),
            'atas': [{'num': a.get('num'), 'ini': a.get('ini'), 'fim': a.get('fim'), 'ass': a.get('ass'), 'arqs': a.get('arqs', [])} for a in atas],
            'contratos': contratos_de(compra, p.get('pregao')),
        })

registros.sort(key=lambda r: (r['situacao'] != 'Vigente', r['pregao']))
json.dump(registros, open(os.path.join(out, 'pregoes.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
json.dump({'atualizado': datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-3))).strftime('%d/%m/%Y %H:%M'), 'irps': EXTRA.get('irps', []), 'contratos': EXTRA.get('contratos', [])}, open(os.path.join(out, 'meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print(len(registros), 'registros')
