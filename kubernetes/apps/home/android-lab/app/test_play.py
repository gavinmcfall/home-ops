import io
import unittest
from unittest.mock import patch
import zipfile
import play
from split_info import describe

APP = dict(id="org.example.demo",title="Sample",publisher="Demo Lab")
XML = """<hierarchy>
<node package="com.android.vending" text="Sample" bounds="[30,40][210,70]"/>
<node package="com.android.vending" text="Demo Lab" bounds="[30,80][210,100]"/>
<node package="com.android.vending" clickable="true" enabled="true" bounds="[10,150][560,220]">
<node package="com.android.vending" text="Install" enabled="true" bounds="[240,160][320,200]"/>
</node></hierarchy>"""


class Check(unittest.TestCase):
    def test_download_choice(self):
        labels=['Download Sample','App size: 283 MB','Now (over any network)&#10;Data charges may apply','When Wi-Fi is available','OK']
        sheet='<hierarchy>'+''.join(f'<node package="com.android.vending" text="{s}"/>' for s in labels)+'</hierarchy>'
        focus='mCurrentFocus=Window{abc u0 com.android.vending/com.google.android.finsky.billing.acquire.SheetUiBuilderHostActivity}'
        for changed in (sheet.replace('Sample','Other'),sheet.replace('OK','Buy'),sheet.replace('OK','Sign in')):
            with patch.object(play,'adb',side_effect=[focus,changed]) as adb:
                play.dismiss_download_choice(APP)
                self.assertEqual(adb.call_count,2)
        with patch.object(play,'adb',side_effect=[focus,sheet,focus,'','',XML]) as adb,patch.object(play.time,'sleep'):
            with self.assertRaises(SystemExit) as result:
                play.dismiss_download_choice(APP)
            self.assertEqual(result.exception.code,13)
            self.assertEqual(adb.call_args_list[3].args,('shell','input','keyevent','4'))

    def test_system_app_skipped_before_opening_play(self):
        with patch.object(play,'adb',return_value='package:'+APP['id']) as adb:
            with self.assertRaises(SystemExit) as result:
                play.install(APP)
            self.assertEqual(result.exception.code,12)
            adb.assert_called_once_with('shell','pm','list','packages','-s',APP['id'])

    def test_non_play_install_still_requires_review(self):
        responses=['package:'+APP['id']+'.other','package:'+APP['id']+' installer=null']
        with patch.object(play,'adb',side_effect=responses):
            with self.assertRaisesRegex(RuntimeError,'another source'):
                play.install(APP)

    def test_install(self):
        calls = []
        def adb(*args):
            calls.append(args)
            if 'dump' in args:
                return XML
            if 'dumpsys' in args:
                return 'mCurrentFocus=Window{abc u0 com.android.vending/Details}'
            if 'packages' in args and any('tap' in c for c in calls):
                return 'package:org.example.demo installer=com.android.vending'
            return ''
        with patch.object(play,'adb',adb),patch.object(play.time,'sleep'):
            self.assertEqual(play.install(APP),'installed from Google Play')
            self.assertIn(('shell','input','tap','280','180'),calls)
            self.assertEqual(play.install(APP),'already installed from Google Play')
            self.assertEqual(sum('tap' in c for c in calls),1)

    def test_guardrails(self):
        for before,after in [('Install','Buy'),('Demo Lab','Other'),('Sample','Wrong'),
                             ('com.android.vending','unrelated'),('240,160','240,10'),
                             ('</hierarchy>', '<node package="com.android.vending" text="Continue"/></hierarchy>')]:
            self.assertIsNone(play.listing_target(XML.replace(before,after),APP))
        with patch.object(play,'adb') as adb, patch('manager.connect'), patch('manager.approved',return_value=[APP]):
            with self.assertRaises(ValueError):
                play.main(['install','org.example.notapproved'])
            adb.assert_not_called()

    def test_config(self):
        def check(*files):
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,'w') as z:
                for name in files:
                    z.writestr(name,b'test')
            return describe(stream)
        manifest='AndroidManifest.xml'
        self.assertEqual(check(manifest,'lib/x86_64/libfoo.so')['native_libraries'],1)
        self.assertEqual(check(manifest,'resources.arsc')['kind'],'resource_config')
        for extra in ['classes.dex','assets/plugin.dex','unknown','nested.apk']:
            self.assertIsNone(check(manifest,'resources.arsc',extra))
        self.assertIsNone(check('resources.arsc'))
