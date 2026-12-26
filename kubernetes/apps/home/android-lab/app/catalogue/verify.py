import csv
import json
from pathlib import Path

root=Path(__file__).resolve().parent
def load(name):
    return json.loads((root/name).read_text(encoding="utf-8-sig"))

def rows(name):
    with (root/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f))

def ids(items):
    packages=[r['id'] for r in items]
    assert len(packages)==len(set(packages))
    return packages

source=load('metadata.json')['sources']
master=load('master.json')['apps']
assert ids(master)==ids(rows('master'))
for name,key,rank in [('02-us-apps-200','APPLICATION','app_rank'),('04-us-games-200','GAME','game_rank')]:
    items=rows(name)
    assert ids(items)==[x[0] for x in source['us-'+key]]
    assert [int(x[rank]) for x in items]==list(range(1,201))
    assert all(x['price']=='Free' for x in items)
extra=rows('03-expansion-300')
assert len(extra)==300 and all(not x['app_rank'] and x['category_rank'] for x in extra)
mixed=ids(rows('03-us-apps-500-mixed'))
assert len(mixed)==500 and mixed==ids(rows('02-us-apps-200'))+ids(extra)
assert set(mixed).isdisjoint(ids(rows('04-us-games-200')))
assert {r['id'] for r in master if r['approved']}==set(ids(load('../apps.json')))
for r in master:
    if r['evidence']:
        report=load(r['evidence'])
        assert report['package']==r['id'] and str(report['version_code'])==r['version']
assert set(ids(rows('00-first-review')))<=set(ids(rows('01-essentials')))
assert '/*DATA*/' not in (root/'index.html').read_text('utf8')
print('Verified chart order, free flags, unique IDs, approvals and evidence links.')
