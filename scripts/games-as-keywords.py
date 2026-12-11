# -*- coding: utf-8 -*-
"""把词库从「游戏名 × 9 种模板」改成「词 = 游戏名」：38 条，一游戏一词，不加工。"""
import json, re, pathlib, hashlib

src = json.load(open('radar/kw-data.json'))
games, order = {}, []
for it in src['items']:
    g = it['game']
    if g in games: continue
    ev = it.get('evidence') or []
    up = [e for e in ev if e.get('kind') == '上游信号']
    comp = [e for e in ev if e.get('kind') == '竞品覆盖']
    games[g] = {
        "id": hashlib.md5(('game/'+g).encode()).hexdigest()[:8] + '-0000-4000-8000-000000000000',
        "keyword": g, "game": g,
        "intent": "待判断", "form": "待判断",
        "source": it['source'], "status": "待核验",
        "statusWhy": "词就是游戏名本身，没有加任何模板后缀；需求强度与竞争程度待 Google Trends 与 SERP 核验后再算。",
        "freshnessDays": it.get('freshnessDays', 0),
        "parts": {"demand": None, "gap": None, "fresh": None, "feas": None},
        "evidence": [{"kind": "上游信号", "value": (up[0]['value'] if up else ''), "confidence": "实测",
                      "url": (up[0]['url'] if up else ''), "captured_at": "2026-12-11T13:55:00+08:00",
                      "note": "itch 榜单实测上榜记录，证明它是刚上架的新游戏"}] +
                    ([{"kind": "竞品覆盖", "value": comp[0]['value'], "confidence": "实测",
                       "url": comp[0].get('url',''), "captured_at": "2026-12-11T13:55:00+08:00",
                       "note": "竞品 sitemap 里是否已有这款游戏的页面"}] if comp else []),
        "competitor": {"domain": "", "hasPage": False, "note": "待核验"},
        "total": None, "coverage": "—",
        "missing": ["需求", "缺口"], "project": None,
        "serp": None, "trend": None,
    }
    order.append(g)

out = {"generated_at": "2026-12-11 17:20", "weights": src.get('weights'),
       "stats": {"total": len(order), "candidate": 0, "watch": len(order), "intents": {},
                 "scored": 0, "competitorCovered": 0},
       "mode": "games_as_keywords",
       "items": [games[g] for g in order]}
pathlib.Path('radar/kw-data.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')
print('games', len(order))

# ---- 写入 keywords.html ----
p = pathlib.Path('publish-app/keywords.html')
s = p.read_text(encoding='utf-8')
s = re.sub(r'(<script id="kw-data"[^>]*>)[\s\S]*?(</script>)',
           lambda m: m.group(1) + json.dumps(out, ensure_ascii=False) + m.group(2), s, count=1)

# 分数判空
s = s.replace("Math.max(3,k.total)+'%'", "(k.total?Math.max(3,k.total):0)+'%'")
s = s.replace("'<span class=\"snum\"><b>'+k.total+'</b>", "'<span class=\"snum\"><b>'+(k.total==null?'—':k.total)+'</b>")
s = s.replace("(a.total - b.total) * S.dir", "((a.total||0) - (b.total||0)) * S.dir")

# 顶部说明替换
s = re.sub(r'<div class="notice">[\s\S]*?</div>',
 '<div class="notice"><b>词就是游戏名。</b>表里 38 条全部是 itch 新游榜与竞品 sitemap 里抓到的游戏原名，'
 '没有加 what is / wiki / unblocked 之类的模板后缀。需求强度与竞争程度要等 Google Trends 与前两页 SERP 核验后再算，'
 '所以分数列现在是「—」，不是 0。</div>', s, count=1)

# 隐藏意图筛选
s = s.replace('</head>', '<style id="gr-gameskw">#intentchips,.filters .flabel:has(+ #intentchips),'
              '.filters .divider:has(+ .flabel + #intentchips){display:none!important}</style></head>', 1)
p.write_text(s, encoding='utf-8')
print('keywords ok', len(s)//1024, 'KB')

# ---- 同步 board.html 内联 ----
b = pathlib.Path('publish-app/board.html')
t = b.read_text(encoding='utf-8')
def fix(m):
    try:
        d = json.loads(m.group(1))
        d['items'] = out['items']
        d['generated_at'] = out['generated_at']
        return m.group(0).replace(m.group(1), json.dumps(d, ensure_ascii=False))
    except Exception as e:
        print('board skip', e); return m.group(0)
t = re.sub(r'(<script id="board-data"[^>]*>)([\s\S]*?)(</script>)',
           lambda m: m.group(1) + json.dumps({**json.loads(m.group(2)), 'items': out['items'],
                                              'generated_at': out['generated_at']}, ensure_ascii=False) + m.group(3),
           t, count=1)
b.write_text(t, encoding='utf-8')
print('board ok')
