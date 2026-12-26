"""Play Lab queue safety, audit events and storage checks."""
import json, re, shutil, subprocess, sys

def init(db):
    db.execute("CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY,value TEXT)")
    db.execute("CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, action TEXT, package TEXT, actor TEXT, at DEFAULT CURRENT_TIMESTAMP)")

def setting(db,name,default=''):
    row=db.execute('SELECT value FROM settings WHERE name=?',(name,)).fetchone()
    return row[0] if row else default

def put(db,key,value):
    db.execute('INSERT OR REPLACE INTO settings VALUES (?,?)',(key,str(value)))

def audit(db,action,pkg,actor='worker'):
    db.execute('INSERT INTO events(action,package,actor) VALUES (?,?,?)',(action,pkg,actor))

def storage(path):
    line=subprocess.check_output(['adb','shell','df','-k','/data'],text=True,timeout=10).splitlines()[-1]
    return int(line.split()[3])*1024,shutil.disk_usage(path).free

def capacity(db,available):
    android,ceph=available
    put(db,'guest',android)
    put(db,'ceph',ceph)
    if min(android,ceph)<2*1024**3:
        put(db,'pause','Low storage. At least 2 GiB free required on both volumes.')
        return False
    return True

def telemetry(db):
    return dict(pause=setting(db,'pause'),guest=int(setting(db,'guest','0')),ceph=int(setting(db,'ceph','0')),
                published=int(setting(db,'published','0')),last_ok=int(setting(db,'last_ok','0')),
                events=db.execute('SELECT action,package,actor,at FROM events ORDER BY id DESC LIMIT 60').fetchall())

def recover(db):
    with db:
        if db.execute("UPDATE jobs SET status='review',updated=CURRENT_TIMESTAMP WHERE status='running'").rowcount:
            put(db,'pause','Interrupted install. Check the emulator before resuming.')
            audit(db,'interrupted','-')

def history(root,pkg):
    if not re.fullmatch(r'\w+(?:\.\w+)+',pkg):
        sys.exit('Unknown package')
    items=[]
    for folder in [root/'reports',root/'history']:
        for path in folder.glob(pkg+'-*.json'):
            r=json.loads(path.read_text())
            if r['package']==pkg:
                items.append(dict(version=r['version_code'],checked=r['scanned_at'],result=r['classification'],
                                  revision=r['revision'],file='/'+folder.name+'/'+path.name))
    return sorted(items,key=lambda r:r['checked'],reverse=True)
