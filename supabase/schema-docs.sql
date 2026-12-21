-- Base de aprendizado do gerador de documentos (Portal de dados da PRA)
-- Quem gera uma minuta pode, com consentimento, enviá-la como exemplo. Ela entra como "pendente"
-- e só passa a orientar novas gerações depois que a DIPA marcar "aprovado" no painel do Supabase.
create table if not exists public.docs_exemplos (
  id          bigserial primary key,
  criado_em   timestamptz not null default now(),
  tipo        text not null check (tipo in ('DFD','ETP','TR','EDITAL','ARP','MANUAL','ATA','OFICIO','DESPACHO','PARECER')),
  assunto     text not null check (char_length(assunto) between 3 and 300),
  unidade     text check (char_length(unidade) <= 200),
  texto       text not null check (char_length(texto) between 200 and 60000),
  nota        smallint check (nota between 1 and 5),
  status      text not null default 'pendente' check (status in ('pendente','aprovado','recusado')),
  revisado_em timestamptz,
  observacao  text
);
alter table public.docs_exemplos enable row level security;
drop policy if exists "docs: envio público" on public.docs_exemplos;
create policy "docs: envio público" on public.docs_exemplos for insert to anon, authenticated
  with check (status = 'pendente' and revisado_em is null and observacao is null);
drop policy if exists "docs: leitura dos aprovados" on public.docs_exemplos;
create policy "docs: leitura dos aprovados" on public.docs_exemplos for select to anon, authenticated
  using (status = 'aprovado');
revoke all on public.docs_exemplos from anon, authenticated;
grant insert (tipo, assunto, unidade, texto, nota) on public.docs_exemplos to anon, authenticated;
grant select (id, tipo, assunto, unidade, texto, criado_em) on public.docs_exemplos to anon, authenticated;
grant usage, select on sequence public.docs_exemplos_id_seq to anon, authenticated;
create index if not exists docs_exemplos_tipo on public.docs_exemplos (tipo, status);
