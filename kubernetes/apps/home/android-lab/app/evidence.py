"""Private catalogue of measured Play builds. No app data or APKs are retained."""
from pathlib import Path
import hashlib, json, os, re, sqlite3, subprocess, sys, tempfile, zipfile

STATE=Path('/state')
DATABASE=STATE/'evidence.sqlite'
BACKUP=Path('/archive/evidence.sqlite')
TOOLS=STATE/'apk-tools-v1'
STORE='com.android.vending'
ADB='/state/sdk/platform-tools/adb'
def digest(data):
    return hashlib.sha256(data).hexdigest()
def check(ok,why):
    if not ok:
        raise ValueError(why)
def adb(*args):
    return subprocess.check_output([ADB,'shell',*args],text=True,timeout=40).strip()

def connect():
    db=sqlite3.connect(DATABASE,timeout=20)
    db.execute('PRAGMA foreign_keys=ON')
    db.executescript("""
    CREATE TABLE IF NOT EXISTS builds(
      key TEXT PRIMARY KEY,package TEXT NOT NULL,code TEXT NOT NULL,version TEXT NOT NULL,
      title TEXT,publisher TEXT,category TEXT,market TEXT,play_url TEXT,
      source TEXT,installer TEXT,scanned_at TEXT,scanner INTEGER,result TEXT,enforcement TEXT,
      artifact_digest TEXT,signer TEXT,min_sdk INTEGER,target_sdk INTEGER,abi TEXT,
      installed_at TEXT,updated_at TEXT,device TEXT,listing TEXT,report TEXT,report_sha256 TEXT,
      complete INTEGER,archived_at TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE INDEX IF NOT EXISTS build_lookup ON builds(package,code,scanned_at);
    CREATE TABLE IF NOT EXISTS artifacts(
      build TEXT REFERENCES builds(key),file TEXT,sha256 TEXT,bytes INTEGER,dex_count INTEGER,
      native_count INTEGER,classification TEXT,warnings TEXT,PRIMARY KEY(build,file));
    CREATE TABLE IF NOT EXISTS permissions(
      build TEXT REFERENCES builds(key),permission TEXT,PRIMARY KEY(build,permission));
    CREATE TABLE IF NOT EXISTS matches(
      build TEXT REFERENCES builds(key),file TEXT,member TEXT,family TEXT,indicator TEXT,
      PRIMARY KEY(build,file,member,family,indicator));
    CREATE TABLE IF NOT EXISTS removals(
      build TEXT REFERENCES builds(key),job INTEGER,removed_at TEXT DEFAULT CURRENT_TIMESTAMP,
      PRIMARY KEY(build,job));
    """)
    return db

def inspect(pkg,factory=False):
    check(re.fullmatch(r'[A-Za-z]\w*(?:\.[A-Za-z]\w*)+',pkg,re.ASCII),'invalid package')
    paths=sorted(s[8:] for s in adb('pm','path',pkg).splitlines() if s.startswith('package:'))
    if factory:
        check(pkg=='com.google.android.gm' and paths==['/product/app/PrebuiltGmail/PrebuiltGmail.apk'],'unexpected system source')
    else:
        check('package:'+pkg in adb('pm','list','packages','-3',pkg).splitlines(),'not third-party')
        check(paths and all(re.fullmatch(r'/data/app/[A-Za-z0-9_.=~+/ -]+\.apk',p) and '..' not in p and ' ' not in p for p in paths),'unexpected APK path')
    dump=adb('dumpsys','package',pkg)
    check('Package ['+pkg+']' in dump,'missing package')
    def get(name,default=''):
        m=re.search(r'^\s*'+name+r'=(.+)$',dump,re.M)
        return m[1].strip() if m else default
    v=re.match(r'(\d+) minSdk=(\d+) targetSdk=(\d+)',get('versionCode'))
    check(v and get('versionName'),'missing version metadata')
    check(factory or get('installerPackageName')==STORE,'not Play installed')
    users=re.findall(r'^\s*User (\d+): (.*installed=true.*)$',dump,re.M)
    virgin=len(users)==1 and users[0][0]=='0' and {'stopped=true','notLaunched=true'}<=set(users[0][1].split())
    req=re.search(r'^\s*requested permissions:\n((?: {6,}[\w.$-]+\n)*)',dump,re.M)
    perms=sorted(set(req[1].split())) if req else []
    return dict(paths=paths,version=get('versionName'),code=v[1],min_sdk=int(v[2]),target_sdk=int(v[3]),
                abi=get('primaryCpuAbi'),installed_at=get('firstInstallTime'),updated_at=get('lastUpdateTime'),
                unused=virgin,permissions=perms)

def certificate(path):
    cmd=[str(TOOLS/'usr/lib/jvm/java-17-openjdk-amd64/bin/java'),'-Xmx160m','-jar',str(TOOLS/'signer35.jar'),
         'verify','--min-sdk-version','35','--max-sdk-version','35','--print-certs',str(path)]
    result=subprocess.run(cmd,capture_output=True,text=True,timeout=100)
    check(result.returncode==0,'signature verification failed')
    hashes=re.findall(r'^Signer #\d+ certificate SHA-256 digest: ([a-f0-9]{64})$',result.stdout,re.M)
    for low,high,value in re.findall(r'^Signer \(minSdkVersion=(\d+), maxSdkVersion=(\d+)\) certificate SHA-256 digest: ([a-f0-9]{64})$',result.stdout,re.M):
        if int(low)<=35<=int(high):
            hashes.append(value)
    check(hashes,'signing certificate unavailable')
    return ','.join(sorted(hashes))

def artifact(path,part):
    size=int(adb('stat','-c','%s',path))
    check(0<size<=512*1024**2,'size out of bounds')
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        f=Path(tmp)/'part.apk'
        with f.open('wb') as out:
            subprocess.run([ADB,'exec-out','cat',path],stdout=out,check=True,timeout=180)
        with f.open('rb') as stream:
            check(f.stat().st_size==size and hashlib.file_digest(stream,'sha256').hexdigest()==part['sha256'],'artifact digest mismatch')
        with zipfile.ZipFile(f) as z:
            names=z.namelist()
            check(len(names)==len(set(names)) and 'AndroidManifest.xml' in names,'invalid APK members')
            native=sum(n.startswith('lib/') and n.endswith('.so') for n in names)
            dex=sum(bool(re.fullmatch(r'classes[0-9]*\.dex',n)) for n in names)
        return size,native,dex,certificate(f)


def capture(db,app,device,factory=False):
    check(device['ro.build.version.sdk']=='35','review signer verification for new Android SDK')
    pkg=app['id']
    data=inspect(pkg,factory)
    code=data['code']
    path=STATE/('system-reports' if factory else 'reports')/(pkg+'-'+code+'.json')
    raw=path.read_bytes()
    report=json.loads(raw)
    check(report['package']==pkg and str(report['version_code'])==code,'report identity mismatch')
    check(factory or report['installer']==STORE,'report source mismatch')
    key=digest(raw)
    if db.execute('SELECT 1 FROM builds WHERE key=?',(key,)).fetchone():
        return key
    parts=report['parts']
    check([Path(p).name for p in data['paths']]==[p['file'] for p in parts],'split set changed')
    combined=digest(json.dumps([[p['file'],p['sha256']] for p in parts],separators=(',',':')).encode())
    check(factory or combined==report['artifact_set_sha256'],'artifact set mismatch')
    complete=not factory and not report['coverage']['incomplete_parts'] and report['classification'] in ('integrity_indicators_found','no_static_integrity_indicators')
    artifacts=[]
    matches=[]
    signers=set()
    for path,part in zip(data['paths'],parts):
        size,native,dex,signer=artifact(path,part)
        signers.add(signer)
        complete=complete and dex==part['dex_count'] and part['classification']!='incomplete'
        artifacts.append((key,part['file'],part['sha256'],size,part['dex_count'],native,part['classification'],json.dumps(part['warnings'])))
        matches.extend((key,part['file'],m['member'],m['family'],m['indicator']) for m in part['matches'])
    check(len(signers)==1 and inspect(pkg,factory)==data,'signer or install changed')
    check(app['title'] and app['publisher'] and data['installed_at'] and data['updated_at'],'missing metadata')
    with db:
        db.execute("""INSERT INTO builds VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)""",
            (key,pkg,code,data['version'],app['title'],app['publisher'],app['category'],app['market'],app['play'],
             report['source'],report['installer'],report['scanned_at'],report.get('revision'),report['classification'],
             report['enforcement'],combined,signers.pop(),data['min_sdk'],data['target_sdk'],data['abi'],
             data['installed_at'],data['updated_at'],json.dumps(device),json.dumps(app),raw.decode(),key,int(complete)))
        db.executemany('INSERT INTO artifacts VALUES(?,?,?,?,?,?,?,?)',artifacts)
        db.executemany('INSERT INTO matches VALUES(?,?,?,?,?)',matches)
        db.executemany('INSERT INTO permissions VALUES(?,?)',[(key,p) for p in data['permissions']])
    return key

def check_database(db):
    check(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'integrity check failed')
    check(not db.execute('PRAGMA foreign_key_check').fetchall(),'invalid references')
    for key,raw in db.execute('SELECT key,report FROM builds'):
        check(digest(raw.encode())==key,'corrupt report')
        parts=json.loads(raw)['parts']
        expected=sorted((p['file'],p['sha256']) for p in parts)
        actual=db.execute('SELECT file,sha256 FROM artifacts WHERE build=? ORDER BY file',(key,)).fetchall()
        check(actual==expected,'artifact index mismatch')
        count=sum(len(p['matches']) for p in parts)
        check(db.execute('SELECT count(*) FROM matches WHERE build=?',(key,)).fetchone()[0]==count,'marker index mismatch')

def snapshot(db,path):
    check_database(db)
    check(path.parent.is_dir(),'backup destination not mounted')
    temp=path.with_suffix('.new')
    dest=sqlite3.connect(temp)
    try:
        db.backup(dest)
        check_database(dest)
        for table in ('builds','artifacts','permissions','matches','removals'):
            check(dest.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall()==db.execute('SELECT * FROM '+table+' ORDER BY rowid').fetchall(),'backup contents differ')
    finally:
        dest.close()
    temp.replace(path)
    if os.name=='nt':
        return
    fd=os.open(path.parent,os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)

def context():
    return {name:adb('getprop',name) for name in ['ro.build.version.sdk','ro.build.version.security_patch','ro.product.cpu.abi','ro.build.fingerprint']}

def backfill():
    db=connect()
    device=context()
    apps={a['id']:a for a in json.loads((STATE/'catalogue/master.json').read_text())['apps']}
    inventory=json.loads((STATE/'discovery.json').read_text())['apps']
    for item in inventory:
        pkg=item['id']
        if item['status']!='ready' and pkg!='com.google.android.gm':
            continue
        try:
            key=capture(db,apps[pkg],device,pkg=='com.google.android.gm')
            print(pkg,key[:10],flush=True)
        except Exception as e:
            print('Held',pkg,type(e).__name__,str(e)[:110],flush=True)
    check_database(db)
    print('Verified builds:',db.execute('SELECT count(*) FROM builds').fetchone()[0])


CONTROLS={'gr.nikolasspyr.integritycheck','org.videolan.vlc','org.wikipedia','com.authy.authy','com.anthropic.claude'}

def backup(db):
    check(os.path.ismount(BACKUP.parent) and BACKUP.parent.stat().st_dev!=STATE.stat().st_dev,'backup volume missing')
    if BACKUP.exists():
        previous=sqlite3.connect(BACKUP.as_uri()+'?mode=ro',uri=True)
        try:
            check_database(previous)
            for table in ('builds','removals'):
                check(set(previous.execute('SELECT * FROM '+table))<=set(db.execute('SELECT * FROM '+table)),'missing archive history')
        finally:
            previous.close()
    snapshot(db,BACKUP)

def archived(state):
    path=state/'evidence.sqlite'
    if not path.exists():
        return {}
    db=sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)
    try:
        return {pkg:dict(code=code,version=version,removed=stamp) for pkg,code,version,stamp in db.execute(
            'SELECT package,code,version,removed_at FROM builds JOIN removals ON builds.key=removals.build ORDER BY job')}
    finally:
        db.close()

def eligible(db,queue,job,pkg,baseline):
    check(pkg not in CONTROLS and pkg not in baseline,'protected control')
    row=queue.execute("""SELECT updated FROM jobs WHERE package=? AND id=? AND status='scanned'
        AND id=(SELECT max(id) FROM jobs WHERE package=?) AND EXISTS(SELECT 1 FROM approvals WHERE package=?)""",
        (pkg,job,pkg,pkg)).fetchone()
    check(row,'not an approved successful job')
    data=inspect(pkg)
    check(data['unused'],'app may have been used')
    check(data['installed_at']==data['updated_at'],'updated since install')
    key=digest((STATE/'reports'/(pkg+'-'+data['code']+'.json')).read_bytes())
    check(db.execute("""SELECT 1 FROM builds WHERE key=? AND package=? AND code=? AND version=? AND installer=?
        AND installed_at=? AND updated_at=? AND complete=1 AND signer!='' AND scanner IS NOT NULL""",
        (key,pkg,data['code'],data['version'],STORE,data['installed_at'],data['updated_at'])).fetchone(),'build not verified')
    check(queue.execute("""SELECT 1 FROM events WHERE action='install' AND instr(','||package||',',','||?||',')>0
        AND unixepoch(?)-unixepoch(at) BETWEEN 0 AND 1800 AND unixepoch(?)-unixepoch(?) BETWEEN 0 AND 300""",
        (pkg,data['installed_at'],row[0],data['installed_at'])).fetchone(),'no matching install window')
    parts=db.execute('SELECT file,sha256 FROM artifacts WHERE build=? ORDER BY file',(key,)).fetchall()
    check(parts and [Path(p).name for p in data['paths']]==[p[0] for p in parts],'changed splits')
    hashes=adb('sha256sum',*data['paths']).splitlines()
    check([line.split() for line in hashes]==[[part[1],path] for part,path in zip(parts,data['paths'])],'APK changed')
    check(re.findall(r'UserInfo\{(\d+):',adb('pm','list','users'))==['0'],'unexpected user profile')
    check(inspect(pkg)==data,'app changed during checks')
    return key,data['code']

def retire(queue,jobs,execute=False,fresh=False):
    import fcntl, manager, operations
    with (STATE/'evidence.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        baseline={a['id'] for a in json.loads(manager.seed('apps.json').read_text())}
        db=connect()
        if fresh:
            check(len(jobs)==1,'one new job required')
            if not (TOOLS/'.ready35').exists():
                subprocess.run(['bash','/lab/apk-tools.sh'],check=True,timeout=300)
            apps=json.loads((STATE/'catalogue/master.json').read_text())['apps']
            capture(db,next(a for a in apps if a['id']==jobs[0][1]),context())
        backup(db)
        if fresh and not execute:
            return
        for job,pkg in jobs:
            if db.execute('SELECT 1 FROM removals WHERE job=?',(job,)).fetchone():
                continue
            try:
                key,code=eligible(db,queue,job,pkg,baseline)
            except ValueError as err:
                if fresh:
                    raise
                print('Held',pkg,err,flush=True)
                continue
            if not execute:
                print('Eligible',pkg,flush=True)
                continue
            with queue:
                queue.execute('BEGIN IMMEDIATE')
                check(queue.execute("SELECT max(id) FROM jobs WHERE package=?",(pkg,)).fetchone()==(job,) and
                      queue.execute('SELECT 1 FROM approvals WHERE package=?',(pkg,)).fetchone(),'approval or job changed')
                check(adb('pm','uninstall','--versionCode',code,pkg)=='Success','uninstall failed')
                remaining=adb('pm','list','packages').splitlines()
                check('package:android' in remaining and 'package:'+pkg not in remaining,'removal unconfirmed')
                with db:
                    db.execute('INSERT INTO removals(build,job) VALUES(?,?)',(key,job))
                operations.audit(queue,'archived',pkg)
            print('Archived',pkg,flush=True)
            (STATE/'refresh').touch()
        if execute:
            backup(db)

if __name__=='__main__':
    import manager, operations
    os.umask(0o077)
    check(sys.argv[1:] in (['preview'],['cleanup']) or (len(sys.argv)==3 and sys.argv[1]=='cleanup'),'use preview or cleanup [PACKAGE]')
    queue=manager.connect()
    check(operations.setting(queue,'pause') and not queue.execute("SELECT 1 FROM jobs WHERE status IN ('queued','running','awaiting scan')").fetchone(),'pause idle queue first')
    jobs=queue.execute("SELECT id,package FROM jobs WHERE status='scanned' ORDER BY id").fetchall()
    retire(queue,[j for j in jobs if len(sys.argv)==2 or j[1]==sys.argv[2]],sys.argv[1]=='cleanup')
