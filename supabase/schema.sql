-- MixAdvisor tables in Supabase (run once in the SQL editor of the project).
-- Same columns as data/clients.csv, data/proposals.csv and data/rates.csv.
-- Row Level Security is on with no policies: only the server-side secret key
-- (Streamlit Secrets, never in git) can read or write.

create table if not exists clients (
  client_id             integer primary key,
  full_name             text not null,
  age                   integer,
  earners               integer,
  children              integer,
  occupation            text,
  employment_type       text,
  seniority_years       integer,
  net_income            integer,
  monthly_obligations   integer default 0,
  income_outlook        text,
  property_price        bigint,
  equity                bigint,
  loan_amount           bigint,
  dwelling_type         text,
  goal_years            integer,
  goal_max_payment      integer,
  goal_early_repay_year integer,
  volatility_tolerance  text,          -- legacy self-report, no longer asked or used
  goal_low_cpi          integer default 0,
  plans_text            text
);

create table if not exists proposals (
  id            bigint generated always as identity primary key,
  client_id     integer not null references clients (client_id),
  alternative   text not null,
  advisor_note  text,
  recommended   text,
  saved_at      text not null          -- ISO time, as in proposals.csv
);

create table if not exists rates (
  track        text not null,
  ltv_max      numeric not null,
  years_max    integer not null,
  annual_rate  numeric not null,
  primary key (track, ltv_max, years_max)
);

alter table clients   enable row level security;
alter table proposals enable row level security;
alter table rates     enable row level security;

-- Only the server-side secret key (service_role) gets API access; anon and authenticated get none.
grant select, insert, update on clients, proposals, rates to service_role;
