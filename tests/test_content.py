import json
from pathlib import Path
import tempfile
import unittest
from neon.content import save_article,merged_articles,load_articles
from neon.editorial import publish,edit
from test_editorial import sample


class ContentTests(unittest.TestCase):
    def test_draft_published_hidden_and_reimport(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=sample();publish(tmp,base)
            item=save_article(tmp,dict(id=None,revision=0,values=dict(title='Vlastní článek',body='Text redakce.',status='draft',published_at='2026-01-01')))
            public=json.loads((Path(tmp)/'site/catalog.json').read_text());self.assertEqual(public['articles'],[])
            item=save_article(tmp,dict(id=item['id'],revision=item['revision'],values=dict(status='published')))
            publish(tmp,base);public=json.loads((Path(tmp)/'site/catalog.json').read_text());self.assertEqual(public['articles'][0]['title'],'Vlastní článek')
            with self.assertRaises(FileExistsError):save_article(tmp,dict(id=item['id'],revision=0,values=dict(title='Cizí souběžná změna')))
            save_article(tmp,dict(id=item['id'],revision=item['revision'],values=dict(status='hidden')))
            self.assertEqual(json.loads((Path(tmp)/'site/catalog.json').read_text())['articles'],[])

    def test_top_is_manual_and_survives_reimport(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=sample();base['profiles'][0]['ads']*=10;publish(tmp,base)
            self.assertNotIn('featured',json.loads((Path(tmp)/'site/catalog.json').read_text())['profiles'][0])
            edit(tmp,'company1',dict(featured=dict(enabled=True,start='2026-01-01',end='2026-12-31',label='Partner Neonu',order=1)),0)
            publish(tmp,base);self.assertTrue(json.loads((Path(tmp)/'site/catalog.json').read_text())['profiles'][0]['featured']['enabled'])

    def test_invalid_date_and_empty_published_article(self):
        with tempfile.TemporaryDirectory() as tmp:
            publish(tmp,sample())
            with self.assertRaises(ValueError):save_article(tmp,dict(id=None,revision=0,values=dict(title='Článek',body='',status='published')))
            with self.assertRaises(ValueError):edit(tmp,'company1',dict(featured=dict(enabled=True,start='2026-12-31',end='2026-01-01')),0)
