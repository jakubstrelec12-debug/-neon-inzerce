import copy
import json
from pathlib import Path
import tempfile
import threading
import unittest
import httpx
from neon.admin import AdminAPI
from neon.editorial import apply_overrides,edit,publish,load_overrides,validate_patch
from neon.server import Handler
from neon.store import add_revision,atomic_json,catalogue,load
from http.server import ThreadingHTTPServer
from functools import partial
from test_core import record


def sample():
    ad=record();ad.update(issue='2026-06',source_url='https://www.neon-jh.cz/Neon_06_2026.pdf')
    return dict(schema=1,profiles=[dict(id='company1',name=ad['name'],contacts=ad['contacts'],places=ad['places'],
                categories=ad['categories'],subcategories=ad['subcategories'],last_seen='2026-06',ads=[ad],
                image=ad['image'],thumbnail=ad['thumbnail'])])


class EditorialTests(unittest.TestCase):
    def test_corrections_survive_next_automatic_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=sample();publish(tmp,base)
            edit(tmp,'company1',dict(name='Opravená firma',contacts=dict(phones=['+420 777 999 888'],emails=[],webs=[])),0)
            newer=copy.deepcopy(base);newer['profiles'][0]['name']='Znovu chybné OCR'
            publish(tmp,newer)
            result=json.loads((Path(tmp)/'site/catalog.json').read_text())
            self.assertEqual(result['profiles'][0]['name'],'Opravená firma')
            self.assertEqual(result['profiles'][0]['ads'][0]['contacts']['phones'],['777999888'])
            self.assertEqual(base['profiles'][0]['name'],'Firma Test')

    def test_optimistic_lock_prevents_lost_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            publish(tmp,sample());edit(tmp,'company1',dict(name='První oprava'),0)
            with self.assertRaises(FileExistsError):edit(tmp,'company1',dict(name='Druhá oprava'),0)
            self.assertEqual(load_overrides(tmp)['profiles']['company1']['name'],'První oprava')

    def test_merge_and_hide_are_reversible(self):
        base=sample();other=copy.deepcopy(base['profiles'][0]);other['id']='company2';other['ads'][0]['id']='ad2';base['profiles'].append(other)
        overrides=dict(revision=1,profiles={'company1':dict(merged_into='company2')})
        merged=apply_overrides(base,overrides)
        self.assertEqual(len(merged['profiles']),1);self.assertEqual(len(merged['profiles'][0]['ads']),2)
        overrides['profiles']['company1']['merged_into']=None
        self.assertEqual(len(apply_overrides(base,overrides)['profiles']),2)
        overrides['profiles']['company1']['hidden']=True
        self.assertEqual(len(apply_overrides(base,overrides)['profiles']),1)

    def test_merge_cycles_rejected(self):
        base=sample();other=copy.deepcopy(base['profiles'][0]);other['id']='company2';base['profiles'].append(other)
        with self.assertRaises(ValueError):
            validate_patch('company1',dict(merged_into='company2'),base,dict(profiles={'company2':dict(merged_into='company1')}))

    def test_profile_id_stable_when_older_issue_is_backfilled(self):
        state=load(Path('/nonexistent'))
        def issue(month):return dict(id=f'2026-{month:02}',month=month,year=2026,url='https://www.neon-jh.cz/a.pdf')
        def rev(key):return dict(sha256=key,imported_at='today',http={},records=[{**record(),'id':key}],pages=[])
        state=add_revision(state,issue(12),rev('december'));first=catalogue(state)['profiles'][0]['id']
        state=add_revision(state,issue(6),rev('june'));second=catalogue(state)['profiles'][0]['id']
        self.assertEqual(first,second)

    def test_invalid_contact_rejected(self):
        with self.assertRaises(ValueError):validate_patch('company1',dict(contacts=dict(phones=['123'],emails=[],webs=[])),sample(),dict(profiles={}))

    def test_api_requires_login_origin_csrf_and_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            publish(tmp,sample())
            class TestHandler(Handler):
                def log_message(self,*args):pass
            TestHandler.admin=AdminAPI(tmp,password='test-only-password',cookie_secure=False)
            server=ThreadingHTTPServer(('127.0.0.1',0),partial(TestHandler,directory=str(Path(tmp)/'site')))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            origin=f'http://127.0.0.1:{server.server_port}'
            try:
                with httpx.Client(base_url=origin,trust_env=False) as c:
                    self.assertEqual(c.get('/api/admin/catalog').status_code,401)
                    self.assertEqual(c.post('/api/admin/login',json=dict(password='test-only-password')).status_code,403)
                    r=c.post('/api/admin/login',headers={'Origin':origin},json=dict(password='test-only-password'))
                    self.assertEqual(r.status_code,200);csrf=r.json()['csrf']
                    self.assertIn('HttpOnly',r.headers['set-cookie'])
                    body=dict(profile_id='company1',revision=0,values=dict(name='Opraveno'))
                    self.assertEqual(c.post('/api/admin/overrides',headers={'Origin':origin},json=body).status_code,403)
                    headers={'Origin':origin,'X-CSRF-Token':csrf}
                    self.assertEqual(c.post('/api/admin/overrides',headers=headers,json=body).status_code,200)
                    self.assertEqual(c.post('/api/admin/overrides',headers=headers,json=body).status_code,409)
                    self.assertEqual(c.post('/api/admin/logout',headers=headers,json={}).status_code,200)
                    self.assertEqual(c.get('/api/admin/catalog').status_code,401)
            finally:server.shutdown();server.server_close();thread.join()


if __name__=='__main__':unittest.main()
