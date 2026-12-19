"""Gera data/catalogo.json: classificação de materiais em consumo (3.3.90.30) ou permanente (4.4.90.52).

Uso: python3 -I catalogo.py <pasta data/bi> <catalogo_base.txt> <saida data/catalogo.json>

Junta duas fontes:
  - a base curada (catalogo_base.txt), com o critério da Portaria STN 448/2002 e as regras dos casos
    que dependem do tipo ou do uso do item;
  - o histórico da UFPB: cada item das notas de empenho do Tesouro Gerencial (itens_AAAA.json), ligado à
    natureza e ao subelemento da sua nota (AAAA.json), agrupado pelo nome do item no catálogo de materiais
    (o trecho antes da primeira vírgula), com contagens, subelemento mais usado e preço unitário mediano.
"""
import json, os, re, sys, statistics, time, unicodedata
from collections import Counter, defaultdict

NATS = {'MATERIAL DE CONSUMO': 'C', 'EQUIPAMENTOS E MATERIAL PERMANENTE': 'P'}


def norm(s):
    s = unicodedata.normalize('NFD', str(s).lower())
    return re.sub(r'\s+', ' ', ''.join(c for c in s if unicodedata.category(c) != 'Mn')).strip()


ACENTO = {w.split('>')[0]: w.split('>')[1] for w in """tripe>tripé camera>câmera eletrico>elétrico eletrica>elétrica eletricos>elétricos eletronico>eletrônico eletronica>eletrônica
oficio>ofício lapis>lápis lapiseira>lapiseira regua>régua compasso>compasso agenda>agenda caderno>caderno ata>ata catalogo>catálogo elastico>elástico
calculadora>calculadora bolso>bolso cientifica>científica estacao>estação ultrabook>ultrabook armazenamento>armazenamento impressao>impressão termica>térmica
etiquetas>etiquetas tensao>tensão digitalizador>digitalizador codigo>código cartao>cartão biometrico>biométrico licenca>licença antivirus>antivírus
telefonico>telefônico video>vídeo projecao>projeção telao>telão televisao>televisão acustica>acústica audio>áudio lapela>lapela tecnico>técnico
fotografica>fotográfica fotografico>fotográfico maquina>máquina maquinas>máquinas giratoria>giratória escritorio>escritório reuniao>reunião aco>aço
universitaria>universitária divisoria>divisória cortica>cortiça claviculario>claviculário domestico>doméstico micro-ondas>micro-ondas agua>água
espremedor>espremedor processador>processador sanduicheira>sanduicheira chaleira>chaleira po>pó xicara>xícara caldeirao>caldeirão descartavel>descartável
acucar>açúcar adocante>adoçante cha>chá galao>galão sanitaria>sanitária alcool>álcool sabao>sabão liquido>líquido esfregao>esfregão chao>chão
higienico>higiênico interfolha>interfolha dispensador>dispensador fenda>fenda formao>formão nivel>nível ferramentas>ferramentas parafusadeira>parafusadeira
tico-tico>tico-tico termico>térmico mecanico>mecânico aluminio>alumínio mao>mão multimetro>multímetro amperimetro>amperímetro arruela>arruela acrilica>acrílica
conexao>conexão hidraulico>hidráulico valvula>válvula boia>boia reservatorio>reservatório fechadura>fechadura macaneta>maçaneta dobradica>dobradiça
ceramico>cerâmico sanitario>sanitário lavatorio>lavatório lampada>lâmpada tubular>tubular luminaria>luminária disjuntor>disjuntor eletroduto>eletroduto
fusivel>fusível extensao>extensão regua>régua alcalina>alcalina energia>energia painel>painel fotovoltaico>fotovoltaico transformador>transformador bancada>bancada
laboratorio>laboratório osciloscopio>osciloscópio funcoes>funções espectro>espectro microscopio>microscópio estereomicroscopio>estereomicroscópio
centrifuga>centrífuga microcentrifuga>microcentrífuga exaustao>exaustão cabine>cabine seguranca>segurança biologica>biológica balanca>balança analitica>analítica
precisao>precisão semi-analitica>semianalítica phmetro>pHmetro condutivimetro>condutivímetro espectrofotometro>espectrofotômetro colorimetro>colorímetro
turbidimetro>turbidímetro refratometro>refratômetro magnetico>magnético banho-maria>banho-maria automatico>automático becker>béquer bequer>béquer
balao>balão volumetrico>volumétrico petri>Petri dessecador>dessecador termometro>termômetro cronometro>cronômetro acido>ácido indicador>indicador quimico>químico
mascara>máscara anatomico>anatômico didatico>didático destilador>destilador deionizador>deionizador ultrafreezer>ultrafreezer botijao>botijão nitrogenio>nitrogênio
laminula>lamínula lamina>lâmina estetoscopio>estetoscópio esfigmomanometro>esfigmomanômetro pressao>pressão odontologica>odontológica odontologico>odontológico
fotopolimerizador>fotopolimerizador raio>raio endodontica>endodôntica anestesico>anestésico cateter>cateter maca>maca andador>andador desfibrilador>desfibrilador
oximetro>oxímetro multiparametrico>multiparamétrico eletrocardiografo>eletrocardiógrafo clinico>clínico glicosimetro>glicosímetro fisiologico>fisiológico
volei>vôlei ergometrica>ergométrica musculacao>musculação tenis>tênis colchonete>colchonete bambole>bambolê domino>dominó balanco>balanço violao>violão
saxofone>saxofone transversal>transversal pandeiro>pandeiro triangulo>triângulo partitura>partitura obra>obra literaria>literária periodico>periódico
automovel>automóvel veiculo>veículo onibus>ônibus micro-onibus>micro-ônibus caminhao>caminhão camara>câmara automotiva>automotiva oleo>óleo
sinalizacao>sinalização hidraulico>hidráulico incendio>incêndio protecao>proteção oculos>óculos auricular>auricular cftv>CFTV presenca>presença fumaca>fumaça
metais>metais primeiros>primeiros rocadeira>roçadeira motosserra>motosserra calcario>calcário racao>ração radio>rádio comunicador>comunicador
identificacao>identificação flamula>flâmula lencol>lençol guilhotina>guilhotina encadernadora>encadernadora encadernacao>encadernação plastificacao>plastificação
couche>couchê topografico>topográfico distancia>distância anemometro>anemômetro luximetro>luxímetro decibelimetro>decibelímetro higrometro>higrômetro
meteorologica>meteorológica relogio>relógio eletronico>eletrônico fragmentadora>fragmentadora costura>costura cracha>crachá cordao>cordão trofeu>troféu
robotica>robótica plastica>plástica plastico>plástico empilhavel>empilhável residuos>resíduos conteiner>contêiner cofre>cofre lixeira>lixeira tapete>tapete
patch>patch rack>rack polegadas>polegadas telefone>telefone ip>IP celular>celular smartphone>smartphone pelicula>película selfie>selfie led>LED
ring>ring softbox>softbox objetiva>objetiva alca>alça bolsa>bolsa profissional>profissional filmadora>filmadora mesa>mesa som>som mixer>mixer""".split()}


def acentua(t):
    return ' '.join(ACENTO.get(w, w) for w in t.split(' '))


def base(path):
    out = []
    grupo = ''
    for ln in open(path, encoding='utf-8'):
        ln = ln.rstrip('\n')
        if ln.startswith('## '):
            grupo = ln[3:].strip()
            continue
        if not ln.strip() or ln.startswith('#'):
            continue
        p = ln.split('|', 4)
        if len(p) != 5:
            raise SystemExit('linha inválida na base: ' + ln)
        termos, c, sub, k, nota = p
        e = {'t': [acentua(t.strip()) for t in termos.split(';') if t.strip()], 'c': c, 'k': k, 'g': grupo}
        if c == 'D':
            sc, sp = sub.split('>')
            e['sc'], e['sp'] = sc, sp
            a, b = (nota.split('||') + [''])[:2]
            e['rc'] = re.sub(r'^\s*consumo:\s*', '', a).strip()
            e['rp'] = re.sub(r'^\s*permanente:\s*', '', b).strip()
        else:
            e['s'] = sub
            e['n'] = nota.strip()
        out.append(e)
    return out


def historico(bi):
    meta = json.load(open(os.path.join(bi, 'meta.json'), encoding='utf-8'))
    cols, dic = meta['cols'], meta['dict']
    i_nat = cols.index('Natureza Despesa')
    ne = {}
    for a in meta['anos']:
        p = os.path.join(bi, f'{a}.json')
        if not os.path.exists(p):
            continue
        R = json.load(open(p, encoding='utf-8'))
        for r in (R['rows'] if isinstance(R, dict) else R):
            nat = r[i_nat]
            nat = dic['Natureza Despesa'][nat] if isinstance(nat, int) else nat
            if nat not in NATS:
                continue
            subs = [s for s in (r[-1] or []) if str(s[0])[:6] in ('339030', '449052')]
            sub = max(subs, key=lambda s: s[1] or 0)[0] if subs else None
            ne[r[1]] = (NATS[nat], sub)
    G = defaultdict(lambda: {'C': [], 'P': [], 'sC': Counter(), 'sP': Counter(), 'ex': [], 'anos': set()})
    for a in meta.get('anosItens', []):
        p = os.path.join(bi, f'itens_{a}.json')
        if not os.path.exists(p):
            continue
        for n, its in json.load(open(p, encoding='utf-8')).items():
            if n not in ne:
                continue
            c, sub = ne[n]
            for it in its:
                d = re.sub(r'^Item compra:\s*\d+\s*-\s*', '', str(it[0])).strip()
                nome = re.split(r'[,;(]', d)[0].strip(' .-')
                if len(nome) < 3 or len(nome) > 70 or re.search(r'empenho|restos a pagar|registro de|processo autom', nome, re.I):
                    continue
                g = G[nome.upper()]
                try:
                    pu = float(it[3])
                except (TypeError, ValueError):
                    pu = None
                if pu is not None and pu > 0:
                    g[c].append(pu)
                else:
                    g[c].append(None)
                if sub:
                    g['s' + c][sub] += 1
                g['anos'].add(a)
                if len(g['ex']) < 3 and len(d) > len(nome) + 8 and not any(d[:60] == x[0][:60] for x in g['ex']):
                    g['ex'].append([d[:170], c])
    H = []
    for nome, g in G.items():
        nc, np_ = len(g['C']), len(g['P'])
        if nc + np_ == 0:
            continue
        pc = [x for x in g['C'] if x]
        pp = [x for x in g['P'] if x]
        h = {'p': nome, 'nc': nc, 'np': np_, 'a': sorted(g['anos'])}
        if g['sC']:
            h['sc'] = g['sC'].most_common(1)[0][0]
        if g['sP']:
            h['sp'] = g['sP'].most_common(1)[0][0]
        if pc:
            h['mc'] = round(statistics.median(pc), 2)
            h['xc'] = round(max(pc), 2)
        if pp:
            h['mp'] = round(statistics.median(pp), 2)
            h['ip'] = round(min(pp), 2)
        h['ex'] = g['ex']
        H.append(h)
    H.sort(key=lambda h: -(h['nc'] + h['np']))
    subs = {k: v for k, v in meta.get('sub', {}).items() if k[:6] in ('339030', '449052')}
    return H, subs


def main():
    bi, basep, saida = sys.argv[1:4]
    B = base(basep)
    H, subs = historico(bi)
    out = {'gerado': time.strftime('%Y-%m-%d'), 'subs': subs, 'base': B, 'hist': H}
    os.makedirs(os.path.dirname(os.path.abspath(saida)), exist_ok=True)
    json.dump(out, open(saida, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    amb = sum(1 for h in H if h['nc'] and h['np'])
    termos = sum(len(b['t']) for b in B)
    print(json.dumps({'base': len(B), 'termosBase': termos, 'historico': len(H), 'ambiguosNoHistorico': amb,
                      'linhasDeItens': sum(h['nc'] + h['np'] for h in H), 'kb': round(os.path.getsize(saida) / 1024)}, ensure_ascii=False))


if __name__ == '__main__':
    main()
