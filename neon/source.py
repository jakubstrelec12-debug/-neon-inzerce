"""Discover only links actually published by Neon; bounded HTTPS downloads."""
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit, unquote
import re
import ssl
import httpx

HOME = 'https://www.neon-jh.cz/'
HOSTS = {'neon-jh.cz', 'www.neon-jh.cz'}
MAX_PDF_BYTES = 160 * 1024 * 1024


def allowed(url):
    u = urlsplit(url)
    return u.scheme == 'https' and u.hostname in HOSTS and not u.username and not u.password and u.port in (None, 443)


def client():
    # System CA trust, including corporate/workspace certificates; never disable TLS.
    ctx = ssl.create_default_context()
    system_ca = Path('/etc/ssl/certs/ca-certificates.crt')
    if system_ca.exists():
        ctx.load_verify_locations(str(system_ca))
    return httpx.Client(verify=ctx, timeout=httpx.Timeout(90, connect=20), follow_redirects=False,
                        headers={'User-Agent': 'NeonArchiv/0.1 (+https://www.neon-jh.cz/)'})


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            href = dict(attrs).get('href', '')
            if urlsplit(href).path.lower().endswith('.pdf'):
                self.hrefs.append(href)


def discover(html, base=HOME):
    parser = Links(); parser.feed(html)
    editions = {}
    for href in parser.hrefs:
        url = urljoin(base, href).split('#')[0]
        match = re.search(r'Neon[_\-](\d{1,2})[_\-](20\d{2})\.pdf$', unquote(urlsplit(url).path), re.I)
        if allowed(url) and match and 1 <= int(match[1]) <= 12:
            month, year = int(match[1]), int(match[2])
            key = f'{year}-{month:02}'
            editions[key] = dict(id=key, year=year, month=month, url=url)
    return sorted(editions.values(), key=lambda x: x['id'], reverse=True)


def request(c, url, headers=None):
    for _ in range(5):
        if not allowed(url):
            raise ValueError('Zdroj nebo přesměrování mimo neon-jh.cz bylo odmítnuto.')
        response = c.get(url, headers=headers)
        if response.status_code in (301, 302, 303, 307, 308):
            url = urljoin(url, response.headers['location']); continue
        response.raise_for_status()
        return response
    raise ValueError('Příliš mnoho přesměrování.')


def download_pdf(c, url, destination, previous=None):
    """Stream with a hard size cap, validate redirects before sending the next request."""
    headers = {}
    if previous:
        if previous.get('etag'): headers['If-None-Match'] = previous['etag']
        if previous.get('last_modified'): headers['If-Modified-Since'] = previous['last_modified']
    for _ in range(5):
        if not allowed(url): raise ValueError('Nepovolený zdroj PDF.')
        with c.stream('GET', url, headers=headers) as r:
            if r.status_code == 304: return None
            if r.status_code in (301, 302, 303, 307, 308):
                url = urljoin(url, r.headers['location']); continue
            r.raise_for_status()
            temporary = destination.with_suffix('.tmp')
            try:
                size = 0
                with temporary.open('wb') as out:
                    for part in r.iter_bytes():
                        size += len(part)
                        if size > MAX_PDF_BYTES: raise ValueError('PDF překročilo limit 160 MB.')
                        out.write(part)
                with temporary.open('rb') as f:
                    if not f.read(1024).lstrip().startswith(b'%PDF-'): raise ValueError('Zdroj není PDF.')
                temporary.replace(destination)
            finally:
                temporary.unlink(missing_ok=True)
            return dict(etag=r.headers.get('etag'), last_modified=r.headers.get('last-modified'))
    raise ValueError('Příliš mnoho přesměrování PDF.')
