# Portal de dados da PRA – UFPB

Portal da Pró-Reitoria de Administração (PRA) da UFPB, mantido pela Divisão de Patrimônio (DIPA). Reúne:

- pregões, itens e garantias;
- execução orçamentária do Tesouro Gerencial;
- recebimentos do SIPAC, pagamentos do SIGov e do Portal da Transparência;
- atas, IRPs e contratos;
- o classificador de materiais (consumo ou permanente);
- o assistente de dados.

Funciona em **GitHub Pages** (site), **Supabase** (registro das perguntas e controle da IA) e **GitHub Actions** (atualização semanal dos dados).

Para colocar no ar, siga as seções abaixo uma vez, na ordem.

---

## 1. Site no GitHub Pages

1. Envie todo o conteúdo desta pasta para o repositório (por exemplo, `mapeamentodeprocessos/portal-pra`), na raiz da branch `main`.
2. No repositório, abra **Settings → Pages**. Em *Build and deployment*, escolha *Deploy from a branch*, depois `main` e `/ (root)`, e salve.
3. Em 1 ou 2 minutos o portal abre em `https://mapeamentodeprocessos.github.io/portal-pra/`.

Nesse ponto o portal já funciona sem o Supabase. A única exceção é o assistente: ele ainda não registra as perguntas que não resolveu e responde sem IA.

> O GitHub Pages gratuito exige repositório **público**. Todos os dados do portal vêm de fontes públicas (PNCP, PRA, SIGov, SIPAC público, Portal da Transparência e Tesouro Gerencial público). Nenhuma chave fica no repositório.

## 2. Banco no Supabase

1. Crie um projeto em [supabase.com](https://supabase.com) (pode ser no plano gratuito), por exemplo `portal-pra`.
2. Abra **SQL Editor → New query**, cole o conteúdo de `supabase/schema.sql` e clique em **Run**.
3. Abra **Project Settings → API** e copie o *Project URL* e a chave **anon public** (ou *publishable*).
4. Edite `config.js` no repositório e preencha `supabaseUrl` e `supabaseAnonKey`.

   A chave *anon* é pública por natureza: as regras do `schema.sql` só deixam o site **inserir** perguntas, e ninguém consegue lê-las pelo site. **Nunca** coloque no `config.js` a chave *service_role* (ou *secret*).

Para ver as perguntas que o assistente não resolveu, abra no Supabase **Table Editor → perguntas_assistente**. CPF, e-mail, telefone e SIAPE são mascarados antes do envio.

## 3. IA do assistente (Gemini gratuita)

1. Crie a chave gratuita no [Google AI Studio](https://aistudio.google.com/apikey).
2. No Supabase, abra **Edge Functions → Secrets** e crie os segredos:
   - `GEMINI_API_KEY`: a chave do Gemini (só aqui, nunca no site);
   - `ORIGENS_PERMITIDAS`: `https://mapeamentodeprocessos.github.io`;
   - opcionais: `GEMINI_MODELO` (padrão `gemini-3.1-flash-lite`), `IA_LIMITE_DIA` (padrão 400 consultas por dia, somando todos os visitantes) e `IA_LIMITE_VISITANTE` (padrão 60 por dia para um mesmo visitante).
3. Ainda em **Edge Functions**, crie a função **Deploy a new function → Via Editor** com o nome `assistente-ia`. Cole o conteúdo de `supabase/functions/assistente-ia/index.ts` e publique.
4. Nos detalhes da função, **desligue** *Enforce JWT verification* (Verify JWT). O portal não tem login: a proteção vem da origem permitida e dos limites de uso.
5. Copie o endereço da função (`https://xxxx.supabase.co/functions/v1/assistente-ia`) para `iaUrl` no `config.js`.

O botão **IA** aparece no assistente quando `iaUrl` está preenchido. Se a IA sair do ar ou atingir o limite, o assistente continua respondendo pelo motor próprio.

> No plano gratuito do Gemini, o Google pode usar o conteúdo enviado para melhorar os produtos dele. Por isso o portal envia à IA só perguntas e dados públicos, com CPF, e-mail e telefone mascarados.

## 4. Atualização semanal (GitHub Actions)

A rotina `.github/workflows/atualizar.yml` roda toda segunda às 07h37 (Brasília), e também a qualquer momento em **Actions → Atualizar dados do portal → Run workflow**. Ela:

- baixa a planilha e coleta os dados das fontes;
- confere todas as páginas do portal;
- só grava os dados novos se a autoconferência aprovar;
- abre um aviso (*issue*) com o resumo da semana: atas e contratos que vencem, IRPs abertas e o resultado da coleta. O GitHub manda esse aviso por e-mail a quem acompanha o repositório (*Watch*).

Para ela ler a planilha de pregões, configure **um** dos dois segredos em **Settings → Secrets and variables → Actions → New repository secret**:

- **`GOOGLE_API_KEY`** (mais simples): no [Google Cloud Console](https://console.cloud.google.com), crie um projeto, ative a *Google Sheets API* e crie uma *chave de API* restrita a essa API. A planilha precisa estar compartilhada como *Qualquer pessoa com o link: leitor*.
- **`GOOGLE_SERVICE_ACCOUNT_JSON`** (planilha privada): crie uma *conta de serviço* no mesmo projeto, gere a chave JSON e cole o conteúdo inteiro no segredo. Depois compartilhe a planilha com o e-mail da conta de serviço, como leitor.

A planilha padrão já vem configurada. Para trocar, crie a variável `PLANILHA_ID` em **Settings → Secrets and variables → Actions → Variables**.

Se uma fonte do governo recusar os servidores do GitHub, que ficam fora do Brasil, o resumo mostra qual foi. Nesse caso, dá para rodar a mesma rotina num computador da DIPA: instale um *self-hosted runner* em **Settings → Actions → Runners** e troque `runs-on: ubuntu-latest` por `runs-on: self-hosted`.

O passo a passo técnico da coleta está em `tools/ATUALIZAR.md`.

## Como o código se organiza

| Arquivo | O que é |
|---|---|
| `index.html` | O portal inteiro (página única) |
| `config.js` | Endereços do Supabase e da IA (só dados públicos) |
| `prod.js` | Troca os recursos da plataforma Claude por equivalentes próprios. No Claude, não faz nada |
| `sw.js`, `manifest.webmanifest`, `icones/` | App instalável no celular e no computador, que abre mesmo sem internet com a última cópia |
| `lib/` | Bibliotecas usadas pelo portal: busca, Excel, PDF e gráficos |
| `data/` | Dados gerados pela rotina semanal. Não edite à mão |
| `data/analises.json` | Análises de garantia feitas com IA, trazidas da versão anterior |
| `tools/` | Coleta, processamento, autoconferência e classificador. A base do classificador fica em `tools/catalogo_base.txt` |
| `supabase/` | Banco (`schema.sql`) e função da IA (`functions/assistente-ia`) |

## Segurança

- Nenhuma chave secreta fica no site ou no repositório: a do Gemini fica no Supabase, a do Google Sheets nos segredos do GitHub.
- O público só **insere** perguntas no banco, sem ler nada. O uso da IA tem limite por dia e por visitante.
- As consultas às fontes respeitam pausas entre pedidos, já embutidas nos scripts. Não diminua essas pausas.
- Dos processos do SIPAC, o portal guarda só datas e unidades, nunca nomes de usuários.
