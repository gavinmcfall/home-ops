"""One operator-started pass over a fixed catalogue. No background enrolment."""
import json, subprocess, time
from pathlib import Path
import operations as ops

def begin(db,apps,approved):
    with db:
        db.execute('BEGIN IMMEDIATE')
        if ops.setting(db,'campaign') or db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','awaiting scan')").fetchone():
            raise ValueError('Already started or jobs active')
        db.execute("""CREATE TABLE campaign(
            package TEXT PRIMARY KEY, title TEXT, publisher TEXT, phase INTEGER,
            outcome TEXT, proof TEXT DEFAULT '', job INTEGER UNIQUE, updated DEFAULT CURRENT_TIMESTAMP)""")
        known=set(approved)|{r[0] for r in db.execute('SELECT package FROM jobs')}
        for a in apps:
            if a['id'] in known or a['checked'] or a['approved']:
                continue
            db.execute('INSERT INTO campaign(package,title,publisher,phase,outcome) VALUES (?,?,?,?,?)',
                       (a['id'],a['title'],a['publisher'],a['phase'],'Pending' if a['price']=='Free' else 'Paid or unverified'))
        ops.put(db,'campaign','Running')
        ops.audit(db,'Start fixed catalogue run','-','operator')

def summary(db):
    mode=ops.setting(db,'campaign')
    if not mode:
        return None
    counts=dict(db.execute('SELECT outcome,count(*) FROM campaign GROUP BY outcome'))
    return dict(mode=mode,total=sum(counts.values()),counts=counts,retry=int(ops.setting(db,'retry_at','0')),
                upcoming=[r[0] for r in db.execute("SELECT package FROM campaign WHERE outcome='Pending' ORDER BY rowid LIMIT 5")],
                recent=db.execute("""SELECT package,outcome FROM campaign WHERE outcome NOT IN
                    ('Pending','Active','Paid or unverified') ORDER BY updated DESC,rowid DESC LIMIT 5""").fetchall(),
                review=dict(db.execute("SELECT package,outcome FROM campaign WHERE outcome NOT IN ('Pending','Active','Archived')")),
                current=db.execute("SELECT package FROM campaign WHERE outcome='Active'").fetchone())

def mark(db,job,label):
    if ops.setting(db,'campaign'):
        return db.execute("UPDATE campaign SET outcome=?,updated=CURRENT_TIMESTAMP WHERE job=? AND outcome='Active'",(label,job)).rowcount
    return 0

def lookup(app):
    try:
        result=subprocess.run(['python3',str(Path(__file__).with_name('publisher.py'))],input=json.dumps(app),
                              text=True,capture_output=True,check=True,timeout=45)
        return json.loads(result.stdout)
    except (subprocess.SubprocessError,ValueError):
        return 'Play lookup interrupted',''

def advance(db,state,enqueue):
    if ops.setting(db,'campaign')!='Running' or ops.setting(db,'pause') or int(ops.setting(db,'retry_at','0'))>time.time():
        return
    if db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','awaiting scan')").fetchone():
        return
    if db.execute("SELECT 1 FROM campaign WHERE outcome='Active'").fetchone():
        with db:
            db.execute("""UPDATE campaign SET outcome='Review interrupted job',updated=CURRENT_TIMESTAMP WHERE outcome='Active'""")
            ops.put(db,'pause','Review interrupted catalogue job before resuming.')
        return
    row=db.execute("SELECT package,title,publisher FROM campaign WHERE outcome='Pending' ORDER BY rowid LIMIT 1").fetchone()
    if not row:
        with db:
            ops.put(db,'campaign','Finished')
            ops.audit(db,'Catalogue run finished','-')
        return
    pkg,title,publisher=row
    apps=json.loads((state/'catalogue/master.json').read_text())['apps']
    app=next((a for a in apps if a['id']==pkg),None)
    if not app or app['checked'] or app['price']!='Free' or (app['title'],app['publisher'])!=(title,publisher):
        reason,proof='Catalogue changed',''
    else:
        reason,proof=lookup(app)
    with db:
        db.execute('BEGIN IMMEDIATE')
        if ops.setting(db,'pause') or db.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','awaiting scan')").fetchone():
            return
        if reason=='Play lookup interrupted':
            ops.put(db,'retry_at',int(time.time())+900)
            ops.audit(db,'Play lookup delayed 15 minutes',pkg)
            return
        if db.execute('SELECT 1 FROM approvals WHERE package=? UNION SELECT 1 FROM jobs WHERE package=? UNION SELECT 1 FROM events WHERE package=? AND action IN (\'cancel\',\'revoke\')',(pkg,pkg,pkg)).fetchone():
            reason='Handled separately'
        job=None
        if reason=='Verified' and proof:
            db.execute('INSERT INTO approvals VALUES (?,?,?)',row)
            ops.audit(db,'approve',pkg,'catalogue')
            job=enqueue(db,pkg)
            ops.audit(db,'install',pkg,'catalogue')
            reason='Active'
        else:
            ops.audit(db,reason,pkg,'catalogue')
        db.execute("UPDATE campaign SET outcome=?,proof=?,job=?,updated=CURRENT_TIMESTAMP WHERE package=?",
                   (reason,proof,job,pkg))
