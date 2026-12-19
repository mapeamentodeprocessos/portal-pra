# Atualização da ferramenta de pregões (DIPA/UFPB)

## Automática (toda segunda-feira, tarefa agendada)
`atualizar.py` faz tudo de ponta a ponta e só gera arquivos para publicar se cada fonte responder bem:

    pip install pypdf --break-system-packages
    # o Playwright com Chromium e o Tesseract (por) já vêm no ambiente; se faltarem, a autoconferência
    # vira aviso e o OCR é pulado
    python3 -I tools/atualizar.py --sheets sheets.json --estado tools/estado \
        --anterior data/pregoes.json --saida saida --site .

1. Planilha (Google Sheets, lida antes pelo conector) → `planilha.py`.
2. Em paralelo: PNCP (`coletor.py`: documentos, itens, vencedores, atas e contatos; páginas de PDF
   sem texto, como anexos escaneados, são lidas por OCR com o Tesseract em português, até 60 por
   documento, e o total sai no campo `ocr` do resultado), SIGov
   (`sigov_coletor.py`: empenhos, itens empenhados e, só para material permanente com pagamento
   novo, a ordem bancária com número e data da nota fiscal) e site da PRA (`pra_coletor.py`,
   API pública do WordPress: posts de pregões e contatos das atas consolidadas) e Portal da Transparência
   (`portal_coletor.py`: arquivos diários de dados abertos de liquidação e pagamento, sem chave).
   Depois do SIGov, `sipac_coletor.py` consulta o portal público do SIPAC (sem login): processos de
   recebimento de cada fornecedor (assunto com DANFE e empenho), processo de compra de cada pregão e
   contratos publicados. SIPAC e Portal são complementares: se falharem, o restante é publicado.
   Também em cada execução, `bi_coletor.py` lê o painel Power BI público da PRA (Relatório da
   Execução Orçamentária, fonte Tesouro Gerencial) pela mesma API pública que o painel usa, e
   `bi.py` gera `data/bi/` (um arquivo por exercício, os itens empenhados e o crédito disponível).
   Em seguida, `catalogo.py` gera `data/catalogo.json` (classificador consumo × permanente): junta a
   base curada `tools/catalogo_base.txt` (critérios da Portaria STN 448/2002 e casos que dependem do
   tipo ou do uso) com o histórico de itens empenhados pela UFPB em material de consumo e permanente.
3. `processar.py` → `sigov.py` → `pra.py` → `sipac.py` → `portal.py` (liquidações, pagamentos e NF).
4. Conferências: planilha com pelo menos 80% dos pregões da base, PNCP com dados de pelo menos 90%
   dos pregões, empenhos sem queda acima de 10%. Se alguma falhar, nada é publicado.
5. Autoconferência (`conferir.py`, com `--site` apontando para uma cópia do painel publicado):
   monta o painel como ficará, abre cada página num navegador sem janela (tela e celular) e confere
   se carregam sem erro, mostram indicadores e tabelas e não exibem NaN/undefined; também barra queda
   de empenhos em exercícios encerrados (2%), no exercício atual (5%) e de linhas (10%). Se reprovar,
   a pasta vira `saida/publicar_bloqueado/`, nada é publicado e o motivo fica em
   `saida/conferencia/conferencia.json`, com fotos de cada página em `saida/conferencia/fotos/`.
6. Resultado em `saida/publicar/` com os caminhos do artifact (data/…, tools/estado/…) e resumo em
   `saida/relatorio.json`. Publicar tudo de `saida/publicar/` em modo patch.

Estado guardado no artifact (`tools/estado/`): `sigov_pag.json` (pagamentos já lidos por empenho),
`pra_atas.json` (contatos já extraídos de cada ata da PRA), `portal.json` (liquidações e pagamentos:
consulta à API feita uma vez com chave pessoal + dias de dados abertos já lidos, em `_dias`) e
`sipac.json` (processos do SIPAC já vistos por fornecedor e seus detalhes; reconsulta só os ativos,
uma vez por semana).
Redes necessárias: pncp.gov.br, sigov.ufpb.br, www.pra.ufpb.br, sipac.ufpb.br,
portaldatransparencia.gov.br e wabi-brazil-south-b-primary-api.analysis.windows.net (Power BI) (o download diário pode passar por outro endereço do governo; o
relatório da execução mostra qual).
Ritmo: SIGov no máximo 30 requisições por minuto (2,1 s entre chamadas); SIPAC 1,2 s entre chamadas.
Movimentações do SIPAC: guardamos datas e unidades, nunca os nomes de usuários.

## Manual (referência)

Planilha de origem: Google Sheets `1jGLa06mQH72GxSqIlkwxTO5CDAF3Pw3YwF_duSc5cCM`
(abas "Pregões 2026", "IRPs 2026" e "Contratos").

1. Ler a planilha com `spreadsheets.get` (includeGridData, ranges das três abas inteiras,
   campos `sheets.properties.title`, `sheets.data.rowData.values.formattedValue` e
   `sheets.data.rowData.values.hyperlink`) e salvar o JSON em `sheets.json`.
2. `python3 planilha.py sheets.json pregoes_planilha.json planilha_extra.json`
3. `pip install pypdf` e `python3 coletor.py pregoes_planilha.json pncp.json`
   (precisa de acesso de rede a pncp.gov.br).
4. `python3 processar.py pncp.json pregoes_planilha.json saida planilha_extra.json`
5. Publicar em modo patch: `saida/pregoes.json` → `data/pregoes.json`,
   `saida/meta.json` → `data/meta.json` e cada `saida/textos/*.json` → `data/textos/`.
   As análises feitas com IA ficam no banco da página e não são apagadas.

## Empenhos (SIGov/UFPB, dados SIAFI)
Fonte: painel público https://sigov.ufpb.br/sistemacodeor/painel-execucao/publico/ (limite do servidor:
30 requisições por minuto nos pagamentos; respeitar). A coleta foi feita pelo navegador:
lista de empenhos por natureza (material permanente e de consumo, 2024–2026), detalhe de cada
célula de crédito (`/publico/dados-execucao/{ano}/credito/{id}/empenhos`, que traz os itens do
empenho e o código da compra em `ne_info_complementar`) e, quando possível, os pagamentos
(`/publico/dados-execucao/empenho/{NE}/pagamentos?tipo=pago|rp`, com o número e a data da NF).
Integração: `python3 sigov.py sigov.json pncp.json data/pregoes.json`.

## Datas de liquidação (Portal da Transparência)
`/despesas/documento/documentos-relacionados/resultado?...&fase=Empenho&codigo={NE}` (chamada XHR da página
de detalhe do empenho) devolve liquidação (NS) e pagamentos (OB/DF) com datas. O portal bloqueia acessos
automatizados após ~30 consultas seguidas (HTTP 405); não contornar. Para volume, usar a API oficial
(https://api.portaldatransparencia.gov.br, com chave gratuita cadastrada pelo próprio usuário) ou o
download de dados abertos de despesas. Integração: `python3 portal.py portal.json data/pregoes.json`.
