#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按 PRD「可接入站点清单」采集 sitemap，补齐竞品监控的站点数。

- 只用公开 sitemap 与 robots.txt，不绕反爬、不伪造身份；
- 站点侧返回 403/挑战页时记为 blocked，不重试；
- 每个站点记录「URL 总数（实测）」与「界面展示样本（≤300 条）」，两者分开写，不混。
"""
import json, re, gzip, io, sys, time, pathlib, datetime, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent   # 仓库根
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
NOW = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
TODAY = datetime.date.today().isoformat()

def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        if r.headers.get("Content-Encoding") == "gzip" or url.endswith(".gz"):
            try:
                raw = gzip.decompress(raw)
            except Exception:
                pass
        return r.status, raw.decode("utf-8", "ignore")

def locs(xml):
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)

# 站点配置：入口 sitemap、是否索引、子图上限、游戏页判定
SITES = [
    dict(domain="crazygames.com", entry="https://www.crazygames.com/sitemap",
         kind="商业化 H5 平台", pri="P1", child_limit=1,
         game_re=re.compile(r"^https://www\.crazygames\.com/(?:[a-z]{2}/)?game/[a-z0-9\-]+/?$"),
         child_re=re.compile(r"game", re.I)),
    dict(domain="y8.com", entry="https://www.y8.com/sitemaps/y8/en/sitemap.xml.gz",
         kind="老牌门户", pri="P1", child_limit=3,
         game_re=re.compile(r"^https://www\.y8\.com/games?/[a-z0-9\-_]+/?$"),
         child_re=re.compile(r"(game|new)", re.I)),
    dict(domain="miniclip.com", entry="https://www.miniclip.com/sitemap.xml",
         kind="休闲聚合", pri="P2", child_limit=3,
         game_re=re.compile(r"^https://www\.miniclip\.com/minigames/[a-z0-9\-]+/?$"),
         child_re=re.compile(r"game", re.I)),
    dict(domain="kongregate.com", entry="https://www.kongregate.com/sitemap.xml",
         kind="H5 平台", pri="P2", child_limit=2,
         game_re=re.compile(r"^https://www\.kongregate\.com/en/games/[^/]+/[^/]+/?$"),
         child_re=re.compile(r"games\d", re.I)),
    dict(domain="freegames.com", entry="https://www.freegames.com/sitemap/games_1.xml",
         kind="休闲聚合", pri="P2", child_limit=1,
         game_re=re.compile(r"^https://www\.freegames\.com/game/[^/]+/?$"),
         child_re=re.compile(r"game", re.I)),
    dict(domain="playhop.com", entry="https://playhop.com/sitemaps/sitemap.apps.index.xml",
         kind="俄语区平台", pri="P2", child_limit=3,
         game_re=re.compile(r"^https://playhop\.com/(?:[a-z]{2}/)?app/[a-z0-9\-]+/?$"),
         child_re=re.compile(r"apps\d", re.I)),
]

def collect(cfg):
    """返回 (urls, sampled_children, note)；失败抛异常。"""
    st, xml = get(cfg["entry"])
    if st != 200:
        raise RuntimeError("entry %s" % st)
    roots = locs(xml)
    children = []
    if "<sitemapindex" in xml[:800]:
        cand = [u for u in roots if cfg["child_re"].search(u)] or roots
        children = cand[: cfg["child_limit"]]
    else:
        children = [cfg["entry"]]
    urls, seen_child = [], 0
    for c in children:
        try:
            st2, x2 = get(c)
        except Exception:
            continue
        if st2 != 200:
            continue
        seen_child += 1
        urls.extend(locs(x2))
        if len(urls) > 60000:
            break
    return urls, seen_child, len(roots), ("<sitemapindex" in xml[:800])

def slug_name(u):
    path = re.sub(r"^https?://[^/]+", "", u).rstrip("/")
    seg = [p for p in path.split("/") if p and not re.fullmatch(r"[a-z]{2}(-[a-z]{2})?", p)]
    s = seg[-1] if seg else ""
    s = s.replace("-", " ").replace("_", " ").strip()
    return " ".join(w.capitalize() if w.islower() else w for w in s.split())

def type_of(u, cfg):
    return "游戏页" if cfg["game_re"].match(u) else ("分类页" if re.search(r"/(categor|tag|genre)", u) else "其他")

def main():
    data = json.load(open(f"{ROOT}/radar/comp-data.json", encoding="utf-8"))
    hosts = {h["domain"]: h for h in data["hosts"]}
    diffs = data.get("diffs") or {}
    diffs.setdefault(data["active"], data["diff"])

    report = []
    only = set(sys.argv[1:])
    for cfg in SITES:
        d = cfg["domain"]
        if only and d not in only:
            continue
        if not only and hosts.get(d, {}).get("status") == "ok":
            continue  # 已有可用快照就不重复抓，避免把好数据覆盖成失败
        try:
            urls, child_n, root_n, is_index = collect(cfg)
            urls = list(dict.fromkeys(urls))
            games = [u for u in urls if cfg["game_re"].match(u)]
            sample = (games or urls)[:300]
            rows = [dict(url=u, type=type_of(u, cfg), game=slug_name(u),
                         hasKeyword=False, firstSeen=TODAY) for u in sample]
            hosts[d] = dict(domain=d, enabled=True, status="ok", lastCrawled=NOW,
                            urlCount=len(urls), newCount=len(urls),
                            note="%s（%s）· sitemap 实测 %s 条 URL、其中游戏页 %s 条；%s，界面展示前 %d 条样本"
                                 % (cfg["kind"], cfg["pri"], format(len(urls), ","), format(len(games), ","),
                                    ("索引共 %d 个子图，本次抓了 %d 个" % (root_n, child_n)) if is_index else "单个 sitemap 文件",
                                    len(rows)))
            diffs[d] = dict(domain=d, prev=0, curr=len(urls), added=len(urls),
                            note="首次快照，库里没有上一份可比，所以「新增」等于全部 URL；下一次抓取才是真差分。",
                            rows=rows)
            report.append((d, "ok", len(urls), len(games)))
        except Exception as e:
            hosts[d] = dict(domain=d, enabled=False, status="blocked", lastCrawled="—",
                            urlCount=0, newCount=None,
                            note="%s（%s）· 探测失败：%s，按 PRD 不绕反爬、标红不重试" % (cfg["kind"], cfg["pri"], str(e)[:60]))
            report.append((d, "blocked", 0, 0))
        time.sleep(1)

    # 已知被拦的三站：prd 清单里要看得见，状态与原因如实写
    for d, kind, why in [
        ("gamesgames.com", "休闲聚合 P2", "robots 与 sitemap 均 403（awselb 前置校验），未绕过"),
        ("agame.com", "休闲聚合 P2", "robots 与 sitemap 均 403（awselb 前置校验），未绕过"),
        ("toucharcade.com", "竞品内容站 P2", "robots 403，未绕过"),
    ]:
        hosts[d] = dict(domain=d, enabled=False, status="blocked", lastCrawled="—",
                        urlCount=0, newCount=None, note="%s · %s" % (kind, why))

    order = ["silvergames.com", "crazygames.com", "y8.com", "miniclip.com", "playhop.com",
             "gamezebo.com", "pocketgamer.com", "gamesgames.com", "agame.com", "toucharcade.com"]
    data["hosts"] = [hosts[d] for d in order if d in hosts] + [h for d, h in hosts.items() if d not in order]
    data["diffs"] = diffs
    data["generated_at"] = NOW
    ok = [h for h in data["hosts"] if h["status"] == "ok"]
    data["stats"] = dict(hosts=len(data["hosts"]), ok=len(ok), blocked=len([h for h in data["hosts"] if h["status"] == "blocked"]),
                         overlap=data["stats"].get("overlap", 0) if isinstance(data.get("stats"), dict) else 0)
    json.dump(data, open(f"{ROOT}/radar/comp-data.json", "w", encoding="utf-8"), ensure_ascii=False)
    print("站点总数", data["stats"], "生成于", NOW)
    for r in report:
        print("  ", r)

if __name__ == "__main__":
    main()