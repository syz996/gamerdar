# -*- coding: utf-8 -*-
"""硬规则：上架超过 30 天的游戏不进词库。采集后先跑这一步。"""
import json, pathlib, sys

MAX_DAYS = 30
sig = json.loads(pathlib.Path('radar/signal-data.json').read_text(encoding='utf-8'))
cards = [c for c in sig['cards'] if c.get('type') == 'game']
keep, drop = [], []
for c in cards:
    age = c.get('daysAgo')
    if age is None:
        # 没有上架时间的，按待核验处理，不直接放行
        drop.append({**c, 'reason': 'no_publish_date'})
    elif age > MAX_DAYS:
        drop.append({**c, 'reason': f'{age} days > {MAX_DAYS}'})
    else:
        keep.append({**c, 'ageDays': age})

out = {'max_days': MAX_DAYS, 'kept': [{'name': c['name'], 'ageDays': c['ageDays'], 'url': c['url'],
                                       'publishedDate': c.get('publishedDate'), 'listedOn': c.get('listedOn')} for c in keep],
       'dropped': [{'name': c['name'], 'reason': c['reason']} for c in drop]}
pathlib.Path('gamerdar/data/age-filter.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print(f'kept {len(keep)} / dropped {len(drop)}  (rule: <= {MAX_DAYS} days)')
for c in keep: print('  keep', c['ageDays'], 'd', c['name'][:40])
for c in drop: print('  drop', c['reason'], c['name'][:40])
