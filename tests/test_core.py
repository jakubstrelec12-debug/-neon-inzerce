import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import httpx
from PIL import Image,ImageDraw
from neon.model import contacts,confirmed_contacts,categorize,places,same_company
from neon.source import discover,download_pdf,allowed
from neon.store import add_revision,atomic_json,catalogue,load
from neon.ocr import regions


def record(name='Firma Test',number='777123456',email='firma@example.cz',web='example.cz'):
    return dict(id='ad1',kind='company',name=name,contacts=dict(phones=[number],emails=[email],webs=[web]),
                categories=['remeslnici'],subcategories=['instalateri'],places=['Jindřichův Hradec'],
                image='media/ad.webp',thumbnail='media/thumb.webp',confidence=90,text='Topenářské práce',page=1)


class CoreTests(unittest.TestCase):
    def test_phone_and_email_not_misclassified_as_web(self):
        found=contacts('tel. +420 777 123 456, 384.361.030; info@gmail.com; www.firma.cz')
        self.assertEqual(found['phones'],['384361030','777123456'])
        self.assertEqual(found['emails'],['info@gmail.com'])
        self.assertEqual(found['webs'],['www.firma.cz'])

    def test_disagreeing_phone_is_not_clickable(self):
        found=confirmed_contacts('777 123 456 www.firma.cz','777 123 458 www.firma.cz')
        self.assertEqual(found['phones'],[])
        self.assertEqual(found['webs'],['www.firma.cz'])

    def test_multiple_categories(self):
        pairs=categorize('Vodoinstalatérské práce, okna a žaluzie')
        self.assertIn(('remeslnici','instalateri'),pairs)
        self.assertIn(('dum-zahrada','okna-dvere'),pairs)
        self.assertIn(('dum-zahrada','stineni'),pairs)

    def test_phone_alone_does_not_merge_different_companies(self):
        self.assertFalse(same_company(record(),record('Jiná firma',email='jina@example.eu',web='jina.eu')))
        self.assertTrue(same_company(record(),record()))

    def test_gmail_domain_is_not_a_website(self):
        self.assertEqual(contacts('kontakt@gmail.com')['webs'],[])

    def test_only_published_neon_pdf_links(self):
        html='<a href="Neon_06_2026.pdf">červen</a><a href="/Neon_12_2026.pdf">prosinec</a><a href="https://evil.cz/Neon_01_2027.pdf">x</a><a href="Neon_13_2026.pdf">x</a>'
        self.assertEqual([x['id'] for x in discover(html)],['2026-12','2026-06'])
        self.assertFalse(allowed('http://www.neon-jh.cz/a.pdf'))
        self.assertFalse(allowed('https://neon-jh.cz@evil.cz/a.pdf'))

    def test_pdf_replacement_preserves_revisions_and_old_months(self):
        state=load(Path('/nonexistent/state.json'))
        june=dict(id='2026-06',year=2026,month=6,url='https://www.neon-jh.cz/Neon_06_2026.pdf')
        december=dict(id='2026-12',year=2026,month=12,url='https://www.neon-jh.cz/Neon_12_2026.pdf')
        rev=dict(sha256='first',pages=[],records=[record()],imported_at='2026-06-01',http={})
        state=add_revision(state,june,rev)
        newer=copy.deepcopy(rev);newer.update(sha256='second',imported_at='2026-12-01');newer['records'][0]['id']='ad2'
        state=add_revision(state,december,newer)
        result=catalogue(state)
        self.assertEqual(len(result['profiles']),1)
        self.assertEqual([a['issue'] for a in result['profiles'][0]['ads']],['2026-12','2026-06'])
        corrected=copy.deepcopy(rev);corrected.update(sha256='corrected');corrected['records'][0]['name']='Opravená firma'
        state=add_revision(state,june,corrected)
        self.assertEqual(len(state['issues']['2026-06']['revisions']),2)
        state=add_revision(state,june,corrected)
        self.assertEqual(len(state['issues']['2026-06']['revisions']),2)
        self.assertEqual(state['issues']['2026-12']['current_sha256'],'second')

    def test_atomic_save_failure_preserves_previous(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'state.json';atomic_json(p,{'good':True})
            with self.assertRaises(TypeError):atomic_json(p,{'bad':object()})
            self.assertEqual(json.loads(p.read_text()),{'good':True})

    def test_download_rejects_non_pdf_and_keeps_old_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'file.pdf';p.write_bytes(b'%PDF-old')
            with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,content=b'<html>error</html>'))) as c:
                with self.assertRaises(ValueError):download_pdf(c,'https://www.neon-jh.cz/Neon_12_2026.pdf',p)
            self.assertEqual(p.read_bytes(),b'%PDF-old')

    def test_download_redirect_is_validated_before_request(self):
        calls=[]
        def respond(req):
            calls.append(str(req.url));return httpx.Response(302,headers={'location':'https://evil.cz/file.pdf'})
        with tempfile.TemporaryDirectory() as tmp,httpx.Client(transport=httpx.MockTransport(respond)) as c:
            with self.assertRaises(ValueError):download_pdf(c,'https://www.neon-jh.cz/file.pdf',Path(tmp)/'x.pdf')
        self.assertEqual(len(calls),1)

    def test_conditional_download(self):
        def respond(req):
            self.assertEqual(req.headers['if-none-match'],'abc');return httpx.Response(304)
        with tempfile.TemporaryDirectory() as tmp,httpx.Client(transport=httpx.MockTransport(respond)) as c:
            self.assertIsNone(download_pdf(c,'https://www.neon-jh.cz/file.pdf',Path(tmp)/'x.pdf',{'etag':'abc'}))

    def test_segmentation_finds_independent_columns(self):
        img=Image.new('RGB',(800,1100),'white');draw=ImageDraw.Draw(img)
        draw.rectangle((30,40,370,1040),fill='red');draw.rectangle((430,40,770,1040),fill='blue')
        boxes=regions(img)
        self.assertEqual(len(boxes),2)
        self.assertLessEqual(boxes[0][2],430)

    def test_places_keep_diacritics(self):
        self.assertIn('Stráž nad Nežárkou',places('Stráž nad Nežárkou'))


if __name__=='__main__':unittest.main()
