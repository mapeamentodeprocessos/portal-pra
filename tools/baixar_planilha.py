"""Baixa a planilha de pregões, IRPs e contratos pela API do Google Sheets, no mesmo formato
que o atualizar.py espera (spreadsheets.get com includeGridData, campos formattedValue e hyperlink).

Uso: python3 -I baixar_planilha.py <saida.json>

Acesso (um dos dois, como segredo do GitHub):
  GOOGLE_API_KEY               chave de API do Google Cloud com a Google Sheets API ativada;
                               a planilha precisa estar como "Qualquer pessoa com o link: leitor".
  GOOGLE_SERVICE_ACCOUNT_JSON  conteúdo do JSON de uma conta de serviço; a planilha pode continuar
                               privada, compartilhada só com o e-mail da conta de serviço (leitor).
PLANILHA_ID (opcional) troca a planilha de origem.
"""
import json
import os
import sys
import urllib.parse
import urllib.request

PLANILHA = os.environ.get('PLANILHA_ID') or '1jGLa06mQH72GxSqIlkwxTO5CDAF3Pw3YwF_duSc5cCM'
ABAS = ['Pregões 2026', 'IRPs 2026', 'Contratos']
CAMPOS = 'sheets.properties.title,sheets.data.rowData.values.formattedValue,sheets.data.rowData.values.hyperlink'


def token_conta_servico(info):
    from google.oauth2 import service_account
    from google.auth.transport.requests import Request
    cred = service_account.Credentials.from_service_account_info(
        info, scopes=['https://www.googleapis.com/auth/spreadsheets.readonly'])
    cred.refresh(Request())
    return cred.token


def main():
    saida = sys.argv[1]
    q = [('includeGridData', 'true'), ('fields', CAMPOS)] + [('ranges', f"'{a}'") for a in ABAS]
    cab = {}
    sa = os.environ.get('GOOGLE_SERVICE_ACCOUNT_JSON', '').strip()
    chave = os.environ.get('GOOGLE_API_KEY', '').strip()
    if sa:
        cab['Authorization'] = 'Bearer ' + token_conta_servico(json.loads(sa))
    elif chave:
        q.append(('key', chave))
    else:
        sys.exit('Configure o segredo GOOGLE_API_KEY ou GOOGLE_SERVICE_ACCOUNT_JSON no repositório.')
    url = f'https://sheets.googleapis.com/v4/spreadsheets/{PLANILHA}?' + urllib.parse.urlencode(q)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=cab), timeout=120) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        corpo = e.read().decode('utf-8', 'replace')[:300]
        sys.exit(f'Google Sheets respondeu {e.code}: {corpo}')
    nomes = [s['properties']['title'] for s in d.get('sheets', [])]
    falta = [a for a in ABAS if a not in nomes]
    if falta:
        sys.exit('Abas não encontradas na planilha: ' + ', '.join(falta))
    with open(saida, 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
    print(json.dumps({'abas': nomes, 'linhas': {s['properties']['title']: len(s['data'][0].get('rowData', [])) for s in d['sheets']}}, ensure_ascii=False))


if __name__ == '__main__':
    main()
