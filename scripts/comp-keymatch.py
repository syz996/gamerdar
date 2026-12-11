#!/usr/bin/env python3
"""给竞品 URL 打真实的「是否已生成词」标记。
把 rows[].hasKeyword 从写死的 False 换成「这条 URL 反推的游戏名是否已在词库」。
输出写回 radar/comp-data.json 与 publish-app/competitor.html 内嵌 JSON。
"""
import json, re, unicodedata, pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent   # 仓库根
COMP = ROOT / 'radar/comp-data.json'
PAGE = ROOT / 'competitor.html'


def norm(s):
    s = unicodedata.normalize('NFKD', s or '')
    s = s.encode('ascii', 'ignore').decode().lower()
    s = re.sub(r'[^a-z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


kw = json.loads((ROOT / 'radar/kw-data.json').read_text(encoding='utf-8'))
items = kw['items'] if isinstance(kw, dict) else kw

# 词库索引：归一化名 -> 原词
index = {}
for it in items:
    name = it['game']
    for cand in {norm(name), norm(re.split(r'[:(]', name)[0])}:
        if cand:
            index.setdefault(cand, it['keyword'])

comp = json.loads(COMP.read_text(encoding='utf-8'))
hit_rows = 0
hit_games = set()
for dom, d in comp.get('diffs', {}).items():
    for r in d['rows']:
        seg = (r.get('url') or '').rstrip('/').split('/')[-1]
        seg = re.sub(r'\.(html?|php|aspx?)$', '', seg)
        keys = {norm(seg), norm(r.get('game') or '')}
        keys.discard('')
        hit = next((index[k] for k in keys if k in index), None)
        r['hasKeyword'] = bool(hit)
        r['keywordHit'] = hit or ''
        if hit:
            hit_rows += 1
            hit_games.add(hit)

# 同步 hosts 里的提示，避免和真实命中数冲突
for h in comp.get('hosts', []):
    if h.get('domain') in comp.get('diffs', {}):
        h['matched'] = sum(1 for r in comp['diffs'][h['domain']]['rows'] if r.get('hasKeyword') is True)

COMP.write_text(json.dumps(comp, ensure_ascii=False), encoding='utf-8')

# 回写页面内嵌 JSON
page = PAGE.read_text(encoding='utf-8')
m = re.search(r'(<script id="comp-data" type="application/json">)([\s\S]*?)(</script>)', page)
if not m:
    raise SystemExit('page json block not found')
page = page[:m.start(2)] + json.dumps(comp, ensure_ascii=False) + page[m.end(2):]
PAGE.write_text(page, encoding='utf-8')

print('rows', sum(len(d['rows']) for d in comp.get('diffs', {}).values()),
      'hit_rows', hit_rows, 'hit_games', len(hit_games), sorted(hit_games))