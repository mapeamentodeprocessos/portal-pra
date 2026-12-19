"""Coleta do portal público do SIPAC/UFPB (sem login): processos e contratos.

Uso: python3 -I sipac_coletor.py <data/pregoes.json> <saida_sipac.json> <estado_sipac.json>

1. Processos de cada fornecedor de material permanente (consulta pública pelo nome do interessado;
   a busca pelo CNPJ não devolve resultados no portal público).
   O assunto dos processos de recebimento traz "DANFE: nº; VALOR; EMPENHO: 2026NEnnnn", o que liga
   empenho → processo → nota fiscal mesmo antes do pagamento. Para esses processos, o detalhe traz a
   data de autuação (entrada no almoxarifado), o atestado de recebimento, os documentos públicos e a
   unidade onde o processo está agora.
2. Processo de compra de cada pregão (pelo número 23074.xxxxxx/aaaa-dd): situação, localização e documentos.
3. Contratos publicados no portal público.

Atenção: depois de paginar um resultado, o portal guarda a página na sessão e a busca seguinte por
nome volta vazia; por isso o coletor volta à página 1 ao terminar cada fornecedor.
Respeito ao servidor da UFPB: uma requisição a cada 1,2 s; a lista de cada fornecedor vem da mais
recente para a mais antiga e a paginação para quando encontra processos já conhecidos.
Os nomes de usuários que aparecem nas movimentações não são guardados.
"""
import html, http.cookiejar, json, re, sys, time, urllib.parse, urllib.request, urllib.error

BASE = 'https://sipac.ufpb.br'
PAUSA = 1.2
MAX_DETALHES = int(__import__('os').environ.get('SIPAC_MAX_DETALHES', '900'))
stats = {'req': 0, 'erros': 0}
_ult = [0.0]
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
op.addheaders = [('User-Agent', 'DIPA-UFPB-ferramenta-pregoes/1.0')]


def req(path, data=None, tries=4):
    for t in range(tries):
        esp = PAUSA - (time.time() - _ult[0])
        if esp > 0:
            time.sleep(esp)
        _ult[0] = time.time()
        stats['req'] += 1
        try:
            body = urllib.parse.urlencode(data).encode() if data is not None else None
            with op.open(BASE + path if path.startswith('/') else path, body, timeout=90) as r:
                return r.read().decode('iso-8859-1', 'replace')
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(10 * (t + 1))
        except Exception:
            time.sleep(10 * (t + 1))
    stats['erros'] += 1
    return None


def txt(h):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', h or ''))).strip()


def campos(form_html):
    out = []
    for m in re.finditer(r'<input\b[^>]*>', form_html, re.I):
        tag = m.group(0)
        nm = re.search(r'\bname="([^"]*)"', tag)
        if not nm:
            continue
        tp = (re.search(r'\btype="([^"]*)"', tag) or [None, 'text'])[1].lower()
        val = html.unescape((re.search(r'\bvalue="([^"]*)"', tag) or [None, ''])[1])
        if tp in ('submit', 'button', 'image'):
            continue
        if tp in ('radio', 'checkbox') and 'checked' not in tag:
            continue
        out.append([nm.group(1), val])
    for m in re.finditer(r'<select\b[^>]*name="([^"]+)"[^>]*>(.*?)</select>', form_html, re.I | re.S):
        sel = re.search(r'<option[^>]*selected[^>]*value="([^"]*)"', m.group(2)) or re.search(r'<option[^>]*value="([^"]*)"', m.group(2))
        out.append([m.group(1), sel.group(1) if sel else ''])
    return out


def form(t, ident):
    m = re.search(r'<form\b[^>]*id="%s"[^>]*>(.*?)</form>' % re.escape(ident), t, re.S | re.I)
    if not m:
        return None, None
    act = re.search(r'action="([^"]+)"', m.group(0)).group(1)
    return html.unescape(act), m.group(1)


class Consulta:
    """Sessão JSF da consulta pública de processos."""

    def abrir(self):
        t = req('/public/jsp/portal.jsf')
        m = re.search(r"jsfcljs\(document\.getElementById\('([^']+)'\),\{'([^']+)':'([^']+)'\}[^>]*>\s*(?:<[^>]+>\s*)*Consultar Processos", t or '', re.S)
        if not m:
            raise SystemExit('SIPAC: link de consulta de processos não encontrado')
        act, fh = form(t, m.group(1))
        dados = campos(fh) + [[m.group(2), m.group(3)], [m.group(1), m.group(1)]]
        t = req(act, dict(dados))
        fm = re.search(r'<form\b[^>]*>(?:(?!</form>).)*RADICAL_PROTOCOLO.*?</form>', t or '', re.S)
        if not fm:
            raise SystemExit('SIPAC: formulário de consulta não abriu')
        self.act = html.unescape(re.search(r'action="([^"]+)"', fm.group(0)).group(1))
        self.campos = campos(fm.group(0))
        self.sub = re.search(r'<input[^>]*type="submit"[^>]*name="([^"]+)"[^>]*value="([^"]*)"', fm.group(0)) or \
            re.search(r'<input[^>]*name="([^"]+)"[^>]*type="submit"[^>]*value="([^"]*)"', fm.group(0))

    def buscar(self, **kw):
        self.abrir()  # o JSF guarda poucos estados por sessão: cada busca parte de um formulário novo
        d = dict(self.campos)
        d.update({'NUM_PROTOCOLO': '', 'ANO_PROTOCOLO': '', 'DV_PROTOCOLO': '', 'INTERESSADO': '', 'CPF_CNPJ': ''})
        d.update(kw)
        if self.sub:
            d[self.sub.group(1)] = self.sub.group(2)
        t = req(self.act, d)
        if t and 'RADICAL_PROTOCOLO' in t and 'Processos Encontrados' not in t and 'processo_detalhado' not in t:
            return t, []
        return t, linhas(t)

    def pagina(self, t, n):
        act, fh = form(t, 'documentoForm')
        if not fh:
            return None, []
        d = campos(fh)
        sel = re.search(r'<select\b[^>]*name="([^"]+)"', fh)
        if not sel:
            return None, []
        d = [x for x in d if x[0] != sel.group(1)] + [[sel.group(1), str(n)], ['documentoForm', 'documentoForm']]
        t2 = req(act, dict(d))
        return t2, linhas(t2)


def linhas(t):
    out = []
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', t or '', re.S):
        tds = re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
        if len(tds) < 4:
            continue
        num = txt(tds[0])
        if not re.match(r'^\d{5}\.\d{6}/\d{4}-\d{2}$', num):
            continue
        idm = re.search(r'processo_detalhado\.jsf\?id=(\d+)', tr)
        out.append({'num': num, 'assunto': txt(tds[1]), 'interessado': txt(tds[2]), 'origem': txt(tds[3]), 'id': idm.group(1) if idm else None})
    return out


def n_paginas(t):
    m = re.search(r'<select\b[^>]*name="documentoForm:[^"]+"[^>]*>(.*?)</select>', t or '', re.S)
    return len(re.findall(r'<option', m.group(1))) if m else 1


RE_NE = re.compile(r'(20\d{2})\s*NE\s*0*(\d{1,6})', re.I)
RE_DANFE = re.compile(r'(?:DANFE|NF-?E?|NOTA FISCAL)\s*(?:N[º°O.]*)?\s*:?\s*([\d][\d\s\-/.,EeYy]*)', re.I)


def nes_do_assunto(a):
    return ['15306515231%sNE%s' % (m.group(1), m.group(2).zfill(6)) for m in RE_NE.finditer(a or '')]


def nfs_do_assunto(a):
    m = RE_DANFE.search(RE_NE.sub(' ', a or ''))
    if not m:
        return []
    return [x.split('-')[0].lstrip('0') for x in re.findall(r'\d+(?:-\d+)?', m.group(1))][:6]


def detalhe(pid):
    t = req('/public/jsp/processos/processo_detalhado.jsf?id=%s' % pid)
    if not t:
        return None
    t = html.unescape(t)
    g = lambda rot: txt((re.search(r'%s\s*:?\s*(?:</b>)?\s*</t[hd]>\s*<td[^>]*>(.*?)</td>' % rot, t, re.S | re.I) or [None, ''])[1])
    o = {'id': pid, 'autuacao': g('Data de Autua[çc][ãa]o')[:16], 'assunto': g('Assunto Detalhado') or g('Assunto do Processo'),
         'classe': g('Assunto do Processo'), 'status': g('Status'), 'origem': g('Unidade de Origem'), 'docs': [], 'mov': []}
    sec = lambda cap: (re.search(r'<caption[^>]*>\s*%s.*?</caption>(.*?)(?=<caption|</form>|$)' % cap, t, re.S | re.I) or [None, ''])[1]
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', sec('Documentos do Processo'), re.S):
        tds = re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
        if len(tds) < 4 or not txt(tds[1]):
            continue
        lk = re.search(r'href="(/public/verArquivoDocumento\?[^"]+)"', tr)
        o['docs'].append([txt(tds[1]), txt(tds[2]), txt(tds[3]), BASE + lk.group(1) if lk else None])
    for tr in re.findall(r'<tr\b[^>]*>(.*?)</tr>', sec('Movimenta'), re.S):
        tds = re.findall(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
        if len(tds) >= 5 and re.match(r'\d{2}/\d{2}/\d{4}', txt(tds[0])):
            o['mov'].append([txt(tds[0])[:16], txt(tds[1]), txt(tds[2]), txt(tds[4])[:16]])  # sem nomes de usuários
    o['atestado'] = next((d[1] for d in o['docs'] if re.search(r'ATESTADO|TERMO DE RECEB', d[0], re.I)), None)
    return o


def contratos():
    t = req('/public/ContratosPublic.do?aba=p-contratos&acao=156')
    out = []
    if not t:
        return out
    t = html.unescape(t)
    rx = re.compile(r'<tr\b[^>]*>\s*<td[^>]*>\s*(\d+/\d{4})\s*</td>(.*?)</tr>', re.S)
    ms = list(rx.finditer(t))
    for k, m in enumerate(ms):
        tds = [txt(x) for x in re.findall(r'<td\b[^>]*>(.*?)</td>', m.group(2), re.S)]
        if len(tds) < 4:
            continue
        mm = re.match(r'([\d./-]{14,18})\s*-\s*(.*)', tds[0])
        fim = ms[k + 1].start() if k + 1 < len(ms) else len(t)
        seg = t[m.start():fim]
        ob = re.search(r'Objeto:\s*</b>(.*?)</td>', seg, re.S)
        lk = re.search(r'contrato_detalhamento\.jsf\?idContrato=(\d+)', seg)
        out.append({'num': m.group(1), 'cnpj': re.sub(r'\D', '', mm.group(1)) if mm else '', 'contratado': mm.group(2) if mm else tds[0],
                    'valor': tds[1], 'aditivo': tds[2], 'vencimento': tds[3], 'objeto': txt(ob.group(1))[:500] if ob else '',
                    'link': BASE + '/public/jsp/contratos/contrato_detalhamento.jsf?idContrato=' + lk.group(1) if lk else None})
    return out


def main():
    preg_p, saida, est_p = sys.argv[1:4]
    R = json.load(open(preg_p, encoding='utf-8'))
    try:
        EST = json.load(open(est_p, encoding='utf-8'))
    except FileNotFoundError:
        EST = {}
    EST.setdefault('proc', {})     # num -> linha da lista + detalhe
    EST.setdefault('forn', {})     # cnpj -> processos já vistos

    eq = [e for r in R for e in r.get('empenhos', []) if e.get('nd') == '449052']
    meus_ne = {e['ne'] for e in eq}
    nomes = {}
    for e in eq:
        if e.get('cnpj') and len(e['cnpj']) == 14 and e.get('fav'):
            nomes[e['cnpj']] = re.sub(r'^[\d.\s]+', '', e['fav']).strip()[:40].rstrip('. ')
    cnpjs = sorted(nomes)
    c = Consulta()

    # 1. processos por fornecedor (incremental)
    for i, cnpj in enumerate(cnpjs, 1):
        vistos = set(EST['forn'].get(cnpj, []))
        t, ls = c.buscar(tipo_consulta='200', INTERESSADO=nomes[cnpj])
        if t is None:
            continue
        todas = list(ls)
        npag = n_paginas(t)
        p = 1
        while p < npag and ls and not all(x['num'] in vistos for x in ls):
            t, ls = c.pagina(t, p)
            todas += ls
            p += 1
        if p > 1:
            c.pagina(t, 0)  # volta à página 1: senão a próxima busca por nome responde "nenhum processo"
        for x in todas:
            vistos.add(x['num'])
            nes = nes_do_assunto(x['assunto'])
            if nes:
                y = EST['proc'].setdefault(x['num'], {})
                y.update({'id': x['id'] or y.get('id'), 'assunto': x['assunto'], 'cnpj': cnpj, 'ne': nes, 'nf': nfs_do_assunto(x['assunto']), 'tipo': 'receb'})
        EST['forn'][cnpj] = sorted(vistos)
        if i % 25 == 0:
            print(f'fornecedores {i}/{len(cnpjs)} · processos ligados a empenhos: {len(EST["proc"])}', flush=True)

    # 2. processos de compra dos pregões
    for r in R:
        nums = set()
        for v in [r.get('processo')] + [p.get('processo') for p in r.get('pra', [])]:
            for m in re.finditer(r'(\d{5})\.?(\d{6})/(\d{4})-(\d{2})', v or ''):
                nums.add(m.groups())
        for rad, num, ano, dv in nums:
            k = f'{rad}.{num}/{ano}-{dv}'
            if k in EST['proc'] and EST['proc'][k].get('id'):
                EST['proc'][k]['preg'] = r['id']
                continue
            t, ls = c.buscar(tipo_consulta='100', RADICAL_PROTOCOLO=rad, NUM_PROTOCOLO=num, ANO_PROTOCOLO=ano, DV_PROTOCOLO=dv)
            for x in ls:
                if x['num'] == k:
                    EST['proc'][k] = {**EST['proc'].get(k, {}), 'id': x['id'], 'assunto': x['assunto'], 'tipo': 'compra', 'preg': r['id']}

    # 3. detalhes: novos, ou ainda ativos e não consultados há 7 dias
    agora = time.time()
    fila = [k for k, v in EST['proc'].items() if v.get('id') and (v.get('tipo') == 'compra' or set(v.get('ne', [])) & meus_ne)
            and (not v.get('det') or (v['det'].get('status') != 'ARQUIVADO' and agora - v.get('quando', 0) > 6.5 * 86400))]
    fila.sort(key=lambda k: (bool(EST['proc'][k].get('det')), k))
    feitos = 0
    for k in fila[:MAX_DETALHES]:
        d = detalhe(EST['proc'][k]['id'])
        if d:
            EST['proc'][k]['det'] = d
            EST['proc'][k]['quando'] = agora
            feitos += 1

    ct = contratos()
    if ct:
        EST['contratos'] = ct
    out = {'proc': {k: v for k, v in EST['proc'].items() if v.get('det')}, 'contratos': EST.get('contratos', []), 'coletado': time.strftime('%d/%m/%Y %H:%M')}
    json.dump(out, open(saida, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    json.dump(EST, open(est_p, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print(json.dumps({'fornecedores': len(cnpjs), 'processos': len(EST['proc']), 'detalhesNovos': feitos,
                      'detalhesPendentes': max(0, len(fila) - feitos), 'contratos': len(out['contratos']), **stats}, ensure_ascii=False))


if __name__ == '__main__':
    main()
