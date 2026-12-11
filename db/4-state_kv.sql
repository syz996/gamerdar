-- GameRadar · 状态同步表（看板位置 / 社媒录入 / 竞品归并 / 词库覆盖）
create table if not exists state_kv (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);
alter table state_kv enable row level security;

-- 读 + 写 + 改，不给删。页面里没有 DELETE 调用。
drop policy if exists single_user_all on state_kv;
drop policy if exists gr_sel on state_kv;
drop policy if exists gr_ins on state_kv;
drop policy if exists gr_upd on state_kv;
create policy gr_sel on state_kv for select to anon using (true);
create policy gr_ins on state_kv for insert to anon with check (true);
create policy gr_upd on state_kv for update to anon using (true) with check (true);