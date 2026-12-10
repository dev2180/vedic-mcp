-- Let vedic_users hold a GitHub identity ("github:<numeric id>") as well as an ORCID iD.
-- Existing rows already match the new rule, so nothing is rewritten.
-- Check constraint name is looked up, so this works whatever Supabase called it.
do $$
declare c text;
begin
  select conname into c from pg_constraint
   where conrelid = 'public.vedic_users'::regclass and contype = 'c' and pg_get_constraintdef(oid) like '%orcid%';
  if c is not null then execute format('alter table public.vedic_users drop constraint %I', c); end if;
  alter table public.vedic_users add constraint vedic_users_identity_check
    check (orcid ~ '^(\d{4}-\d{4}-\d{4}-\d{3}[\dX]|github:[1-9]\d{0,19})$');
end $$;
