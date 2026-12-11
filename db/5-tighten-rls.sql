-- ════════════════════════════════════════════════════════════════════
-- GameRadar · 收紧访问策略：保留读 / 写 / 改，去掉删
-- ════════════════════════════════════════════════════════════════════
--
-- 给已经建好库的实例用的迁移脚本。在 Supabase Dashboard → SQL Editor
-- 里整段粘进去执行即可，可以重复执行（幂等）。
--
-- 为什么要收紧：
--   原来的策略是 `for all to anon using (true) with check (true)`，
--   等于任何拿到 publishable key 的人都能 DELETE 清空所有表。
--   而页面里所有写操作都是 POST / PATCH，没有一处 DELETE，
--   去掉删除权限对功能零影响。
--
-- 执行完怎么验证：
--   1. DELETE /rest/v1/keywords?id=eq.<任意id> 应该返回 204 且不删任何行；
--   2. 页面上改词库状态、拖看板、录社媒热度都应正常。
--
-- 如果想再上一档（真正的鉴权）：
--   把下面三处 using (true) / with check (true) 换成
--   `auth.uid() is not null`，然后在前端加 Supabase 邮箱登录，
--   页面里 GR_DB.key 之外还要带上登录拿到的 access_token。
-- ════════════════════════════════════════════════════════════════════

do $$
declare t text;
begin
  foreach t in array array[
    'games','signals','keywords','keyword_evidence','competitors',
    'sitemap_snapshots','sitemap_urls','projects','tasks','task_runs',
    'settings','state_kv'
  ]
  loop
    -- 老策略整条作废
    execute format('drop policy if exists single_user_all on %I', t);
    execute format('drop policy if exists gr_sel on %I', t);
    execute format('drop policy if exists gr_ins on %I', t);
    execute format('drop policy if exists gr_upd on %I', t);

    execute format('create policy gr_sel on %I for select to anon using (true)', t);
    execute format('create policy gr_ins on %I for insert to anon with check (true)', t);
    execute format('create policy gr_upd on %I for update to anon using (true) with check (true)', t);
  end loop;
end $$;

-- 表级权限也把 delete 摘掉，跟策略层保持一致（双保险）
do $$
declare t text;
begin
  foreach t in array array[
    'games','signals','keywords','keyword_evidence','competitors',
    'sitemap_snapshots','sitemap_urls','projects','tasks','task_runs',
    'settings','state_kv'
  ]
  loop
    execute format('revoke delete on %I from anon, authenticated', t);
  end loop;
end $$;

-- 自检：应该看到 12 张表、每张 3 条策略（sel / ins / upd），没有 all
select tablename, policyname, cmd
from pg_policies
where schemaname = 'public'
order by tablename, cmd;