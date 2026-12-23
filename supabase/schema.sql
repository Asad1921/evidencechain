-- ============================================================
-- EvidenceChain — Supabase Schema
-- Run this entire file in:
--   Supabase Dashboard → SQL Editor → New query → Run
-- ============================================================

-- ── Extensions ───────────────────────────────────────────────────────────────
create extension if not exists "uuid-ossp";

-- ── Enums ────────────────────────────────────────────────────────────────────
do $$ begin
  create type user_role as enum (
    'ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN','ANALYST','AUDITOR'
  );
exception when duplicate_object then null; end $$;

do $$ begin
  create type case_status as enum (
    'OPEN','IN_PROGRESS','CLOSED','ARCHIVED'
  );
exception when duplicate_object then null; end $$;

do $$ begin
  create type custody_event_type as enum (
    'ACQUIRED','TRANSFERRED','ACCESSED','EXAMINED',
    'STORED','RELEASED','VERIFIED'
  );
exception when duplicate_object then null; end $$;

-- ── profiles (extends auth.users) ────────────────────────────────────────────
create table if not exists public.profiles (
  id              uuid primary key references auth.users(id) on delete cascade,
  username        text unique not null,
  email           text unique not null,
  full_name       text not null,
  role            user_role not null default 'AUDITOR',
  is_active       boolean not null default true,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

-- Auto-create profile row on new Supabase Auth signup
create or replace function public.handle_new_user()
returns trigger language plpgsql security definer as $$
begin
  insert into public.profiles (id, username, email, full_name, role, is_active)
  values (
    new.id,
    coalesce(new.raw_user_meta_data->>'username',
             split_part(new.email, '@', 1)),
    new.email,
    coalesce(new.raw_user_meta_data->>'full_name', new.email),
    'AUDITOR',
    true
  )
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute procedure public.handle_new_user();

-- ── cases ─────────────────────────────────────────────────────────────────────
create table if not exists public.cases (
  id                    uuid primary key default uuid_generate_v4(),
  case_number           text unique not null,
  title                 text not null,
  description           text,
  status                case_status not null default 'OPEN',
  lead_investigator_id  uuid references public.profiles(id),
  created_by_id         uuid not null references public.profiles(id),
  created_at            timestamptz not null default now(),
  updated_at            timestamptz not null default now()
);

create index if not exists idx_cases_status      on public.cases(status);
create index if not exists idx_cases_created_at  on public.cases(created_at desc);

-- ── evidence_items ────────────────────────────────────────────────────────────
create table if not exists public.evidence_items (
  id                        uuid primary key default uuid_generate_v4(),
  evidence_code             text unique not null,
  case_id                   uuid not null references public.cases(id),
  description               text not null,
  source_device             text not null,
  acquisition_method        text not null,
  acquisition_location      text not null,
  acquired_at               timestamptz not null,
  acquired_by_id            uuid not null references public.profiles(id),
  original_filename         text not null,
  mime_type                 text not null,
  file_size_bytes           bigint not null,
  sha256_hash               text not null,
  sha512_hash               text not null,
  -- Supabase Storage path (bucket: evidence-files)
  storage_path              text not null,
  encryption_algorithm      text not null default 'supabase-managed',
  encryption_nonce          text not null default 'supabase-managed',
  encrypted_file_path       text not null,
  current_custodian_id      uuid references public.profiles(id),
  current_status            text not null default 'ACQUIRED',
  last_verified_at          timestamptz,
  last_verification_status  text,
  created_at                timestamptz not null default now()
);

create index if not exists idx_evidence_case_id    on public.evidence_items(case_id);
create index if not exists idx_evidence_created_at on public.evidence_items(created_at desc);

-- ── custody_events ────────────────────────────────────────────────────────────
create table if not exists public.custody_events (
  id                  uuid primary key default uuid_generate_v4(),
  evidence_id         uuid not null references public.evidence_items(id),
  sequence_number     integer not null,
  event_type          custody_event_type not null,
  actor_id            uuid not null references public.profiles(id),
  actor_role          text not null,
  from_user_id        uuid references public.profiles(id),
  to_user_id          uuid references public.profiles(id),
  reason              text,
  tool_used           text,
  notes               text,
  evidence_hash_sha256 text not null,
  occurred_at         timestamptz not null default now(),
  unique (evidence_id, sequence_number)
);

create index if not exists idx_custody_evidence_id  on public.custody_events(evidence_id);
create index if not exists idx_custody_occurred_at  on public.custody_events(occurred_at desc);

-- ── audit_log ─────────────────────────────────────────────────────────────────
create table if not exists public.audit_log (
  id                  uuid primary key default uuid_generate_v4(),
  sequence_index      integer unique not null,
  timestamp           timestamptz not null default now(),
  actor_id            uuid references public.profiles(id),
  actor_username      text,
  actor_role          text,
  action              text not null,
  resource_type       text not null,
  resource_id         text,
  payload_json        text not null default '{}',
  previous_hash       text not null,
  entry_hash          text not null,
  signature           text not null,
  signature_algorithm text not null default 'SHA-256-chain'
);

create index if not exists idx_audit_sequence on public.audit_log(sequence_index);
create index if not exists idx_audit_action   on public.audit_log(action);
create index if not exists idx_audit_ts       on public.audit_log(timestamp desc);

-- ── reports ───────────────────────────────────────────────────────────────────
create table if not exists public.reports (
  id                  uuid primary key default uuid_generate_v4(),
  report_code         text unique not null,
  case_id             uuid references public.cases(id),
  evidence_id         uuid references public.evidence_items(id),
  generated_by_id     uuid not null references public.profiles(id),
  report_format       text not null default 'JSON',
  generated_at        timestamptz not null default now(),
  audit_chain_status  text not null default 'UNKNOWN',
  integrity_status    text not null default 'UNKNOWN'
);

create index if not exists idx_reports_generated_at on public.reports(generated_at desc);

-- ══════════════════════════════════════════════════════════════════════════════
-- ROW LEVEL SECURITY
-- ══════════════════════════════════════════════════════════════════════════════

alter table public.profiles       enable row level security;
alter table public.cases          enable row level security;
alter table public.evidence_items enable row level security;
alter table public.custody_events enable row level security;
alter table public.audit_log      enable row level security;
alter table public.reports        enable row level security;

-- Helper: get role of the current user
create or replace function public.my_role()
returns text language sql security definer stable as $$
  select role::text from public.profiles where id = auth.uid();
$$;

-- ── profiles policies ─────────────────────────────────────────────────────────
-- Anyone signed in can view all profiles (needed for user directory)
create policy "profiles: authenticated can view"
  on public.profiles for select
  using (auth.role() = 'authenticated');

-- Users can update their own profile; admins can update any
create policy "profiles: update own or admin"
  on public.profiles for update
  using (auth.uid() = id or public.my_role() = 'ADMIN');

-- ── cases policies ────────────────────────────────────────────────────────────
create policy "cases: authenticated can view"
  on public.cases for select
  using (auth.role() = 'authenticated');

create policy "cases: investigators and above can insert"
  on public.cases for insert
  with check (public.my_role() in ('ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN'));

create policy "cases: investigators and above can update"
  on public.cases for update
  using (public.my_role() in ('ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN'));

-- ── evidence_items policies ───────────────────────────────────────────────────
create policy "evidence: authenticated can view"
  on public.evidence_items for select
  using (auth.role() = 'authenticated');

create policy "evidence: writers can insert"
  on public.evidence_items for insert
  with check (public.my_role() in ('ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN'));

create policy "evidence: writers can update"
  on public.evidence_items for update
  using (public.my_role() in ('ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN'));

-- ── custody_events policies ───────────────────────────────────────────────────
create policy "custody: authenticated can view"
  on public.custody_events for select
  using (auth.role() = 'authenticated');

create policy "custody: writers can insert"
  on public.custody_events for insert
  with check (auth.role() = 'authenticated');

-- ── audit_log policies ────────────────────────────────────────────────────────
create policy "audit: authenticated can view"
  on public.audit_log for select
  using (auth.role() = 'authenticated');

create policy "audit: authenticated can insert"
  on public.audit_log for insert
  with check (auth.role() = 'authenticated');

-- No update/delete on audit_log — append-only
create policy "audit: no update"
  on public.audit_log for update
  using (false);

create policy "audit: no delete"
  on public.audit_log for delete
  using (false);

-- ── reports policies ──────────────────────────────────────────────────────────
create policy "reports: authenticated can view"
  on public.reports for select
  using (auth.role() = 'authenticated');

create policy "reports: authenticated can insert"
  on public.reports for insert
  with check (auth.role() = 'authenticated');

-- ══════════════════════════════════════════════════════════════════════════════
-- STORAGE BUCKET
-- (Run this OR create it in Dashboard → Storage → New bucket)
-- ══════════════════════════════════════════════════════════════════════════════

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values (
  'evidence-files',
  'evidence-files',
  false,            -- private bucket — files are NOT publicly accessible
  26214400,         -- 25 MB limit per file
  array[
    'text/plain','text/csv','text/xml','application/json',
    'application/pdf','application/octet-stream',
    'image/png','image/jpeg','image/jpg'
  ]
)
on conflict (id) do nothing;

-- Storage RLS: authenticated users can upload
create policy "storage: authenticated can upload"
  on storage.objects for insert
  with check (bucket_id = 'evidence-files' and auth.role() = 'authenticated');

-- Storage RLS: authenticated users can download
create policy "storage: authenticated can download"
  on storage.objects for select
  using (bucket_id = 'evidence-files' and auth.role() = 'authenticated');

-- Storage RLS: only writers can delete
create policy "storage: writers can delete"
  on storage.objects for delete
  using (
    bucket_id = 'evidence-files'
    and public.my_role() in ('ADMIN','INVESTIGATOR','EVIDENCE_CUSTODIAN')
  );

-- ══════════════════════════════════════════════════════════════════════════════
-- SEED: first admin user
-- After you sign up with your email, run this to promote yourself to ADMIN:
--
--   update public.profiles
--   set role = 'ADMIN'
--   where email = 'your@email.com';
--
-- ══════════════════════════════════════════════════════════════════════════════
