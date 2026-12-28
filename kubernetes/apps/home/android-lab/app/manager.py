"""Single worker for the persistent Play Lab install queue and catalogue."""
import gzip, json, os, secrets, shutil, sqlite3, subprocess, sys, tempfile, time
from pathlib import Path
import operations as ops
import evidence
import campaign

state = Path('/state')
lab = Path('/lab')
source = Path('/market')

def seed(name):
    local=(lab if name=='apps.json' else source)/name
    return local if local.exists() else state/'market'/name

def publish():
    market=state/'market'
    (market/'candidates').mkdir(exist_ok=True,parents=True)
    (market/'watch').mkdir(exist_ok=True)
    watch=market/'watch/watch.tmp'
    watch.write_text(json.dumps([a['id'] for a in approved(connect())]))
    watch.replace(market/'watch/watch.json')
    out = state/'catalogue'
    out.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=state) as d:
        root = Path(d)
        (root/'reports').symlink_to(state/'reports')
        shutil.copyfile(seed('apps.json'), root/'baseline.json')
        (root/'apps.json').write_text(json.dumps(approved(connect())))
        work = root/'catalogue'
        work.mkdir()
        for name in ('priority.json','template.html','build.py','verify.py'):
            shutil.copyfile(seed(name), work/name)
        template=work/'template.html'
        template.write_text(template.read_text().replace('/*CONTROLS*/',(source/'controls.js').read_text()))
        (work/'metadata.json').write_bytes(gzip.decompress(seed('metadata.json.gz').read_bytes()))
        for name in ('build.py','verify.py'):
            subprocess.run(['python3',str(work/name)],check=True,timeout=90)
        staged=market/'candidates/latest.json'
        review={}
        if staged.is_file() and not staged.is_symlink() and staged.stat().st_size<2000000:
            try:
                data=json.loads(staged.read_text())
                current=json.loads((work/'metadata.json').read_text())['sources']
                changes={}
                for key in ('APPLICATION','GAME'):
                    prior={a[0] for a in current['us-'+key]}
                    ids={a[0] for a in data['charts'][key] if a[3] is True}
                    if len(ids)!=200:
                        raise ValueError('Unexpected chart size')
                    changes[key]=sorted(ids-prior)
                review=dict(captured=data['captured'],changes=changes,versions=data['versions'])
            except (ValueError,TypeError,KeyError,IndexError):
                print('Invalid staged market snapshot')
        (work/'review.json').write_text(json.dumps(review))
        (work/'review.json').replace(out/'review.json')
        for path in [*work.glob('*.csv'),work/'master.json',work/'index.html']:
            path.replace(out/path.name)

def connect(worker=False):
    db = sqlite3.connect(state/'queue.sqlite',timeout=10)
    if worker:
        db.execute('PRAGMA journal_mode=WAL').fetchone()
    if db.execute('PRAGMA user_version').fetchone()[0]==1:
        return db
    db.execute("""CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY, package TEXT, status TEXT, updated DEFAULT CURRENT_TIMESTAMP)""")
    db.execute("CREATE TABLE IF NOT EXISTS approvals (package TEXT PRIMARY KEY,title TEXT,publisher TEXT)")
    ops.init(db)
    db.execute('PRAGMA user_version=1')
    return db

def approved(db):
    items={a['id']:a for a in json.loads(seed('apps.json').read_text())}
    for pkg,title,publisher in db.execute('SELECT * FROM approvals'):
        items.setdefault(pkg,dict(id=pkg,title=title,publisher=publisher))
    return list(items.values())

def dashboard(db,action,pkg,actor='operator'):
    if action=='history':
        return ops.history(state,pkg)
    if action=='jobs':
        return db.execute('SELECT * FROM jobs ORDER BY id DESC').fetchall()
    if action=='state':
        inventory=state/'discovery.json'
        review=state/'catalogue/review.json'
        return dict(approved=[a['id'] for a in approved(db)],
                    campaign=campaign.summary(db),
                    archived=evidence.archived(state),
                    market=json.loads(review.read_text()) if review.exists() else {},
                    baseline=[a['id'] for a in json.loads(seed('apps.json').read_text())],
                    **ops.telemetry(db),
                    inventory=json.loads(inventory.read_text()) if inventory.exists() else {'apps':[]},
                    jobs=db.execute("SELECT * FROM jobs WHERE status IN ('queued','running','awaiting scan') OR id IN (SELECT id FROM jobs ORDER BY id DESC LIMIT 30) ORDER BY id DESC").fetchall(),
                    revision=(state/'catalogue/index.html').stat().st_mtime_ns//1000000)
    with db:
        db.execute('BEGIN IMMEDIATE')
        if action in ('pause','resume'):
            ops.put(db,'pause','Paused by operator' if action=='pause' else '')
        elif action=='cancel':
            for job, in db.execute("SELECT id FROM jobs WHERE package=? AND status='queued'",(pkg,)).fetchall():
                campaign.mark(db,job,'Cancelled')
            if not db.execute("UPDATE jobs SET status='cancelled',updated=CURRENT_TIMESTAMP WHERE status='queued' AND package=?",(pkg,)).rowcount:
                sys.exit('Queue changed. Refresh and try again.')
        elif action=='revoke':
            if db.execute("SELECT 1 FROM jobs WHERE package=? AND status IN ('queued','running','awaiting scan')",(pkg,)).fetchone():
                sys.exit('Cancel the queued job or wait for it to finish.')
            if not db.execute('DELETE FROM approvals WHERE package=?',(pkg,)).rowcount:
                sys.exit('Only dashboard approvals can be removed here.')
        elif action in ('approve','install'):
            apps=json.loads((state/'catalogue/master.json').read_text())['apps']
            ids=pkg.split(',')
            if len(ids)>5 or len(set(ids))!=len(ids):
                sys.exit('Choose up to five distinct packages.')
            for item in ids:
                app=next((a for a in apps if a['id']==item),None)
                if not app or app['price']!='Free':
                    sys.exit('Only verified free catalogue entries are eligible.')
                if action=='approve':
                    if item in [a['id'] for a in approved(db)]:
                        sys.exit('Already approved.')
                    db.execute('INSERT INTO approvals VALUES (?,?,?)',(item,app['title'],app['publisher']))
                else:
                    queue(db,item)
        else:
            sys.exit('Unknown operation')
        ops.audit(db,action,pkg,actor)
    if action in ('approve','revoke'):
        (state/'refresh').touch()
    return {'ok':True}

def queue(db,package):
    if package not in [a['id'] for a in approved(db)]:
        sys.exit('Package is not approved')
    if db.execute("SELECT 1 FROM jobs WHERE package=? AND status IN ('queued','running','awaiting scan')",(package,)).fetchone():
        sys.exit('Request already active')
    return db.execute("INSERT INTO jobs(package,status) VALUES (?, 'queued')",(package,)).lastrowid

def enqueue(db, package):
    with db:
        db.execute('BEGIN IMMEDIATE')
        print('Queued request',queue(db,package))
        ops.audit(db,'install',package,'kubectl')

def process(db):
    if ops.setting(db,'pause'):
        return False
    campaign.advance(db,state,queue)
    row = db.execute("SELECT id,package FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
    if not row:
        return False
    available=ops.storage(state)
    with db:
        db.execute('BEGIN IMMEDIATE')
        if ops.setting(db,'pause'):
            return False
        if not ops.capacity(db,available):
            return False
        if not db.execute("UPDATE jobs SET status='running',updated=CURRENT_TIMESTAMP WHERE id=? AND status='queued'",row[:1]).rowcount:
            return False
    try:
        result=subprocess.run(['python3','/lab/play.py','install',row[1]],timeout=600,check=True,stdout=subprocess.PIPE,text=True)
        status = 'awaiting scan'
    except subprocess.SubprocessError as exc:
        skip={10:'Unavailable on device',11:'Listing needs review'}.get(getattr(exc,'returncode',None))
        status = {12:'Skipped system app',13:'Download needs Wi-Fi'}.get(getattr(exc,'returncode',None),'review')
    with db:
        db.execute("UPDATE jobs SET status=?,updated=CURRENT_TIMESTAMP WHERE id=?",(status,row[0]))
        ops.audit(db,status,row[1])
        if status=='awaiting scan' and result.stdout.strip()==row[1]+' installed from Google Play':
            ops.put(db,'fresh_job',row[0])
        if status in ('Skipped system app','Download needs Wi-Fi'):
            campaign.mark(db,row[0],status)
        elif status=='review':
            automated=campaign.mark(db,row[0],skip or 'Check Play prompt')
            if not (automated and skip):
                ops.put(db,'pause','Play needs review. Check the listing before resuming.')
    return True

def reconcile(db,inventory):
    items={a['id']:a for a in inventory['apps']}
    fresh=[]
    partial=[]
    with db:
        for job,pkg in db.execute("SELECT id,package FROM jobs WHERE status='awaiting scan'").fetchall():
            item=items.get(pkg,{})
            status='review'
            if item.get('scan') in ('scanned','unchanged'):
                path=state/'reports'/(pkg+'-'+str(item['version_code'])+'.json')
                report=json.loads(path.read_text())
                if report['package']==pkg and str(report['version_code'])==str(item['version_code']):
                    status='incomplete' if report['classification']=='incomplete' or report.get('coverage',{}).get('incomplete_parts') else 'scanned'
            db.execute("UPDATE jobs SET status=?,updated=CURRENT_TIMESTAMP WHERE id=?",(status,job))
            ops.audit(db,status,pkg)
            if status!='scanned' and campaign.mark(db,job,'Incomplete scan' if status=='incomplete' else 'Scan failed'):
                ops.audit(db,'Held for scan review',pkg)
                if status=='incomplete':
                    partial.append((job,pkg))
            elif status!='scanned':
                ops.put(db,'pause','Check incomplete or missing evidence before resuming.')
            elif ops.setting(db,'fresh_job')==str(job):
                fresh.append((job,pkg))
            else:
                campaign.mark(db,job,'Already installed')
    for job,pkg in partial:
        try:
            evidence.retire(db,[(job,pkg)],execute=False,fresh=True)
        except Exception as err:
            print('Partial evidence needs review',pkg,type(err).__name__)
            with db:
                ops.audit(db,'Partial evidence needs review',pkg)
                ops.put(db,'pause','Check partial archive for '+pkg+' before resuming.')
    for job,pkg in fresh:
        try:
            evidence.retire(db,[(job,pkg)],execute=True,fresh=True)
            with db:
                campaign.mark(db,job,'Archived')
        except ValueError as err:
            with db:
                held=campaign.mark(db,job,'Archive review')
                ops.audit(db,'archive review',pkg)
                if not held or str(err) not in ('app may have been used','updated since install','size out of bounds','signature verification failed','signing certificate unavailable'):
                    ops.put(db,'pause','Check archive and install status for '+pkg+' before resuming.')
        except Exception as err:
            print('Archive needs review',pkg,type(err).__name__)
            with db:
                campaign.mark(db,job,'Archive review')
                ops.audit(db,'archive review',pkg)
                ops.put(db,'pause','Check archive and install status for '+pkg+' before resuming.')

def run(db):
    ops.recover(db)
    due = 0
    while True:
        try:
            if subprocess.check_output(['adb','shell','getprop','sys.boot_completed'], timeout=10).strip()!=b'1':
                time.sleep(10)
                continue
            if not due or process(db) or time.monotonic() >= due or (state/'refresh').exists():
                due=0
                (state/'refresh').unlink(missing_ok=True)
                started=time.time()
                result = subprocess.run(['node','/lab/collect.mjs','--once'], timeout=1200)
                if result.returncode not in (0,1) or (state/'discovery.json').stat().st_mtime<started-1:
                    raise RuntimeError('Collector unavailable')
                publish()
                inventory=json.loads((state/'discovery.json').read_text())
                reconcile(db,inventory)
                available=ops.storage(state)
                with db:
                    ops.capacity(db,available)
                    ops.put(db,'published',int(time.time()))
                    if not result.returncode:
                        ops.put(db,'last_ok',int(time.time()))
                due = time.monotonic() + (60 if result.returncode else 900)
            time.sleep(5)
        except Exception as exc:
            print('Worker retry',type(exc).__name__,str(exc)[:160])
            time.sleep(30)

if __name__=='__main__':
    args=sys.argv[1:]
    if args==['metrics']:
        db=connect()
        values=ops.telemetry(db)
        print('playlab_last_success_seconds',values['last_ok'])
        print('playlab_paused',int(bool(values['pause'])))
        for volume in ('guest','ceph'):
            print('playlab_available_bytes{volume="'+volume+'"}',values[volume])
        print('playlab_oldest_request_seconds',db.execute("SELECT coalesce(strftime('%s','now')-strftime('%s',min(updated)),0) FROM jobs WHERE status IN ('queued','running','awaiting scan')").fetchone()[0])
    elif args==['approved']:
        print(json.dumps(approved(connect())))
    elif len(args) in (3,4) and args[0]=='dashboard':
        print(json.dumps(dashboard(connect(),*args[1:])))
    elif args==['code']:
        code=secrets.token_hex(16)
        path=Path('/tmp/android-runtime')/('login-'+code)
        path.write_text(code)
        path.replace(path.parent/'login')
        print(code)
    elif args==['start-catalogue']:
        db=connect()
        campaign.begin(db,json.loads((state/'catalogue/master.json').read_text())['apps'],[a['id'] for a in approved(db)])
        print(campaign.summary(db)['counts'])
    elif args==['worker']:
        run(connect(worker=True))
    elif args==['status']:
        for row in connect().execute('SELECT * FROM jobs ORDER BY id DESC LIMIT 30'):
            print(*row)
    elif len(args)==2 and args[0]=='install':
        enqueue(connect(),args[1])
    else:
        sys.exit('Use code, status or install PACKAGE')
