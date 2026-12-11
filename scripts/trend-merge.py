# -*- coding: utf-8 -*-
"""把 Google Trends 实测结果并入词库（真实抓取，非造）。"""
import json, pathlib, datetime, re

raw = json.load(open('/tmp/trend_raw.json'))
kwp = pathlib.Path('radar/kw-data.json')
d = json.loads(kwp.read_text(encoding='utf-8'))

def dt(t):
    return datetime.datetime.utcfromtimestamp(int(t)).strftime('%Y-%m-%d') if t else None

# 人工判定：这些裸词在 Trends 上有量，但 top 关联查询指向别的实体
GENERIC = {
    'Corvus': '泛词：关联 corvus corax（乌鸦学名）、corvus belli（兵棋公司），不是这款游戏',
    'Shrink Big': '泛词：关联 the big shrink（动画片），不是这款游戏',
    'WET CLAY': '泛词：关联 wet clay cafe、wet clay soil（陶艺/土壤），不是这款游戏',
    'Star in the Shadows': '泛词：关联 Star Wars、What We Do in the Shadows 剧集，不是这款游戏',
    'Hair Trouble': '泛词：关联 The Sims 发型、hair comes trouble',
    'GSharp': '泛词：关联编程语言/乐理，不是这款游戏',
    'Deep Shift': '该词有稳定量，但无游戏相关关联查询，来源不明',
}

out = {'fetched_at': '2026-12-11 17:40', 'source': 'Google Trends /trends/api（Aha 浏览器直连，实测）',
       'window': 'today 5-y', 'geo': 'worldwide', 'items': raw}
pathlib.Path('radar/trend-data.json').write_text(json.dumps(out, ensure_ascii=False), encoding='utf-8')

for it in d['items']:
    k = it['keyword']; t = raw.get(k) or {}
    n, nz, l12 = t.get('n') or 0, t.get('nz') or 0, t.get('l12')
    if n == 0:
        verdict, label = 'no_data', '谷歌趋势：无此词记录'
    elif nz <= 4 and (l12 or 0) == 0:
        verdict, label = 'noise', f'谷歌趋势：仅 {nz} 个点，等同无搜索'
    elif k in GENERIC:
        verdict, label = 'generic', '谷歌趋势：有量但属泛词'
    elif it['source'] == 'sitemap':
        verdict, label = 'established', '谷歌趋势：成熟老词'
    else:
        verdict, label = 'active', f'谷歌趋势：近 12 周 {l12}/100'
    it['trend'] = {'verdict': verdict, 'label': label, 'n': n, 'nz': nz,
                   'max': t.get('max'), 'first_nz': dt(t.get('first_nz')),
                   'l12': l12, 'l52': t.get('l52'), 'last': t.get('last'),
                   'related_top': t.get('top') or [], 'related_rising': t.get('rising') or [],
                   'note': GENERIC.get(k, '')}
    ev = [e for e in it['evidence'] if e['kind'] != '谷歌趋势']
    ev.append({'kind': '谷歌趋势', 'value': label, 'confidence': '实测',
               'url': 'https://trends.google.com/trends/explore?q=' + k.replace(' ', '+'),
               'captured_at': '2026-12-11T17:40:00+08:00',
               'note': ('5 年全球周度序列：有量点 %d/%d，首现 %s，近 12 周 %s' % (nz, n, dt(t.get('first_nz')), l12))
                       + ('；关联查询：' + '、'.join((t.get('top') or [])[:3]) if t.get('top') else '')})
    it['evidence'] = ev
    it['status'] = '已核验' if verdict in ('no_data','noise','generic','established','active') else it['status']
    it['trendLabel'] = label

stat = {}
for it in d['items']:
    stat[it['trend']['verdict']] = stat.get(it['trend']['verdict'], 0) + 1
d['stats']['trend'] = stat
kwp.write_text(json.dumps(d, ensure_ascii=False), encoding='utf-8')
print(stat)

# 写入 keywords.html
p = pathlib.Path('publish-app/keywords.html'); s = p.read_text(encoding='utf-8')
s = re.sub(r'(<script id="kw-data"[^>]*>)[\s\S]*?(</script>)',
           lambda m: m.group(1) + json.dumps(d, ensure_ascii=False) + m.group(2), s, count=1)
s = s.replace("esc(k.source)+' 新游榜'", "esc(k.source)+' · '+esc(k.trendLabel||'待核验')")
p.write_text(s, encoding='utf-8')

# 写入 board.html
b = pathlib.Path('publish-app/board.html'); t2 = b.read_text(encoding='utf-8')
def repl(m):
    dd = json.loads(m.group(2)); dd['items'] = d['items']; dd['generated_at'] = '2026-12-11 17:40'
    return m.group(1) + json.dumps(dd, ensure_ascii=False) + m.group(3)
t2 = re.sub(r'(<script id="board-data"[^>]*>)([\s\S]*?)(</script>)', repl, t2, count=1)
b.write_text(t2, encoding='utf-8')
print('pages updated')
