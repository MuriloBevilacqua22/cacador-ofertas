-- Preço-alvo e liga/desliga por modelo, ajustes gerais e alertas enviados.
create table if not exists targets (
    model_id        text primary key references models(id) on delete cascade,
    target_price    numeric(12,2),
    alerts_enabled  boolean not null default true,
    updated_at      timestamptz not null default now()
);

create table if not exists settings (
    key    text primary key,
    value  jsonb not null
);

create table if not exists alerts (
    id        bigserial primary key,
    model_id  text not null references models(id) on delete cascade,
    sent_at   timestamptz not null,
    price     numeric(12,2) not null,
    reason    text not null,
    store_id  text,
    url       text
);
create index if not exists alerts_model_sent_idx on alerts(model_id, sent_at desc);

alter table targets  enable row level security;
alter table settings enable row level security;
alter table alerts   enable row level security;
