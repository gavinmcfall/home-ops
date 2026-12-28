"""Explicit, allowlisted Play Store actions. No credential or payment handling."""
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import quote
from xml.etree import ElementTree

STORE = 'com.android.vending'
ROOT = Path(__file__).parent


def adb(*args):
    result = subprocess.run(['adb', *args], capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError('Android command failed')
    return result.stdout.strip()


def listing_target(xml, app):
    root = ElementTree.fromstring(xml)
    nodes = list(root.iter('node'))
    if any(n.get('package') not in (STORE, 'com.android.systemui') for n in nodes):
        return None
    store = [n for n in nodes if n.get('package') == STORE]
    labels = {n.get('text') for n in store}
    if not {app['title'], app['publisher']} <= labels:
        return None
    if labels.intersection({'Open', 'Uninstall', 'Update', 'Cancel', 'Continue', 'Accept', 'Buy', 'Subscribe', 'Sign in'}):
        return None
    buttons = {n.get('bounds') for n in store
               if n.get('text') == 'Install' and n.get('enabled') == 'true'}
    if len(buttons) != 1:
        return None
    match = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', buttons.pop() or '')
    if not match:
        return None
    x, y, right, bottom = map(int, match.groups())
    if x >= right or y >= bottom:
        return None
    for label in (app['title'], app['publisher']):
        bounds = {node.get('bounds') for node in store if node.get('text') == label}
        if len(bounds) != 1:
            return None
        rect = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', bounds.pop() or '')
        if not rect or not 0 < y-int(rect.group(2)) < 500:
            return None
    # Only allow a primary Install action below the publisher, in the same card.
    for node in store:
        if node.get('clickable') != 'true' or node.get('enabled') != 'true':
            continue
        if not any(c.get('text') == 'Install' for c in node.iter()):
            continue
        rect = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
        if rect:
            a, b, c, d = map(int, rect.groups())
            if a <= x < right <= c and b <= y < bottom <= d and c-a >= 3*(right-x):
                return ((x+right)//2, (y+bottom)//2)
    return None


def system_app(pkg):
    # Android applies a substring filter. Only the exact package may be skipped.
    return 'package:'+pkg in adb('shell','pm','list','packages','-s',pkg).splitlines()


def installed(pkg):
    for row in adb('shell','pm','list','packages','-i',pkg).splitlines():
        if row.split()[:1] == ['package:'+pkg]:
            if 'installer='+STORE not in row.split():
                raise RuntimeError('Already installed from another source. No action taken.')
            return True
    return False


def target(app):
    xml = adb('exec-out','uiautomator','dump','/dev/tty')
    start, end = xml.find('<hierarchy'), xml.rfind('</hierarchy>')
    if start < 0 or end < 0:
        return None
    return listing_target(xml[start:end+12], app)


def classify_screen(xml,app):
    nodes=list(ElementTree.fromstring(xml).iter('node'))
    if any(n.get('package') not in (STORE,'com.android.systemui') for n in nodes):
        raise RuntimeError('Unexpected window. Check device.')
    labels={n.get('text','') for n in nodes if n.get('package')==STORE}
    if labels.intersection({'Continue','Accept','Sign in','Buy','Subscribe','Verify','Agree','Allow','Confirm','Next','Cancel'}):
        raise RuntimeError('Prompt or pending action. Check Play.')
    if any(any(msg in label.lower() for msg in ("isn't available in your country","is not available in your country",
            "isn't compatible","not compatible with","isn't available for your device","not available on this device",
            "won't work for your device","was made for an older version")) for label in labels):
        return 10
    if app['title'] in labels or app['publisher'] in labels or 'Install' in labels:
        return 11
    return None


def stable_listing(app):
    previous=None
    last=None
    for _ in range(5):
        time.sleep(2)
        text=adb('exec-out','uiautomator','dump','/dev/tty')
        start,end=text.find('<hierarchy'),text.rfind('</hierarchy>')
        if start<0 or end<0:
            previous=last=None
            continue
        xml=text[start:end+12]
        last=classify_screen(xml,app)
        if last==10:
            raise SystemExit(10)
        point=listing_target(xml,app)
        if point and previous==point:
            return point
        previous=point
    if last==11:
        raise SystemExit(11)
    raise RuntimeError('Check Play before resuming. No tap sent.')


def download_choice(xml,app):
    start,end=xml.find('<hierarchy'),xml.rfind('</hierarchy>')
    if start<0 or end<0:
        return False
    nodes=list(ElementTree.fromstring(xml[start:end+12]).iter('node'))
    if any(n.get('package') not in (STORE,'com.android.systemui') for n in nodes):
        return False
    labels=[n.get('text') for n in nodes if n.get('package')==STORE and n.get('text')]
    if len(labels)!=5 or not re.fullmatch(r'App size: [\d.,]+ [KMG]B',labels[1]):
        return False
    return labels==['Download '+app['title'],labels[1],'Now (over any network)\nData charges may apply',
                    'When Wi-Fi is available','OK']


def dismiss_download_choice(app):
    def focused():
        return any('mCurrentFocus=' in line and ' '+STORE+'/com.google.android.finsky.billing.acquire.SheetUiBuilderHostActivity}' in line
                   for line in adb('shell','dumpsys','window').splitlines())
    if not focused() or not download_choice(adb('exec-out','uiautomator','dump','/dev/tty'),app) or not focused():
        return
    # Back dismisses the choice without selecting a network or confirming charges.
    adb('shell','input','keyevent','4')
    time.sleep(1)
    if not installed(app['id']) and target(app):
        raise SystemExit(13)
    if not installed(app['id']):
        raise RuntimeError('Download choice unresolved. Check Play before resuming.')


def install(app):
    pkg = app['id']
    if system_app(pkg):
        raise SystemExit(12)
    if installed(pkg):
        return 'already installed from Google Play'
    adb('shell','am','start','-W','-a','android.intent.action.VIEW',
        '-d','market://details?id='+pkg,'-p',STORE)
    point=stable_listing(app)
    focus = adb('shell','dumpsys','window','windows')
    # Some Android versions omit current focus from the windows subcommand.
    if 'mCurrentFocus=' not in focus:
        focus = adb('shell','dumpsys','window')
    if not any('mCurrentFocus=' in line and ' '+STORE+'/' in line for line in focus.splitlines()):
        raise RuntimeError('Google Play lost focus. No tap sent.')
    adb('shell','input','tap',*map(str,point))
    for attempt in range(135):
        time.sleep(3)
        if installed(pkg):
            return 'installed from Google Play'
        if attempt in (0,2,6,15,40,90,134):
            dismiss_download_choice(app)
    raise RuntimeError('Install pending or needs manual review. No retries or prompts accepted.')


def main(args):
    if len(args) != 2 or args[0] not in ('install','search'):
        raise ValueError('Use install PACKAGE or search TERMS')
    action, value = args
    if action == 'search':
        if not 1 <= len(value.strip()) <= 100:
            raise ValueError('Enter 1 to 100 search characters')
        adb('shell','am','start','-W','-a','android.intent.action.VIEW',
            '-d','market://search?q='+quote(value, safe=''),'-p',STORE)
        print('Review results in Play Lab. No install requested.')
        return
    from manager import approved, connect
    apps = approved(connect())
    matches = [app for app in apps if app['id'] == value]
    if len(matches) != 1 or not re.fullmatch(r'[A-Za-z]\w*(?:\.[A-Za-z]\w*)+',value,re.ASCII):
        raise ValueError('Package must be explicitly approved in apps.json')
    print(value, install(matches[0]))


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except (ValueError, RuntimeError, ElementTree.ParseError, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
