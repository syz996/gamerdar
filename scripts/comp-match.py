#!/usr/bin/env python3
"""把 22 条新游与竞品 sitemap 副本做名称比对。
输入 radar/comp-data.json（7 站 rows，silvergames 全量 2187，其余为 300 条样本）
输出 gamerdar/data/comp-match.json
"""
import json, re, unicodedata, collections, pathlib, os

ROOT = pathlib.Path(__file__).resolve().parent.parent   # 仓库根
comp = json.load(open(f'{ROOT}/radar/comp-data.json'))
kw   = json.load(open(f'{ROOT}/radar/kw-data.json'))

def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = s.encode('ascii', 'ignore').decode()
    s = s.lower()
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()

def slug(s):
    return norm(s).replace(' ', '-')

def candidates(name):
    """游戏名 -> 可能的 URL 段 / 页面标题候选"""
    out = set()
    full = norm(name)
    if full:
        out.add(full)
    # 冒号前、括号前的主名
    head = re.split(r'[:(]', name)[0]
    if norm(head):
        out.add(norm(head))
    # 去掉 ! ? 等后的整串已由 norm 处理
    return {c for c in out if c}

# 预处理竞品 URL
idx = collections.defaultdict(list)   # normalized segment -> [(domain,url,game)]
counts = {}
for dom, d in comp['diffs'].items():
    counts[dom] = {'rows': len(d['rows']), 'total': d.get('curr', len(d['rows']))}
    for r in d['rows']:
        u = r.get('url') or ''
        seg = u.rstrip('/').split('/')[-1]
        seg = re.sub(r'\.(html?|php|aspx?)$', '', seg)
        key = norm(seg)
        if key:
            idx[key].append((dom, u, r.get('game') or seg))
        gk = norm(r.get('game') or '')
        if gk and gk != key:
            idx[gk].append((dom, u, r.get('game') or seg))

items = kw['items'] if isinstance(kw, dict) else kw
res = []
hits = 0
for it in items:
    name = it['game']
    cands = candidates(name)
    found = {}
    for c in cands:
        for dom, u, g in idx.get(c, []):
            found.setdefault(dom, []).append({'url': u, 'game': g, 'via': c})
    # 主名歧义标记：候选里有 <=6 字符且命中
    short = any(len(c) <= 6 for c in cands)
    entry = {
        'keyword': it['keyword'],
        'candidates': sorted(cands),
        'domains': {d: v for d, v in sorted(found.items())},
        'pages': sum(len(v) for v in found.values()),
        'hasPage': bool(found),
        'short_name': short,
    }
    if found:
        hits += 1
    res.append(entry)

out = {
    'generated_at': '2026-12-11 18:40',
    'source': 'radar/comp-data.json（本地 sitemap 副本）',
    'coverage': counts,
    'coverage_note': '仅 silvergames.com 为全量 2187 条，其余 6 站只存了 300 条样本，因此“未见专页”只代表在这批已抓 URL 里没有，不等于全站没有。',
    'summary': {'games': len(res), 'with_page': hits, 'without_page': len(res) - hits},
    'items': res,
}
os.makedirs(f'{ROOT}/data', exist_ok=True)
json.dump(out, open(f'{ROOT}/data/comp-match.json', 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out['summary'], ensure_ascii=False))
print(json.dumps(counts, ensure_ascii=False))
for e in res:
    if e['hasPage']:
        print('HIT', e['keyword'], '->', {d: len(v) for d, v in e['domains'].items()}, 'short' if e['short_name'] else '')
