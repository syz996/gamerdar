-- GameRadar · 数据库结构 v1（Postgres 14+ / Supabase 可直接在 SQL Editor 执行）
-- 口径见《GameRadar 产品需求文档 V2.0》§数据模型。
-- 设计原则：未知一律 NULL，不用 0 或均值填充；分数与分项分开存，便于"为什么"展开。

-- ────────────────────────────── 基础 ──────────────────────────────
-- PG13+ 已内置 gen_random_uuid()，pgcrypto 只是给更老的库兜底；装不上也不影响
do $$ begin
  create extension if not exists pgcrypto;
exception when others then
  raise notice 'pgcrypto 不可用，改用内置 gen_random_uuid()';
end $$;

-- 本地裸 Postgres 执行时补一个 anon 角色，Supabase 上已存在，此句无副作用
do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'anon') then
    create role anon nologin;
  end if;
end $$;

create or replace function gr_touch_updated_at() returns trigger as $$
begin
  new.updated_at = now();
  return new;
end $$ language plpgsql;

-- ────────────────────────────── 游戏 ──────────────────────────────
create table if not exists games (
  id           uuid primary key default gen_random_uuid(),
  name         text not null,
  slug         text not null unique,
  source       text not null check (source in ('itch','sitemap','manual')),
  platform     text default 'browser',
  genres       text[] default '{}',
  author       text,
  released_at  date,
  itch_url     text,
  heat_score   int,
  created_at   timestamptz not null default now()
);

-- ────────────────────────────── 信号（只追加，不改写） ──────────────────────────────
create table if not exists signals (
  id            bigserial primary key,
  type          text not null check (type in ('game','social','sitemap')),
  source        text not null,                 -- itch / reddit / youtube / tiktok / x / silvergames.com …
  game_id       uuid references games(id) on delete set null,
  url           text,
  title         text,
  payload       jsonb default '{}'::jsonb,
  engagement    int,                           -- 社交源用；未知保持 null
  collected_at  timestamptz not null default now(),
  handled       boolean not null default false,
  handled_at    timestamptz
);
create index if not exists signals_recent_idx on signals (collected_at desc);
create index if not exists signals_source_idx on signals (source, collected_at desc);

-- ────────────────────────────── 词库（产品本体） ──────────────────────────────
create table if not exists keywords (
  id             uuid primary key default gen_random_uuid(),
  keyword        text not null,
  game_id        uuid references games(id) on delete cascade,
  intent         text not null check (intent in ('认知','玩法','查询','替代','获取','故障')),
  form           text,
  source         text,                         -- 词是从哪类信号推出来的
  status         text not null default '待观察'
                 check (status in ('候选','待观察','验证','立项','已上线','忽略')),
  score          numeric(5,2),
  demand         numeric(5,2),                 -- 未知 = null，禁止填 0
  gap            numeric(5,2),
  fresh          numeric(5,2),
  feas           numeric(5,2),
  parts_present  int,                          -- 实际参与加权的分项数（3 或 4）
  coverage       text,                         -- 例如 '3/4'
  missing        text[] default '{}',          -- 缺哪几项，按名列出
  status_why     text,
  freshness_days int,
  watching       boolean not null default false,  -- 「加入监控」，与状态互不干扰
  competitor     jsonb default '{}'::jsonb,    -- {domain, hasPage, pages, urls[]}
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now(),
  unique (game_id, keyword)
);
create index if not exists keywords_rank_idx  on keywords (status, score desc nulls last);
create index if not exists keywords_game_idx  on keywords (game_id);
create index if not exists keywords_intent_idx on keywords (intent, score desc nulls last);

drop trigger if exists keywords_touch on keywords;
create trigger keywords_touch before update on keywords
  for each row execute function gr_touch_updated_at();

-- ────────────────────────────── 证据链 ──────────────────────────────
create table if not exists keyword_evidence (
  id          bigserial primary key,
  keyword_id  uuid not null references keywords(id) on delete cascade,
  kind        text not null,                   -- 上游信号 / 竞品覆盖 / 社区讨论量 / 视频供给 / 搜索建议 …
  value       text not null,
  confidence  text not null check (confidence in ('实测','推断','未知')),
  source_url  text,
  captured_at timestamptz,
  note        text,
  created_at  timestamptz not null default now()
);
create index if not exists evidence_kw_idx on keyword_evidence (keyword_id, captured_at desc);
-- 同一词的同一条证据只存一次，保证 seed 可重复执行
create unique index if not exists evidence_dedup_idx on keyword_evidence (keyword_id, kind, value);

-- ────────────────────────────── 竞品 ──────────────────────────────
create table if not exists competitors (
  id             uuid primary key default gen_random_uuid(),
  domain         text not null unique,
  sitemap_url    text,
  enabled        boolean not null default false,
  status         text not null default 'ready'
                 check (status in ('ok','blocked','ready','fail')),
  last_crawled_at timestamptz,
  url_count      int,
  note           text,
  created_at     timestamptz not null default now()
);

create table if not exists sitemap_snapshots (
  id            uuid primary key default gen_random_uuid(),
  competitor_id uuid not null references competitors(id) on delete cascade,
  taken_at      timestamptz not null default now(),
  url_count     int not null,
  raw_hash      text,
  note          text
);
create index if not exists snapshots_comp_idx on sitemap_snapshots (competitor_id, taken_at desc);

create table if not exists sitemap_urls (
  id            bigserial primary key,
  snapshot_id   uuid not null references sitemap_snapshots(id) on delete cascade,
  url           text not null,
  page_type     text,                          -- 游戏页 / 文章页 / 其他
  game_id       uuid references games(id) on delete set null,
  game_name     text,                          -- 从 URL 反推的名字，归并前的原始值
  is_new        boolean not null default true,
  first_seen_at date,
  unique (snapshot_id, url)
);
create index if not exists sitemap_urls_new_idx on sitemap_urls (snapshot_id, is_new);

-- ────────────────────────────── 立项与 brief ──────────────────────────────
create table if not exists projects (
  id           uuid primary key default gen_random_uuid(),
  keyword_id   uuid not null unique references keywords(id) on delete cascade,
  site         text,
  content_type text,
  target_url   text,
  priority     text check (priority in ('P0','P1','P2')),
  brief        jsonb default '{}'::jsonb,
  status       text not null default '立项'
               check (status in ('立项','已上线','已放弃')),
  created_at   timestamptz not null default now()
);

-- ────────────────────────────── 任务与运行日志 ──────────────────────────────
create table if not exists tasks (
  id          uuid primary key default gen_random_uuid(),
  name        text not null unique,
  source      text,
  kind        text,
  cron        text,
  enabled     boolean not null default true,
  last_status text check (last_status in ('ok','warn','bad','idle')),
  consec_fail int not null default 0,
  note        text,
  created_at  timestamptz not null default now()
);

create table if not exists task_runs (
  id          bigserial primary key,
  task_id     uuid not null references tasks(id) on delete cascade,
  started_at  timestamptz,                     -- 采集器没记到秒级时间时保持 null，界面显示"—"
  duration_s  numeric(8,2),                    -- 未知 = null，界面显示"无数据"
  http_status int,
  status      text not null check (status in ('ok','warn','bad')),
  result      text,
  error       text,
  log         jsonb default '[]'::jsonb
);
create index if not exists runs_task_idx on task_runs (task_id, started_at desc);

-- ────────────────────────────── 设置（单行） ──────────────────────────────
create table if not exists settings (
  id         int primary key default 1 check (id = 1),
  weights    jsonb not null default '{"demand":0.35,"gap":0.30,"fresh":0.20,"feas":0.15}'::jsonb,
  notify     jsonb not null default '{"email":"","webhook":"","newWordScore":85,"consecFail":2}'::jsonb,
  lang       text not null default 'zh',
  updated_at timestamptz not null default now()
);
insert into settings (id) values (1) on conflict (id) do nothing;

-- ────────────────────────────── 访问控制 ──────────────────────────────
-- 单用户工具的取舍：前端直连 publishable key，读 + 写 + 改全开，但**不给删**。
-- 页面里所有写操作都是 POST / PATCH，没有一处 DELETE，去掉删除权限不影响功能，
-- 但能挡住「拿到 key 的人一条 SQL 清空全库」这种最坏情况。
-- 想再上一档：把 using (true) 换成 auth.uid() is not null，并在前端加邮箱登录。
alter table games            enable row level security;
alter table signals          enable row level security;
alter table keywords         enable row level security;
alter table keyword_evidence enable row level security;
alter table competitors      enable row level security;
alter table sitemap_snapshots enable row level security;
alter table sitemap_urls     enable row level security;
alter table projects         enable row level security;
alter table tasks            enable row level security;
alter table task_runs        enable row level security;
alter table settings         enable row level security;

do $$
declare t text;
begin
  foreach t in array array['games','signals','keywords','keyword_evidence','competitors',
                           'sitemap_snapshots','sitemap_urls','projects','tasks','task_runs','settings']
  loop
    execute format('drop policy if exists single_user_all on %I', t);
    execute format('drop policy if exists gr_sel on %I', t);
    execute format('drop policy if exists gr_ins on %I', t);
    execute format('drop policy if exists gr_upd on %I', t);
    execute format('create policy gr_sel on %I for select to anon using (true)', t);
    execute format('create policy gr_ins on %I for insert to anon with check (true)', t);
    execute format('create policy gr_upd on %I for update to anon using (true) with check (true)', t);
  end loop;
end $$;