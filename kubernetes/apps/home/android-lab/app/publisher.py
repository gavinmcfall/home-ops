"""Read-only public US listing and publisher cross-check. No cookies or account access."""
import html, http.client, ipaddress, json, re, socket, ssl, sys
from urllib.parse import urlsplit, parse_qs, urljoin

class PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        # Pin the connection to the validated address, including after redirects.
        ips=[a[4][0] for a in socket.getaddrinfo(self.host,443,socket.AF_INET,socket.SOCK_STREAM)]
        if not ips or not all(ipaddress.ip_address(i).is_global and not ipaddress.ip_address(i).is_multicast for i in ips):
            raise ValueError('Non-public address')
        sock=socket.create_connection((ips[0],443),timeout=self.timeout)
        self.sock=self._context.wrap_socket(sock,server_hostname=self.host)

def fetch(url,listing=False):
    for _ in range(4):
        u=urlsplit(url)
        if u.scheme!='https' or u.port not in (None,443) or u.username is not None or not re.fullmatch(r'[a-z0-9.-]+',u.hostname or ''):
            raise ValueError('Unexpected address')
        if listing and u.hostname!='play.google.com':
            raise ValueError('Unexpected Play redirect')
        c=PublicHTTPS(u.hostname,timeout=7,context=ssl.create_default_context())
        try:
            c.request('GET',u._replace(scheme='',netloc='',fragment='').geturl() or '/',
                      headers={'User-Agent':'Mozilla/5.0 (Linux; Android 12) AppleWebKit/537.36 Chrome/131.0.0.0 Mobile Safari/537.36'})
            r=c.getresponse()
            if r.status in (301,302,303,307,308):
                url=urljoin(url,r.getheader('Location',''))
                continue
            return r.status,r.read(4*1024**2).decode('utf8','replace'),url
        finally:
            c.close()
    raise ValueError('Too many redirects')

def verify(app):
    pkg=app['id']
    if not re.fullmatch(r'[A-Za-z]\w*(?:\.[A-Za-z]\w*)+',pkg,re.ASCII):
        return 'Invalid identifier',''
    try:
        status,page,_=fetch('https://play.google.com/store/apps/details?id='+pkg+'&hl=en&gl=US',True)
        if status==404:
            return 'US listing unavailable',''
        if status!=200:
            return 'Play lookup interrupted',''
        raw=re.search(r'<script type="application/ld\+json"[^>]*>(.*?)</script>',page,re.S)
        if not raw:
            return 'Play lookup interrupted',''
        data=json.loads(raw[1])
        if (parse_qs(urlsplit(data['url']).query).get('id')!=[pkg] or data['name']!=app['title']
                or data['author']['name']!=app['publisher']):
            return 'Listing changed',''
        if not data.get('offers') or not all(str(o.get('price')) in ('0','0.0','0.00') for o in data['offers']):
            return 'Price unconfirmed',''
        site=urlsplit(data['author'].get('url') or '')
    except (KeyError,TypeError,ValueError):
        return 'Listing unverified',''
    if site.scheme not in ('http','https') or not site.hostname or site.hostname=='play.google.com':
        return 'No publisher site',''
    for path in dict.fromkeys(['/.well-known/assetlinks.json',site.path or '/','/']):
        try:
            url=site._replace(scheme='https',path=path,query='',fragment='').geturl()
            status,body,final=fetch(url)
            if status!=200 or urlsplit(final).hostname.removeprefix('www.')!=site.hostname.removeprefix('www.'):
                continue
            if path=='/.well-known/assetlinks.json':
                if any(x['target'].get('namespace')=='android_app' and x['target'].get('package_name')==pkg
                       and x['target'].get('sha256_cert_fingerprints') for x in json.loads(body)):
                    return 'Verified',url
            else:
                links=re.findall(r'''href\s*=\s*["'](https://play\.google\.com/store/apps/details\?[^"']+)''',html.unescape(body),re.I)
                if any(parse_qs(urlsplit(link).query).get('id')==[pkg] for link in links):
                    return 'Verified',url
        except (OSError,ValueError,KeyError,TypeError,AttributeError,http.client.HTTPException):
            continue
    return 'Publisher link unconfirmed',''

if __name__=='__main__':
    print(json.dumps(verify(json.load(sys.stdin))))
