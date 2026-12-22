-- Basketball leagues and drafts. New tables only: touches nothing that belongs to Baseball or the Suite.
-- For a DEVELOPMENT database. Do not run against production without the owner's approval. Safe to re-run.
--
-- Same access rule as Baseball's shared tables: only the app server's service_role key can reach them. Row level
-- security is on with no policies, and anon / authenticated hold nothing, so a browser can never read them.
-- Membership and private information are checked by the app (fantasy/league.py) on every read and write.

create table if not exists public.basketball_leagues (
    key text primary key check (key ~ '^[A-Za-z0-9_-]{1,80}$'),
    doc jsonb not null,
    revision integer not null check (revision > 0),
    code text generated always as (doc ->> 'code') stored,
    members text[] not null default '{}',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);
create unique index if not exists basketball_leagues_code_idx on public.basketball_leagues (code);
create index if not exists basketball_leagues_members_idx on public.basketball_leagues using gin (members);

create table if not exists public.basketball_drafts (
    key text primary key references public.basketball_leagues (key) on delete cascade,
    doc jsonb not null,
    revision integer not null check (revision > 0),
    updated_at timestamptz not null default now()
);

-- The players a draft was started with. Written once, so picks stay small.
create table if not exists public.basketball_pools (
    key text primary key references public.basketball_leagues (key) on delete cascade,
    doc jsonb not null,
    revision integer not null check (revision > 0),
    updated_at timestamptz not null default now()
);

-- Who has the draft room open: one small row per league, kept apart from the draft so presence never touches picks.
create table if not exists public.basketball_presence (
    key text primary key references public.basketball_leagues (key) on delete cascade,
    doc jsonb not null,
    revision integer not null check (revision > 0),
    updated_at timestamptz not null default now()
);

-- Account names, so a commissioner can invite a manager by name; each row also lists that account's invitations.
create table if not exists public.basketball_accounts (
    key text primary key check (key ~ '^[a-z0-9_-]{1,60}$'),
    doc jsonb not null,
    revision integer not null check (revision > 0),
    updated_at timestamptz not null default now()
);

do $$
declare t text;
begin
    foreach t in array array['basketball_leagues', 'basketball_drafts', 'basketball_pools', 'basketball_presence',
                              'basketball_accounts'] loop
        execute format('alter table public.%I enable row level security', t);
        execute format('revoke all on table public.%I from anon, authenticated', t);
        execute format('grant select, insert, update, delete on table public.%I to service_role', t);
    end loop;
end $$;

notify pgrst, 'reload schema';

-- Rollback: drop table public.basketball_accounts, public.basketball_presence, public.basketball_pools, public.basketball_drafts, public.basketball_leagues;
