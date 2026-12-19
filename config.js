/* Configuração do Portal de dados da PRA em produção (GitHub Pages + Supabase).
   Preencha com os dados do projeto no Supabase: Project Settings → API.
   - supabaseUrl:     o "Project URL" (https://xxxx.supabase.co)
   - supabaseAnonKey: a chave "anon public" (ou "publishable"). Ela é pública por natureza:
                      o que ela pode fazer é limitado pelas regras (RLS) do arquivo supabase/schema.sql.
   NUNCA coloque aqui a chave "service_role" (ou "secret") nem a chave do Gemini.
   - iaUrl:           o endereço da função "assistente-ia" (https://xxxx.supabase.co/functions/v1/assistente-ia).
                      Deixe vazio para o assistente funcionar só com o motor próprio, sem IA. */
window.PORTAL_CONFIG = {
  supabaseUrl: 'https://vuxfcgjqvjncbcnvppux.supabase.co',
  supabaseAnonKey: 'sb_publishable_7RAgoyOO4uwPxbkFHpCJhg_pw-JwbA5',
  iaUrl: 'https://vuxfcgjqvjncbcnvppux.supabase.co/functions/v1/assistente-ia'
};
