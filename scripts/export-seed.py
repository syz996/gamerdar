#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把现有的真实数据导出成 seed.sql：180 词 / 38 游戏 / 360 条证据 / 4 竞品 / 2187 URL / 9 任务。
所有 UUID 用 uuid5 从名字派生，重复执行是幂等的（on conflict do update）。"""
import json, uuid, re, os, pathlib, datetime as dt

BASE = pathlib.Path(__file__).resolve().parent.parent   # 仓库根
ROOT = BASE
OUT = str(BASE / "db" / "seed.sql")
NS = uuid.UUID("6f3d1c2a-5b7e-4c8d-9a01-2f4b6c8d0e11")
TZ = dt.timezone(dt.timedelta(hours=8))


def uid(*parts):
    return str(uuid.uuid5(NS, "/".join(str(p) for p in parts)))


def q(v):
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v).replace("'", "''")
    return "'" + s + "'"


def jq(v):
    return q(json.dumps(v, ensure_ascii=False)) + "::jsonb"


def arr(v):
    if not v:
        return "'{}'"
    inner = ",".join('"' + str(x).replace('"', '\\"') + '"' for x in v)
    return "'{" + inner + "}'"


def ts(s):
    """'2026-12-11 13:55' / '12-11 14:0x' → timestamptz；无法解析的返回 null（界面显示无数据）"""
    if not s or "x" in s.lower():
        return "null"
    for fmt in ("%Y-%m-%d %H:%M", "%m-%d %H:%M"):
        try:
            d = dt.datetime.strptime(s, fmt)
            if fmt.startswith("%m"):
                d = d.replace(year=2026)
            return q(d.replace(tzinfo=TZ).isoformat())
        except ValueError:
            continue
    return "null"


def slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (s or "game")[:48] + "-" + uuid.uuid5(NS, name).hex[:6]


kw = json.load(open(f"{ROOT}/radar/kw-data.json", encoding="utf-8"))
sig = json.load(open(f"{ROOT}/radar/signal-data.json", encoding="utf-8"))
comp = json.load(open(f"{ROOT}/radar/comp-data.json", encoding="utf-8"))
tasks = json.load(open(f"{BASE}/data/tasks.json", encoding="utf-8"))

items = kw["items"]
out = ["-- 由 gamerdar/src/export-seed.py 生成，勿手改", "begin;", ""]

# ── 游戏：22 款 itch 新游 + 16 个竞品缺口反推的游戏 ──
games = {}
for c in sig["cards"]:
    if c.get("type") != "game":
        continue
    games[c["name"]] = dict(name=c["name"], source="itch", platform="browser",
                            genres=c.get("genres") or [], author=c.get("author"),
                            released_at=c.get("publishedDate"),
                            url=c.get("url"), heat=None)
for it in items:
    g = it["game"]
    if it["source"] == "sitemap" and g not in games:
        games[g] = dict(name=g, source="sitemap", platform="mobile", genres=[],
                        author=None, released_at=None, url=None, heat=None)

out.append("-- games")
for g in games.values():
    out.append(
        "insert into games (id,name,slug,source,platform,genres,author,released_at,itch_url) values ("
        f"{q(uid('game', g['name']))},{q(g['name'])},{q(slug(g['name']))},{q(g['source'])},"
        f"{q(g['platform'])},{arr(g['genres'])},{q(g['author'])},{q(g['released_at'])},{q(g['url'])}) "
        "on conflict (slug) do update set name=excluded.name, genres=excluded.genres;"
    )
out.append("")

# ── 词库 + 证据 ──
out.append("-- keywords")
kw_ids = {}
for it in items:
    kid = uid("kw", it["game"], it["keyword"])
    kw_ids[it["keyword"]] = kid
    p = it["parts"]
    out.append(
        "insert into keywords (id,keyword,game_id,intent,form,source,status,score,demand,gap,fresh,feas,"
        "parts_present,coverage,missing,status_why,freshness_days,competitor) values ("
        f"{q(kid)},{q(it['keyword'])},{q(uid('game', it['game']))},{q(it['intent'])},{q(it.get('form'))},"
        f"{q(it['source'])},{q(it['status'])},{it['total']},{q(p['demand'])},{q(p['gap'])},{q(p['fresh'])},{q(p['feas'])},"
        f"{len([v for v in p.values() if v is not None])},{q(it['coverage'])},{arr(it.get('missing'))},"
        f"{q(it.get('statusWhy'))},{q(it.get('freshnessDays'))},{jq(it.get('competitor') or {})}) "
        "on conflict (game_id,keyword) do update set score=excluded.score,status=excluded.status,"
        "demand=excluded.demand,gap=excluded.gap,fresh=excluded.fresh,feas=excluded.feas,"
        "parts_present=excluded.parts_present,coverage=excluded.coverage,missing=excluded.missing;"
    )
out.append("")

out.append("-- keyword_evidence")
for it in items:
    kid = kw_ids[it["keyword"]]
    for e in it.get("evidence", []):
        out.append(
            "insert into keyword_evidence (keyword_id,kind,value,confidence,source_url,captured_at,note) values ("
            f"{q(kid)},{q(e.get('kind'))},{q(e.get('value'))},{q(e.get('confidence','未知'))},"
            f"{q(e.get('url'))},{ts(e.get('captured_at'))},{q(e.get('note'))}) "
            "on conflict do nothing;"
        )
out.append("")

# ── 竞品与 sitemap 差分 ──
SMAP = {
    "crazygames.com": "https://www.crazygames.com/sitemap",
    "y8.com": "https://www.y8.com/sitemaps/y8/en/sitemap.xml.gz",
    "playhop.com": "https://playhop.com/sitemaps/sitemap.apps.index.xml",
    "miniclip.com": "https://www.miniclip.com/sitemap.xml",
    "silvergames.com": "https://www.silvergames.com/sitemap.xml",
}

out.append("-- competitors")
comp_ids = {}
for h in comp["hosts"]:
    cid = uid("comp", h["domain"])
    comp_ids[h["domain"]] = cid
    out.append(
        "insert into competitors (id,domain,sitemap_url,enabled,status,last_crawled_at,url_count,note) values ("
        f"{q(cid)},{q(h['domain'])},{q(SMAP.get(h['domain'], 'https://www.'+h['domain']+'/sitemap.xml'))},{q(h['enabled'])},"
        f"{q(h['status'])},{ts(h.get('lastCrawled'))},{q(h.get('urlCount'))},{q(h.get('note'))}) "
        "on conflict (domain) do update set status=excluded.status,last_crawled_at=excluded.last_crawled_at,"
        "url_count=excluded.url_count,note=excluded.note;"
    )
out.append("")

diffs = comp.get("diffs") or {comp["diff"]["domain"]: comp["diff"]}
B = 500
for domain, df in diffs.items():
    if domain not in comp_ids:
        continue
    snap_id = uid("snap", domain, comp["generated_at"])
    out.append("-- snapshot + urls（%s）" % domain)
    out.append(
        "insert into sitemap_snapshots (id,competitor_id,taken_at,url_count,note) values ("
        f"{q(snap_id)},{q(comp_ids[domain])},{ts(comp['generated_at'])},{df.get('curr') or len(df['rows'])},"
        f"{q(df.get('note'))}) on conflict (id) do nothing;"
    )
    rows = df["rows"]
    for i in range(0, len(rows), B):
        chunk = rows[i:i + B]
        vals = ",".join(
            "(" + ",".join([q(snap_id), q(r["url"]), q(r.get("type")), q(None), q(r.get("game")),
                            q(r.get("firstSeen") is not None), q(r.get("firstSeen"))]) + ")"
            for r in chunk
        )
        out.append("insert into sitemap_urls (snapshot_id,url,page_type,game_id,game_name,is_new,first_seen_at) values "
                   + vals + " on conflict (snapshot_id,url) do nothing;")
out.append("")

# ── 任务与运行日志 ──
out.append("-- tasks")
for t in tasks["tasks"]:
    tid = uid("task", t["name"])
    out.append(
        "insert into tasks (id,name,source,kind,cron,enabled,last_status,consec_fail,note) values ("
        f"{q(tid)},{q(t['name'])},{q(t.get('source'))},{q(t.get('kind'))},{q(t.get('freq'))},"
        f"{q(t['status'] != 'idle')},{q(t['status'])},{t.get('consec',0)},{q(t.get('error') or None)}) "
        "on conflict (name) do update set last_status=excluded.last_status,consec_fail=excluded.consec_fail,note=excluded.note;"
    )
    for r in t.get("runs", []):
        out.append(
            "insert into task_runs (task_id,started_at,duration_s,http_status,status,result,error,log) values ("
            f"{q(tid)},{ts(r.get('at'))},null,{q(r.get('http'))},{q(r.get('st'))},{q(t.get('result'))},"
            f"{q(t.get('error') or None)},{jq(r.get('lines') or [])});"
        )
out.append("")

# ── 设置 ──
w = kw["weights"]
out.append("-- settings")
out.append(
    "insert into settings (id,weights,notify,lang) values (1,"
    + jq({"demand": w["demand"], "gap": w["gap"], "fresh": w["fresh"], "feas": w["feas"]})
    + "," + jq({"email": "", "webhook": "", "newWordScore": 85, "consecFail": 2}) + ",'zh') "
    "on conflict (id) do update set weights=excluded.weights;"
)
out.append("")
out.append("commit;")

open(OUT, "w", encoding="utf-8").write("\n".join(out))
print("written", OUT, len("\n".join(out)) // 1024, "KB")
print("games", len(games), "keywords", len(items),
      "evidence", sum(len(i.get('evidence', [])) for i in items),
      "urls", len(rows), "tasks", len(tasks["tasks"]))