-- Portal de dados da PRA – banco no Supabase
-- Rode uma vez no SQL Editor do projeto (Supabase → SQL Editor → New query → colar → Run).
-- O portal é aberto, sem login. Por isso o público só pode INSERIR perguntas; ninguém lê pelo site.
-- A DIPA consulta as perguntas no próprio Supabase (Table Editor → perguntas_assistente).

-- 1) Perguntas que o assistente não resolveu (sem identificar quem perguntou)
create table if not exists public.perguntas_assistente (
  id         bigint generated always as identity primary key,
  pergunta   text not null check (char_length(pergunta) between 1 and 300),
  motivo     text check (motivo is null or char_length(motivo) <= 40),
  criado_em  timestamptz not null default now()
);
alter table public.perguntas_assistente enable row level security;
drop policy if exists "publico registra pergunta" on public.perguntas_assistente;
create policy "publico registra pergunta" on public.perguntas_assistente
  for insert to anon, authenticated
  with check (char_length(pergunta) between 1 and 300 and (motivo is null or char_length(motivo) <= 40));
-- sem política de leitura: o site não consegue listar as perguntas

-- Resumo para a DIPA: quantas perguntas ficaram sem resposta por semana
create or replace view public.perguntas_assistente_resumo as
  select date_trunc('week', criado_em)::date as semana, motivo, count(*) as quantidade
  from public.perguntas_assistente group by 1, 2 order by 1 desc, 3 desc;
revoke all on public.perguntas_assistente_resumo from anon, authenticated;

-- 2) Controle de uso da IA (limite por dia e por visitante), usado só pela função assistente-ia
create table if not exists public.ia_uso (
  dia    date not null default current_date,
  chave  text not null,
  n      integer not null default 0,
  primary key (dia, chave)
);
alter table public.ia_uso enable row level security;   -- sem políticas: só a função (chave de serviço) acessa

create or replace function public.ia_registrar(p_chave text, p_limite_dia integer, p_limite_chave integer)
returns boolean language plpgsql security definer set search_path = public as $$
declare total integer; meu integer;
begin
  select coalesce(sum(n), 0) into total from ia_uso where dia = current_date;
  select coalesce(max(n), 0) into meu from ia_uso where dia = current_date and chave = p_chave;
  if total >= p_limite_dia or meu >= p_limite_chave then return false; end if;
  insert into ia_uso (dia, chave, n) values (current_date, p_chave, 1)
    on conflict (dia, chave) do update set n = ia_uso.n + 1;
  delete from ia_uso where dia < current_date - 60;
  return true;
end $$;
revoke execute on function public.ia_registrar(text, integer, integer) from public, anon, authenticated;
grant execute on function public.ia_registrar(text, integer, integer) to service_role;
