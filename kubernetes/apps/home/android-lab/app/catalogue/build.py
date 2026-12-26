"""Rebuild the review catalogue from the dated metadata and local scan evidence."""
import csv, json, re
from pathlib import Path
from collections import Counter
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
def read(f):
    return json.loads(f.read_text(encoding='utf-8-sig'))
def write(f,s):
    (HERE/f).write_text(s,encoding='utf-8')
data=read(HERE/'metadata.json')
sources=data['sources']
def chart(name):
    return sources['us-'+name]
def match(pattern,s):
    return re.search(pattern,s,re.I)
apps=chart('APPLICATION')
games=chart('GAME')
gameids={r[0] for r in games}
appids={r[0] for r in apps}
assert len(apps)==len(appids)==200 and len(games)==len(gameids)==200 and not appids&gameids
assert all(r[3] is True for r in apps+games)
master={}
def add(row,cat,source,region='US',essential=False,**attrs):
    pkg,title,pub,free=row
    assert pkg and title and pub, row
    if pkg in gameids and cat!='Games':return
    rec=master.setdefault(pkg,dict(id=pkg,title=title,publisher=pub,price='Free' if free else ('Paid' if free is False else 'Check listing'),category=cat,market=[],source=[],essential=False,
        app_rank=None,game_rank=None,extension=None,chart_category='',category_rank=None,
        play='https://play.google.com/store/apps/details?id='+quote(pkg)+'&gl='+region.upper()+'&hl=en'))
    if region not in rec['market']:rec['market'].append(region)
    if source not in rec['source']:rec['source'].append(source)
    rec.update(attrs)
    if source.startswith('US ') and 'search' not in source and free is True:
        rec.update(price='Free',title=title,publisher=pub,
                   play='https://play.google.com/store/apps/details?id='+quote(pkg)+'&gl=US&hl=en')
    rec['essential'] |= essential
    return rec

# Keep security tools separate from generic Play searches which mix unrelated results.
for key,rows in sorted(sources.items()):
    if not key.startswith(('auth_','vault_','bank_','essential_')): continue
    group,query=key.split('_',1)
    for rank,row in enumerate(rows,1):
        pkg,title,pub,free=row
        combined=title+' '+pub
        if match(r'events?\b|alumni|simulator|robbery|conference|game\b|tickets?\b|old icon set|practice test|live well at citi|citi workplace|tesla force|tesla vs|netflix (playground|puzzled|stories)|find your perfect',title):continue
        cat=''
        if group in ('auth','vault'):
            if match(r'authenticat|authentifiz|\b2fa\b|totp|oneauth|onetime password|\bMFA\b|yubikey|yubico|fortitoken|mobilepass|vip access|pingid|okta verify|duo mobile|freeotp|ente auth|xero verify|ibm security verify|soft token|mobile token|secure token|otp token|secureauth|securid|entrust identity|digipass|authpoint|protectimus|safenet|openotp|sophos intercept x|passwordless|otpkey|token2|rsa token',title):
                cat='Authentication & 2FA'
            elif match(r'password|passkey|keepass|safeincloud|passbolt|zoho vault|keyguard|msecure|keypass|dashlane|lastpass|roboform|passlocket|passwarden|proton pass|keeper vault|bitwarden|sticky pass|passwall|1password|true key|passpack',title) and not match('donate|generator only|password recovery|password reset',title):
                cat='Password managers & passkeys'
        elif group=='bank':
            if match(r'credit union|creditunion|\b\w*FCU\b|\bCU\b|cu mobile|BECU|PenFed|DCU Digital|Patelco|Alliant Credit',combined):
                cat='Credit unions'
            elif match(r'bank|bancorp|bancshares|chase mobile|^Citi |^Amex$|^USAA Mobile|capital one mobile|wells fargo|^BMO |^Discover Mobile|^PNC Mobile|^truist mobile|^Marcus by Goldman|synchrony|^chime |navy federal|^Frost |^KeyBank|^ally:|^m&t |^first horizon|^Comerica|^santander|^SoFi:|^Varo |^Regions |^FNBO|^Huntington |^Arvest |^Synovus|^umpqua',combined) and not match(r'question bank|blood bank|bank exam|food bank|power bank|banking exam|bank simulator|bank statement maker|bank robbery|bank game|bank heist|banker game|Bank of Mom|bank balance check',title):
                cat='Banking & cards'
        elif group=='essential':
            if match(r'^(mychart|followmyhealth|kaiser permanente|unitedhealthcare|aetna|cvs |walgreens|goodrx|epic haiku|anthem|cigna|myhealth|sydney health|healow|teladoc|medicare|myhumana|labcorp|myquest)',title):cat='Health & insurance'
            elif match(r'^(google wallet|samsung wallet|samsung pay|zelle|paypal|venmo|wise:|cash app|revolut|western union|remitly|moneygram|xoom|affirm|klarna|afterpay|fidelity investments|schwab mobile|robinhood|coinbase|webull|kraken|google pay)',title):cat='Payments & investments'
            elif match(r'^(ID\.me|mobile id|global entry|mobile passport|yoti|clear |tsa |mytsa|usps|login\.gov|gov\.uk|irs2go|irs |cbp |la wallet|digital id|arizona mobile id|mycolorado|iowa mobile id|california dmv|georgia dds|new york mobile id|florida smart|oklahoma mobile id|idenfy|persona identity)',title):cat='Identity & public services'
            elif match(r'^(intune company|microsoft (teams|outlook|intune|defender|edge|onedrive|365)|slack|zoom workplace|adp mobile|workday|paycom|ukg |salesforce|google (drive|meet|chat|calendar|docs|photos|messages|voice|one|chrome|fi |family link)|gmail|dropbox|proton (mail|vpn|drive)|signal private|whatsapp|telegram|discord|facebook|instagram|snapchat|tiktok|reddit|messenger|muse from meta|linkedin|my verizon|verizon|t-life|myat&t|at&t|t-mobile|life360|xfinity|google$)',title):cat='Work & communication'
            elif match(r'^(tesla|google maps|uber|lyft|waze|airbnb|southwest airlines|united airlines|fly delta|american airlines|air nz|air new zealand|qantas|lufthansa|booking\.com|expedia|doordash|amazon shopping|walmart|target |ebay|costco|starbucks|mcdonald|instacart|grubhub|transit |mta |citymapper|parkmobile|amtrak|ring |google home|amazon alexa)',title):cat='Travel & everyday services'
            elif match(r'^(youtube|netflix|spotify|hulu|disney\+|amazon kindle|amazon prime video|hbo max|peacock tv|paramount\+|prime video|apple music|apple tv|audible|pandora|twitch|plex:)',title):cat='Media & subscriptions'
        if cat:add(row,cat,'US search · '+query.replace('-',' '),essential=True)

priority=read(HERE/'priority.json')
for key in ('BUSINESS','COMMUNICATION','PRODUCTIVITY','TRAVEL_AND_LOCAL','APPLICATION','MEDICAL','FINANCE'):
    for row in chart(key):
        if row[0] in priority['everyday']:
            add(row,priority['everyday'][row[0]],'Everyday selection',essential=True)

# Deliberately selected finance-market positions, resolved to stable IDs in the snapshot.
for market,ids in data['finance_focus'].items():
    for rank,row in enumerate(sources[market+'-FINANCE'],1):
        if row[0] not in ids:continue
        cat='Banking & cards' if market=='us' else 'International finance'
        if market=='us':
            if rank in [23,30,40,57,64,84,85,94,125,138,144,166,168]:cat='Health & insurance'
            elif rank in [1,15,24,34,134,174]:cat='Identity & public services'
            elif rank not in [3,9,10,18,21,27,32,36,46,50,51,52,58,77,78,93,98,107,117,132,137,162,165,167,171,179,193,194]:cat='Payments & investments'
        add(row,cat,f'{market.upper()} Finance #{rank}',market.upper(),True)

approved={r['id']:r for r in read(ROOT/'apps.json')}
baseline={a['id']:a for a in read(ROOT/'baseline.json')} if (ROOT/'baseline.json').exists() else approved
for pkg,app in baseline.items():
    cat={'com.authy.authy':'Authentication & 2FA','com.anthropic.claude':'Work & communication','org.videolan.vlc':'Media & subscriptions','org.wikipedia':'Reference','gr.nikolasspyr.integritycheck':'Test control'}.get(pkg,'Lab selection')
    add([pkg,app['title'],app['publisher'],None],cat,'Lab selection','Lab',True)

# Rank is assigned only from the primary charts. Additional candidates use category evidence.
cats={}
for key,rows in sources.items():
    if key.startswith('us-') and key not in ['us-APPLICATION','us-GAME']:
        for pos,row in enumerate(rows,1):
            if row[0] in gameids or not row[3]:continue
            candidate=(pos,key[3:],row)
            if row[0] not in cats or candidate<cats[row[0]]:cats[row[0]]=candidate
def titlecase(c):return c.replace('_',' ').title()
for i,row in enumerate(apps,1):
    cat=titlecase(cats[row[0]][1]) if row[0] in cats else 'Applications'
    add(row,cat,f'US Apps #{i}',app_rank=i)
pool=sorted((pos,category,row) for pkg,(pos,category,row) in cats.items() if pkg not in appids)
for n,(pos,category,row) in enumerate(pool[:300],1):
    add(row,titlecase(category),f'US {titlecase(category)} #{pos}',extension=n)
for i,row in enumerate(games,1):
    add(row,'Games',f'US Games #{i}',game_rank=i)
for pkg,rec in master.items():
    if pkg in cats:
        rec['category_rank'],cat,_=cats[pkg]
        rec['chart_category']=titlecase(cat)
    rec['phase']=1 if rec['essential'] else 2 if rec['app_rank'] else 3 if rec['extension'] else 4
    rec['approved']=pkg in approved
    rec['priority']=pkg in priority['first'] or pkg in priority['everyday'] or pkg in baseline
    rec['scan']='Not scanned'
    rec['version']=''
    rec['enforcement']='Unknown'
    rec['evidence']=''
    rec['checked']=''
    rec['market']=' · '.join(rec['market'])
    rec['source']=' | '.join(rec['source'])
for file in (ROOT/'reports').glob('*.json'):
    r=read(file)
    item=master.get(r.get('package'))
    if item and r['scanned_at']>item['checked']:
        item.update(version=r['version_code'],checked=r['scanned_at'],evidence='../reports/'+file.name,
            scan={'integrity_indicators_found':'Markers found','no_static_integrity_indicators':'No DEX markers','incomplete':'Incomplete'}[r['classification']])
records=sorted(master.values(),key=lambda r:(r['phase'],not r['priority'],r['app_rank'] or r['extension'] or r['game_rank'] or 9999,r['category'],r['title'].casefold()))
assert set(priority['first'])<=master.keys()
assert len({r['id'] for r in records if r['app_rank'] or r['extension']})==500
assert len([r for r in records if r['game_rank']])==200
assert all(re.fullmatch(r'[\w.]+',r['id']) for r in records)
views={'master':records,'01-essentials':[r for r in records if r['essential']]}
for name,key in [('02-us-apps-200','app_rank'),('03-expansion-300','extension'),('04-us-games-200','game_rank')]:
    views[name]=sorted((r for r in records if r[key]),key=lambda r:r[key])
views['00-first-review']=[r for r in records if r['priority']]
views['03-us-apps-500-mixed']=views['02-us-apps-200']+views['03-expansion-300']
fields='phase priority title publisher id price category market app_rank extension chart_category category_rank game_rank approved scan version enforcement checked play evidence source'.split()
for name,rows in views.items():
    with (HERE/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f)
        writer.writerow(fields)
        for row in rows:
            writer.writerow(["'"+s if isinstance(s,str) and s.lstrip().startswith(('=','+','-','@')) else s for s in (row[k] for k in fields)])
payload=json.dumps({'captured':data['captured'],'apps':records},ensure_ascii=False,separators=(',',':'))
write('master.json',payload)
if (HERE/'template.html').exists():
    write('index.html',(HERE/'template.html').read_text('utf8').replace('/*DATA*/',payload.replace('<','\\u003c')))
print({k:len(v) for k,v in views.items()})
print(Counter(r['category'] for r in views['01-essentials']))
print(Counter(r['phase'] for r in records))
