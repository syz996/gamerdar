# -*- coding: utf-8 -*-
"""把概览 / 游戏档案 / 设置 三个旧口径页面同步成「22 个新游戏」口径。"""
import json, pathlib, re
from collections import Counter

kw = json.loads(pathlib.Path('radar/kw-data.json').read_text(encoding='utf-8'))
items = kw['items']
GENERIC = {'Corvus','Shrink Big','WET CLAY','Star in the Shadows','Hair Trouble','GSharp','Deep Shift'}

# 1) 重算趋势分布
dist = Counter()
for it in items:
    t = it.get('trend') or {}
    n, nz, l12 = t.get('n') or 0, t.get('nz') or 0, t.get('l12') or 0
    v = 'no_data' if n == 0 else ('noise' if (nz <= 4 and l12 == 0) else ('generic' if it['keyword'] in GENERIC else 'active'))
    t['verdict'] = v
    dist[v] += 1
kw['stats']['trend'] = dict(dist)
pathlib.Path('radar/kw-data.json').write_text(json.dumps(kw, ensure_ascii=False), encoding='utf-8')

# 2) 概览
p = pathlib.Path('publish-app/index.html'); s = p.read_text(encoding='utf-8')
m = re.search(r'(<script id="ov-data" type="application/json">)([\s\S]*?)(</script>)', s)
ov = json.loads(m.group(2))

rank = sorted(items, key=lambda x: -(x.get('trend', {}).get('l12') or 0))
top = rank[:5]
ov['items'] = items
ov['top5'] = [{'i': items.index(x), 'keyword': x['keyword'],
               'game': '上架 %s 天 · 近12周 %s/100' % (x.get('ageDays'), (x.get('trend') or {}).get('l12')),
               'total': None, 'ev': len(x.get('evidence') or [])} for x in top]
ov['top5_meta'] = '按谷歌趋势近 12 周数值排序取前 5；机会分要等需求与缺口核验后才算，现在不填 0，显示「—」'
ov['cards']['candidates'] = len(items)
ov['cards']['candidates_note'] = '22 个新游戏，每个都有上游信号 + 竞品覆盖两条证据'
ov['cards']['signals'] = 22
ov['cards']['signals_note'] = '24 小时内 · 22 款新游（上架均 ≤2 天）'
ov['cards']['hi'] = None
ov['cards']['hi_note'] = '机会分未计算：需求与缺口两项还没有真数据'
ov['trend_note'] = '采集从 12-11 13:55 开始，前 6 天没有采集记录，所以留空：不补 0、不补估算。第 2 天起这条线才有对比意义。'
s = s[:m.start(2)] + json.dumps(ov, ensure_ascii=False) + s[m.end(2):]
s = s.replace("'<span class=\"sc\">'+t.total+'</span>'", "'<span class=\"sc\">'+(t.total==null?'—':t.total)+'</span>'")
p.write_text(s, encoding='utf-8')

# 3) 游戏档案：只留新游戏
g = pathlib.Path('publish-app/games.html'); gs = g.read_text(encoding='utf-8')
mg = re.search(r'(<script id="games-data" type="application/json">)([\s\S]*?)(</script>)', gs)
gd = json.loads(mg.group(2))
names = {x['keyword'] for x in items}
gd['games'] = [x for x in gd['games'] if x.get('name') in names]
gd['items'] = [x for x in gd['items'] if x.get('game') in names or x.get('keyword') in names]
gs = gs[:mg.start(2)] + json.dumps(gd, ensure_ascii=False) + gs[mg.end(2):]
g.write_text(gs, encoding='utf-8')
print('games', len(gd['games']), 'items', len(gd['items']))

# 4) 设置页样本
st = pathlib.Path('publish-app/settings.html'); ss = st.read_text(encoding='utf-8')
ms = re.search(r'(<script id="set-data" type="application/json">)([\s\S]*?)(</script>)', ss)
sd = json.loads(ms.group(2))
sd['samples'] = [{'keyword': x['keyword'], 'total': None,
                  'parts': x.get('parts'), 'note': x.get('trendLabel')} for x in items[:3]]
ss = ss[:ms.start(2)] + json.dumps(sd, ensure_ascii=False) + ss[ms.end(2):]
st.write_text(ss, encoding='utf-8')
print('trend dist', dict(dist))
