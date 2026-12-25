"""Password-protected editorial API; disabled unless a password is configured."""
import hmac
from http.cookies import SimpleCookie
import json
import logging
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.parse import urlsplit
from .editorial import edit,load_overrides
from .importer import lock
from .content import load_articles,merged_articles,save_article

LOG=logging.getLogger('neon.admin')


class AdminAPI:
    def __init__(self,root,password=None,cookie_secure=None):
        self.root=Path(root)
        self.password=password if password is not None else os.environ.get('NEON_ADMIN_PASSWORD','')
        self.cookie_secure=cookie_secure if cookie_secure is not None else os.environ.get('NEON_COOKIE_SECURE','1')=='1'
        self.sessions={};self.attempts={};self.mutex=threading.Lock()

    @staticmethod
    def reply(h,status,value,headers=None):
        payload=json.dumps(value,ensure_ascii=False).encode()
        h.send_response(status);h.send_header('Content-Type','application/json; charset=utf-8')
        h.send_header('Content-Length',str(len(payload)));h.send_header('Cache-Control','no-store')
        for key,value in (headers or {}).items():h.send_header(key,value)
        h.end_headers();h.wfile.write(payload)

    def session(self,h):
        try:
            cookie=SimpleCookie();cookie.load(h.headers.get('Cookie',''));token=cookie['neon_session'].value
        except (KeyError,ValueError):return None,None
        with self.mutex:
            current=self.sessions.get(token)
            if not current or current['expires']<time.time():
                self.sessions.pop(token,None);return None,None
        return token,current

    @staticmethod
    def same_origin(h):
        origin=h.headers.get('Origin')
        if not origin:return False
        try:return urlsplit(origin).netloc==h.headers.get('Host') and urlsplit(origin).scheme in ('http','https')
        except ValueError:return False

    @staticmethod
    def body(h,limit=32768):
        if h.headers.get_content_type()!='application/json':raise ValueError('Je vyžadováno JSON.')
        length=int(h.headers.get('Content-Length','0'))
        if not 0<length<=limit:raise ValueError('Neplatná velikost požadavku.')
        value=json.loads(h.rfile.read(length))
        if not isinstance(value,dict):raise ValueError('Neplatný požadavek.')
        return value

    def handle(self,h):
        path=h.path.split('?')[0]
        if not path.startswith('/api/admin/'):return False
        if not self.password:
            self.reply(h,503,dict(error='Administrace zatím není aktivovaná. Na serveru nastavte heslo redakce.'));return True
        token,session=self.session(h)
        try:
            if path=='/api/admin/login' and h.command=='POST':
                if not self.same_origin(h):self.reply(h,403,dict(error='Nepovolený původ požadavku.'));return True
                address=h.client_address[0];clock=time.time()
                with self.mutex:
                    # Bound rate-limit and session storage; sessions expire after 8 hours.
                    self.attempts={ip:attempts for ip,attempts in self.attempts.items() if any(t>clock-600 for t in attempts)}
                    recent=[t for t in self.attempts.get(address,[]) if t>clock-600]
                    limited=len(recent)>=8
                    if not limited:self.attempts[address]=recent+[clock]
                    self.sessions={k:v for k,v in self.sessions.items() if v['expires']>clock}
                if limited:self.reply(h,429,dict(error='Příliš mnoho pokusů. Zkuste to za 10 minut.'));return True
                supplied=self.body(h).get('password','')
                if not isinstance(supplied,str) or not hmac.compare_digest(supplied.encode(),self.password.encode()):
                    self.reply(h,401,dict(error='Nesprávné heslo.'));return True
                with self.mutex:
                    self.attempts.pop(address,None)
                    if len(self.sessions)>=100:self.sessions.pop(next(iter(self.sessions)))
                    token=secrets.token_urlsafe(32);session=dict(csrf=secrets.token_urlsafe(32),expires=clock+8*3600)
                    self.sessions[token]=session
                cookie=f'neon_session={token}; HttpOnly; SameSite=Strict; Path={os.environ.get("NEON_BASE_PATH","/")}; Max-Age=28800'
                if self.cookie_secure:cookie+='; Secure'
                self.reply(h,200,dict(csrf=session['csrf']),{'Set-Cookie':cookie});return True
            if not session:self.reply(h,401,dict(error='Přihlaste se do administrace.'));return True
            if h.command=='GET' and path=='/api/admin/catalog':
                base=json.loads((self.root/'state/catalog-base.json').read_text())
                self.reply(h,200,dict(catalog=base,overrides=load_overrides(self.root),csrf=session['csrf']));return True
            if h.command=='GET' and path=='/api/admin/articles':
                base=json.loads((self.root/'state/catalog-base.json').read_text())
                self.reply(h,200,dict(articles=merged_articles(base,load_articles(self.root)),csrf=session['csrf']));return True
            if h.command=='POST':
                if not self.same_origin(h) or not hmac.compare_digest(h.headers.get('X-CSRF-Token',''),session['csrf']):
                    self.reply(h,403,dict(error='Vypršelo ověření formuláře. Načtěte administraci znovu.'));return True
                if path=='/api/admin/logout':
                    with self.mutex:self.sessions.pop(token,None)
                    cookie=f'neon_session=; HttpOnly; SameSite=Strict; Path={os.environ.get("NEON_BASE_PATH","/")}; Max-Age=0'
                    if self.cookie_secure:cookie+='; Secure'
                    self.reply(h,200,dict(ok=True),{'Set-Cookie':cookie});return True
                if path=='/api/admin/articles':
                    with lock(self.root):item=save_article(self.root,self.body(h,100000))
                    self.reply(h,200,dict(ok=True,article=item));return True
                if path=='/api/admin/image':
                    from email.parser import BytesParser
                    from email.policy import default
                    from PIL import Image
                    import io,uuid
                    length=int(h.headers.get('Content-Length','0'))
                    if not 0<length<=3000000:raise ValueError('Obrázek je příliš velký.')
                    raw=h.rfile.read(length);message=BytesParser(policy=default).parsebytes(('Content-Type: '+h.headers.get('Content-Type','')+'\r\n\r\n').encode()+raw)
                    part=next((p for p in message.iter_parts() if p.get_content_disposition()=='form-data' and p.get_filename()),None)
                    if part is None:raise ValueError('Chybí obrázek.')
                    im=Image.open(io.BytesIO(part.get_payload(decode=True)))
                    if im.width*im.height>20000000:raise ValueError('Obrázek má příliš velké rozlišení.')
                    im.load();im=im.convert('RGB');im.thumbnail((1600,1200))
                    folder=self.root/'site/uploads/articles';folder.mkdir(parents=True,exist_ok=True)
                    name=uuid.uuid4().hex+'.jpg';im.save(folder/name,quality=85)
                    self.reply(h,200,dict(url='uploads/articles/'+name));return True
                if path=='/api/admin/overrides':
                    body=self.body(h)
                    if not isinstance(body.get('revision'),int):raise ValueError('Chybí verze opravy.')
                    with lock(self.root):
                        overrides=edit(self.root,body.get('profile_id'),body.get('values'),body['revision'])
                    self.reply(h,200,dict(ok=True,revision=overrides['revision']));return True
            self.reply(h,404,dict(error='Neznámá operace.'))
        except (ValueError,TypeError,json.JSONDecodeError) as exc:self.reply(h,400,dict(error=str(exc)))
        except (FileExistsError,BlockingIOError) as exc:self.reply(h,409,dict(error='Právě probíhá import nebo se údaje změnily. Obnovte seznam a zkuste uložit znovu.'))
        except FileNotFoundError:self.reply(h,503,dict(error='Import prvního vydání ještě není dokončený.'))
        except Exception:
            LOG.exception('Chyba administrace');self.reply(h,500,dict(error='Změnu se nepodařilo uložit.'))
        return True
