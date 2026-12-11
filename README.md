# GameRadar

游戏需求词库站，个人版。用 itch 新游、社媒讨论、竞品 sitemap 三类信号，产出需求词库和证据链。

纯静态站，八个页面，无构建步骤。静态部分双击 `index.html` 就能看；数据和同步走 Supabase。

---

## 目录结构

```
.
├── index.html        概览
├── signal.html       信号流
├── keywords.html     需求词库
├── games.html        游戏档案
├── competitor.html   竞品监控
├── board.html        机会看板
├── tasks.html        任务中心
├── settings.html     设置
├── manifest.json     PWA 清单（添加到主屏幕）
├── robots.txt        全站禁止抓取
├── icon-180.png      iOS 主屏图标
├── icon-192.png
├── icon-512.png
├── scripts/          数据脚本（Python，可选）
└── db/               建库 SQL 与数据层
```

页面之间是相对跳转（`keywords.html` 这种），换托管平台不用改路径。

---

## 云端配置在哪

每个页面的 `<head>` 顶部有一行，全站唯一一处配置：

```html
<script id="GR-DBCFG">window.GR_DB={url:"https://xxx.supabase.co",key:"sb_publishable_xxx"};</script>
```

- `GR_DB` 是数据层配置，页面里 `window.GRDB` 读写数据库用的就是它。
- 换项目或轮换 key 时，**八页各改这一行**即可，别处不再有第二份。

这个 key 是 Supabase 的 **publishable key**，设计上就是给浏览器用的公开密钥，不是管理员密钥。真正的门禁是数据库里的 RLS 策略（见下）。

---

## 部署到 Cloudflare Pages（推荐）

免费，支持私有仓库，静态请求不计费。

1. 推到 GitHub（**建议私有**，理由见下方「安全」）。
2. Cloudflare Dashboard → Workers & Pages → Create → Pages → Connect to Git。
3. 构建配置：Framework preset `None`、Build command **留空**、Build output directory `/`。
4. 保存，等一两分钟拿到 `xxx.pages.dev`。

以后 `git push` 自动部署。

## 部署到 GitHub Pages

仓库根目录就是站点根，不用配置。但**仓库必须 Public**（私有仓库用 Pages 要 Pro）。

---

## 数据分两层

**第一层：内容，存在数据库表里**

`games` `keywords` `keyword_evidence` `competitors` `sitemap_snapshots` `sitemap_urls` `projects` `signals` `tasks` `task_runs` `settings`，共 11 张表。

建表在 `db/1-schema.sql`，种子数据在 `db/2-core.sql`（22 个词、66 条证据）。两份合并后一次性执行，或直接用 Supabase SQL Editor 分次跑。

**第二层：界面状态，存在 `state_kv` 一张 kv 表**

| 键 | 内容 |
|---|---|
| `gr-board-v1` | 看板列位置 |
| `gr-social-v1` | 社媒热度人工录入 |
| `gr-merge-v1` | 竞品 URL 归并结果 |
| `gr-kw-ov-v1` | 词库状态 / 监控 / 覆盖 |

这张表的建表语句在 `db/4-state_kv.sql`。

**同步怎么走的**：页面 `<head>` 里有一层 `GR-SYNC`。

- 写：`localStorage` 一变化就推云端（防抖 500ms）。通过包装 `Storage.prototype.setItem` 实现，不改业务代码。
- 读：页面加载后拉一次，云端比本地新才覆盖，然后自动刷新一次让界面吃到新数据。
- 冲突：每个键记本地写入时间戳，旧的不会盖掉新的。
- 失败：断网、表不存在、字段异常，一律静默跳过，页面用本地数据照常工作。

---

## 安全

**publishable key 写在 HTML 里是正常的**，Supabase 官方设计如此。但它能做什么，完全取决于 RLS 策略。

当前策略分三条：

```sql
create policy gr_sel on <表> for select to anon using (true);
create policy gr_ins on <表> for insert to anon with check (true);
create policy gr_upd on <表> for update to anon using (true) with check (true);
```

读、写、改全开，**删除被关掉**。页面里所有写操作都是 POST / PATCH，没有一处 DELETE，所以这个限制对功能零影响；但它挡住了「拿到 key 的人一条 SQL 清空全库」这种最坏情况。

仍要守住两件事：

1. **仓库别设公开。** 公开仓库 = key 公开 = 数据库对全网可读可改。用 Cloudflare Pages + 私有仓库即可。
2. **页面别外传。** 已经加了 `noindex,nofollow` 和全站禁抓取的 `robots.txt`，搜索引擎收不进去，但链接本身不要随便发。

已经建好库、想要这份收紧策略的，执行 `db/5-tighten-rls.sql`（幂等，可重复跑）；新建库直接跑 `1-schema.sql` 就已经是收紧版。

---

## scripts/ 说明

采集与处理脚本，Python 3，不参与部署。

| 脚本 | 作用 |
|---|---|
| `age-filter.py` | 上架超 30 天的游戏自动拦截 |
| `comp-match.py` | 词与竞品 sitemap URL 比对 |
| `comp-keymatch.py` | 关键词级竞品匹配 |
| `collect-sitemaps.py` | 抓取竞品 sitemap |
| `export-seed.py` | 导出建库种子 SQL |
| `games-as-keywords.py` | 游戏名转词库条目 |

**这些是构建期脚本，仓库里不能直接跑**，说清楚免得踩坑：

- 输入是 `radar/` 目录下的采集产物（游戏、信号、趋势、竞品 sitemap 的原始 JSON），这些中间数据体积大且随时过期，**没有随仓库分发**。
- 输出会改写 `data/` 与页面内嵌 JSON。数组已经在 `db/2-core.sql` 和页面里了，不需要重跑。
- 路径按脚本自身位置推导（仓库根），不再绑定某台机器的绝对路径。

要用的话，先把采集结果放进仓库根的 `radar/`，再从这个根目录执行。数据源可达性也有限：Reddit / YouTube / TikTok / X 在当前网络环境均不可达，所以社媒热度走人工录入这条路。

---

## 已知限制

- **社媒热度靠手动录入**，四个社交源都未接自动采集。
- **趋势数据是静态快照**，不自动更新。近 12 周数值用于状态判定（`≥5` 且非泛词进「候选」）。
- **竞品覆盖不全**。7 个站约 3,700 条 sitemap URL，其中 5 个站只有 300 条样本。「无匹配」不等于全站没有。
- **任务中心的「手动触发」是静态提示**，采集脚本不能从网页触发。
- **无用户体系**，靠「链接不公开 + 私有仓库」当访问控制，不是真正的鉴权。