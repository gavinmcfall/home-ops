import unittest, tempfile, subprocess
from pathlib import Path
from unittest.mock import patch
import manager

class TestQueue(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name)/'apps.json').write_text('[{"id":"org.wikipedia","title":"Test","publisher":"Test"}]')
        config=patch.multiple(manager,state=Path(tmp.name),lab=Path(tmp.name))
        config.start()
        self.addCleanup(config.stop)
        self.db=manager.connect(worker=True)
        self.addCleanup(self.db.close)

    def test_approval(self):
        with self.assertRaises(SystemExit):
            manager.enqueue(self.db,'org.unapproved')

    def test_reader_and_cancellation_during_probe(self):
        other=manager.connect()
        self.addCleanup(other.close)
        other.execute('PRAGMA busy_timeout=100')
        manager.enqueue(self.db,'org.wikipedia')
        with self.db:
            self.db.execute("UPDATE jobs SET updated=CURRENT_TIMESTAMP")
            self.assertEqual(other.execute('SELECT status FROM jobs').fetchone()[0],'queued')
        def storage(path):
            manager.dashboard(other,'cancel','org.wikipedia')
            return (2**33,2**34)
        with patch('operations.storage',storage),patch('subprocess.run') as installer:
            self.assertFalse(manager.process(self.db))
            installer.assert_not_called()

    def test_dashboard(self):
        import json
        folder=manager.state/'catalogue'
        folder.mkdir()
        (folder/'index.html').touch()
        pkg='org.example.test'
        entry=dict(id=pkg,title='Test',publisher='Demo',price='Free')
        (folder/'master.json').write_text(json.dumps({'apps':[entry,dict(entry,id='org.paid',price='Paid')]}))
        def run(action,id=pkg):
            return manager.dashboard(self.db,action,id)
        for action,id in [('approve','org.fake'),('approve','org.paid'),('install',pkg),('revoke','org.wikipedia')]:
            with self.assertRaises(SystemExit):
                run(action,id)
        run('approve')
        self.assertIn(pkg,run('state')['approved'])
        self.assertEqual(run('state')['jobs'],[])
        run('install')
        for action in ['install','revoke']:
            with self.assertRaises(SystemExit):
                run(action)
        run('cancel')
        self.assertFalse(manager.process(self.db))
        run('revoke')
        self.assertNotIn(pkg,run('state')['approved'])
        self.assertEqual(run('state')['jobs'][0][2],'cancelled')

    def test_no_retry(self):
        manager.enqueue(self.db,'org.wikipedia')
        with self.assertRaises(SystemExit):
            manager.enqueue(self.db,'org.wikipedia')
        with patch('operations.storage',return_value=(3**22,3**22)),patch('subprocess.run',side_effect=subprocess.TimeoutExpired('install',240)) as run:
            self.assertTrue(manager.process(self.db))
            self.assertFalse(manager.process(self.db))
            run.assert_called_once()
        self.assertEqual(self.db.execute('SELECT status FROM jobs').fetchone(),('review',))

    def test_batch(self):
        import json, operations
        folder=manager.state/'catalogue'
        folder.mkdir()
        ids=['org.example.one','org.example.two']
        entries=[dict(id=i,title=i,publisher='Demo',price='Free') for i in ids]
        (folder/'master.json').write_text(json.dumps({'apps':entries}))
        def command(action,pkg=','.join(ids)):
            manager.dashboard(self.db,action,pkg)
        with self.assertRaises(SystemExit):
            command('approve',ids[0]+',org.example.unknown')
        self.assertEqual(self.db.execute('SELECT count(*) FROM approvals').fetchone()[0],0)
        command('approve')
        command('install')
        command('pause','-')
        self.assertFalse(manager.process(self.db))
        command('resume','-')
        with patch('operations.storage',return_value=(100,2**35)):
            self.assertFalse(manager.process(self.db))
        self.assertIn('storage',operations.setting(self.db,'pause'))
        command('resume','-')
        with patch('operations.storage',return_value=(2**32,2**34)),patch('subprocess.run') as installer:
            self.assertTrue(manager.process(self.db))
            installer.assert_called_once()
        self.assertEqual(self.db.execute('SELECT status FROM jobs WHERE id=1').fetchone()[0],'awaiting scan')
        manager.reconcile(self.db,{'apps':[]})
        self.assertEqual(self.db.execute('SELECT status FROM jobs WHERE id=1').fetchone()[0],'review')
        self.assertFalse(manager.process(self.db))
        with self.db:
            self.db.execute("UPDATE jobs SET status='running' WHERE id=2")
        operations.recover(self.db)
        self.assertIn('Interrupted',operations.setting(self.db,'pause'))
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs WHERE status='review'").fetchone()[0],2)

    def test_archive_gate(self):
        import evidence, json, operations
        pkg='org.example.test'
        (manager.state/'reports').mkdir()
        report=dict(package=pkg,version_code=1,classification='no_static_integrity_indicators',coverage={'incomplete_parts':[]})
        (manager.state/'reports'/(pkg+'-1.json')).write_text(json.dumps(report))
        inventory={'apps':[dict(id=pkg,scan='scanned',version_code=1)]}
        with patch('evidence.retire',side_effect=ValueError('backup missing')) as retire:
            for fresh in (False,True):
                with self.db:
                    self.db.execute("INSERT INTO jobs(package,status) VALUES (?,'awaiting scan')",(pkg,))
                    if fresh:
                        operations.put(self.db,'fresh_job',2)
                manager.reconcile(self.db,inventory)
                self.assertEqual(retire.call_count,int(fresh))
        self.assertIn('archive',operations.setting(self.db,'pause'))
        with self.assertRaisesRegex(ValueError,'protected'):
            evidence.eligible(None,None,1,'org.wikipedia',set())
        with self.assertRaisesRegex(ValueError,'used'):
            self.db.execute("INSERT INTO approvals VALUES (?,'Example','Publisher')",(pkg,))
            with patch('evidence.inspect',return_value={'unused':False}):
                evidence.eligible(None,self.db,2,pkg,set())

    def test_bad_archive_keeps_previous_copy(self):
        import evidence, sqlite3
        with patch('evidence.DATABASE',manager.state/'evidence.sqlite'):
            db=evidence.connect()
            self.addCleanup(db.close)
            path=manager.state/'copy.sqlite'
            evidence.snapshot(db,path)
            before=path.read_bytes()
            db.execute("INSERT INTO builds(key,package,code,version,report) VALUES ('bad','x','1','1','{}')")
            db.commit()
            with self.assertRaisesRegex(ValueError,'corrupt'):
                evidence.snapshot(db,path)
            self.assertEqual(path.read_bytes(),before)

    def test_fixed_run(self):
        import json,campaign,operations
        entries=[dict(id='org.demo.'+suffix,title=suffix,publisher='Demo',price='Free',phase=1,approved=False,checked='')
                 for suffix in ['one','two','three','four','five','six','paid','known']]
        entries[-2]['price']='Paid'
        (manager.state/'catalogue').mkdir()
        (manager.state/'catalogue/master.json').write_text(json.dumps({'apps':entries}))
        db=self.db
        campaign.begin(db,entries,['org.demo.known'])
        self.assertEqual(campaign.summary(db)['upcoming'],[a['id'] for a in entries[:5]])
        with self.assertRaises(ValueError):
            campaign.begin(db,entries,[])
        with patch('campaign.lookup',return_value=('Publisher link unconfirmed','')):
            self.assertFalse(manager.process(db))
        self.assertEqual(manager.approved(db)[0]['id'],'org.wikipedia')
        manager.dashboard(db,'pause','-')
        with patch('campaign.lookup') as lookup:
            self.assertFalse(manager.process(db))
            lookup.assert_not_called()
        manager.dashboard(db,'resume','-')
        skips=[subprocess.CalledProcessError(code,'install') for code in (10,12,13,10,10)]
        with patch('campaign.lookup',return_value=('Verified','https://example.org/')),patch('operations.storage',return_value=(2**35,2**35)),patch('manager.subprocess.run',side_effect=skips):
            for _ in range(5):
                self.assertTrue(manager.process(db))
                self.assertFalse(operations.setting(db,'pause'))
            self.assertFalse(manager.process(db))
        result=campaign.summary(db)
        self.assertEqual(result['mode'],'Finished')
        self.assertEqual(result['upcoming'],[])
        self.assertEqual(result['recent'][0],('org.demo.six','Unavailable on device'))
        self.assertEqual(result['counts'],{'Publisher link unconfirmed':1,'Paid or unverified':1,'Unavailable on device':3,'Skipped system app':1,'Download needs Wi-Fi':1})
        self.assertEqual(db.execute('SELECT status FROM jobs WHERE id=2').fetchone(),('Skipped system app',))
        self.assertEqual(db.execute('SELECT count(*) FROM jobs').fetchone(),(5,))

    def test_publisher(self):
        import publisher,json
        app=dict(id='org.example.app',title='Demo',publisher='Example')
        url='https://play.google.com/store/apps/details?id='+app['id']
        site='https://example.org/'
        data=dict(url=url,name='Demo',author=dict(name='Example',url=site),offers=[dict(price='0')])
        def lookup(location,listing=False):
            body='<script type="application/ld+json">'+json.dumps(data)+'</script>' if listing else '<a href="'+url+'">'
            return 200,body,location
        with patch('publisher.fetch',side_effect=lookup):
            self.assertEqual(publisher.verify(app),('Verified',site))
            data['offers'][0]['price']='1'
            self.assertEqual(publisher.verify(app)[0],'Price unconfirmed')
            data['author']['name']='Someone else'
            self.assertEqual(publisher.verify(app)[0],'Listing changed')
        with self.assertRaises(ValueError):
            publisher.fetch('https://127.0.0.1/')

    def test_prompt_stops_automatic_run(self):
        import play
        app=dict(title='Demo',publisher='Example')
        def screen(text):
            return '<hierarchy><node package="com.android.vending" text="'+text+'"/></hierarchy>'
        self.assertEqual(play.classify_screen(screen("This item isn't available in your country."),app),10)
        self.assertEqual(play.classify_screen(screen('Demo'),app),11)
        with self.assertRaises(RuntimeError):
            play.classify_screen(screen('Sign in'),app)
