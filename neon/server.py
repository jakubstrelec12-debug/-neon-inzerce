"""Serve the static supplement and run automatic imports in the same container."""
import functools
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import logging
import json
import os
from pathlib import Path
import threading
import time
from .importer import sync
from .admin import AdminAPI
from .editorial import publish


class Handler(SimpleHTTPRequestHandler):
    admin=None

    def do_GET(self):
        if self.admin and self.admin.handle(self):return
        super().do_GET()

    def do_POST(self):
        if self.admin and self.admin.handle(self):return
        self.send_error(404)

    def list_directory(self,path):
        self.send_error(404);return None

    def end_headers(self):
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','strict-origin-when-cross-origin')
        self.send_header('Content-Security-Policy',"default-src 'self'; img-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; frame-ancestors 'self' https://www.neon-jh.cz https://neon-jh.cz")
        if not self.path.startswith('/api/'):
            self.send_header('Cache-Control','no-cache' if self.path.split('?')[0].endswith(('catalog.json','.html','.js','.css','/')) else 'public, max-age=86400')
        super().end_headers()


def automatic(root):
    interval=max(300,int(os.environ.get('NEON_SYNC_SECONDS','21600')))
    while True:
        try:sync(root,max_issues=2,workers=2)
        except Exception:logging.exception('Import se nezdařil; příště se opakuje. Poslední katalog zůstává dostupný.')
        time.sleep(interval)


def main():
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    root=Path(__file__).resolve().parents[1]
    # Restore the public catalogue from persistent state before serving, even if the source is offline.
    base=root/'state/catalog-base.json'
    if base.exists():publish(root,json.loads(base.read_text()))
    Handler.admin=AdminAPI(root)
    if os.environ.get('NEON_AUTO_IMPORT','1')=='1':
        threading.Thread(target=automatic,args=(root,),daemon=True).start()
    handler=functools.partial(Handler,directory=str(root/'site'))
    ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','8080'))),handler).serve_forever()


if __name__=='__main__': main()
