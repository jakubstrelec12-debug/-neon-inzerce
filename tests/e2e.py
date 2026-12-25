"""Browser verification on a disposable copy of the real imported catalogue."""
import json
import os
from pathlib import Path
import secrets
import shutil
import sys
import tempfile
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from neon.admin import AdminAPI
from neon.editorial import publish
from neon.server import Handler


def run():
    output=ROOT/'test-results';output.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='neon-e2e-') as tmp:
        temporary=Path(tmp);shutil.copytree(ROOT/'site',temporary/'site')
        base_path=ROOT/'state/catalog-base.json'
        base=json.loads((base_path if base_path.exists() else ROOT/'site/catalog.json').read_text())
        publish(temporary,base)
        password=secrets.token_urlsafe(24)
        class TestHandler(Handler):
            def log_message(self,*args):pass
        TestHandler.admin=AdminAPI(temporary,password=password,cookie_secure=False)
        server=ThreadingHTTPServer(('127.0.0.1',0),partial(TestHandler,directory=str(temporary/'site')))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f'http://127.0.0.1:{server.server_port}'
        errors=[]
        try:
            with sync_playwright() as p:
                launch=dict(headless=True)
                if os.environ.get('NEON_TEST_CHROMIUM'):
                    launch.update(executable_path=os.environ['NEON_TEST_CHROMIUM'],args=['--no-sandbox','--disable-dev-shm-usage','--single-process','--no-zygote'])
                browser=p.chromium.launch(**launch)
                context=browser.new_context(viewport={'width':390,'height':844},is_mobile=True,has_touch=True)
                page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(url+'/#firmy');page.locator('.firm').first.wait_for()
                for width in [320,390,1280]:
                    page.set_viewport_size({'width':width,'height':844})
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),f'Overflow at {width}'
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(output/'neon-mobil.png'),full_page=False)
                assert page.locator('.app-navigation').evaluate('(el)=>getComputedStyle(el).position')=='fixed'
                nav=page.locator('.app-navigation').bounding_box();assert nav['y']+nav['height']<=845
                expect(page.locator('.app-navigation a')).to_have_count(5)
                page.locator('[data-filters-open]').click()
                page.screenshot(path=str(output/'neon-filtry-app.png'),full_page=False)
                page.locator('#category').select_option('remeslnici')
                expect(page.locator('#sub')).to_be_enabled()
                page.get_by_role('button',name='Zobrazit výsledky',exact=True).click()
                expect(page.locator('#filter-sheet')).not_to_be_visible()
                page.locator('[data-filters-open]').click()
                page.locator('[data-reset]').click()
                june=next(p for p in base['profiles'] if any(a['issue']=='2026-06' for a in p['ads']))
                page.locator('[data-filters-open]').click()
                page.locator('#issue').select_option('2026-06')
                expect(page.locator('.firm').first).to_be_visible()
                page.locator('[data-reset]').click()
                # Direct lookup of a real imported contact.
                searchable=next(p for p in base['profiles'] if any(a['contacts']['phones'] for a in p['ads']))
                number=next(a['contacts']['phones'][0] for a in searchable['ads'] if a['contacts']['phones'])
                page.locator('#search').fill(number)
                expect(page.locator('.firm').first).to_be_visible()
                page.locator('.firm-title').first.click();page.locator('.history-row').first.wait_for()
                expect(page.locator('#app-back')).to_be_visible()
                page.locator('[data-save]').click()
                page.locator('[data-save][aria-pressed="true"]').wait_for()
                page.locator('[data-nav="ulozene"]').click()
                page.locator('.firm').first.wait_for()
                expect(page.locator('.firm').first).to_be_visible()
                page.locator('.app-menu summary').click()
                page.locator('.app-menu [data-nav="vydani"]').click()
                page.locator('.issue-card').first.wait_for()
                expect(page.locator('.issue-card')).to_have_count(len(base['issues']))
                page.locator('a[href="#vydani/2026-06"]').click()
                expect(page.locator('.page-card')).to_have_count(next(i['page_count'] for i in base['issues'] if i['id']=='2026-06'))
                page.locator('.page-card').first.click();page.locator('.ad-image').wait_for()
                page.goto(url+'/admin/')
                page.locator('#password').fill(password);page.locator('button[type="submit"]').click()
                page.locator('[data-edit]').first.wait_for();page.locator('[data-edit]').first.click()
                page.locator('#name').fill('Redakčně opravená firma')
                page.locator('#featured-enabled').check()
                page.locator('#phones').fill('777 999 888')
                page.locator('#emails').fill('redakce@example.cz')
                page.locator('#webs').fill('https://example.cz')
                page.locator('#edit-form button[type="submit"]').click()
                page.get_by_text('Uloženo. Oprava je zveřejněná.',exact=True).wait_for()
                page.screenshot(path=str(output/'neon-administrace.png'),full_page=False)
                page.goto(url+'/#firmy');page.locator('#search').fill('Redakčně opravená firma')
                page.get_by_role('link',name='Redakčně opravená firma',exact=True).wait_for()
                page.locator('.firm-title').click()
                expect(page.locator('a[href="tel:+420777999888"]').first).to_be_visible()
                expect(page.get_by_role('heading',name='Kontakt upravený redakcí',exact=True)).to_be_visible()
                page.goto(url+'/#domu');page.get_by_role('link',name='Redakčně opravená firma',exact=True).wait_for()
                expect(page.locator('.current-edition')).to_be_visible()
                latest=max(i['id'] for i in base['issues'])
                expect(page.get_by_role('link',name='Číst vydání',exact=True)).to_have_attribute('href',f'#strana/{latest}/1')
                for width in [320,390,1280]:
                    page.set_viewport_size({'width':width,'height':844})
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'),f'Home overflow at {width}'
                page.set_viewport_size({'width':390,'height':844})
                page.screenshot(path=str(output/'neon-domu-app.png'),full_page=False)
                page.get_by_role('link',name='Číst vydání',exact=True).click();page.locator('.page-view').wait_for()
                expect(page.locator('.app-navigation a[data-nav="vydani"]')).to_have_attribute('aria-current','page')
                page.locator('.app-navigation a[data-nav="vydani"]').click();page.locator('.issue-card').first.wait_for()
                page.goto(url+'/#domu');page.locator('.current-edition').wait_for()
                page.get_by_role('link',name='Články',exact=True).click();page.locator('.article-card').first.wait_for()
                page.locator('.article-card').first.click();page.locator('.print-source').wait_for()
                page.goto(url+'/admin/#clanky');page.get_by_role('button',name='Nový článek',exact=True).click()
                page.locator('#article-title').fill('Testovací vlastní článek')
                page.locator('#article-body').fill('Text vlastního článku pro test publikování.')
                page.locator('#save-article').click();page.get_by_text('Článek uložen.',exact=True).wait_for()
                page.goto(url+'/#clanky');page.locator('#article-search').fill('Testovací vlastní článek');expect(page.locator('.article-card')).to_have_count(0)
                page.goto(url+'/admin/#clanky');page.get_by_role('heading',name='Testovací vlastní článek',exact=True).locator('..').get_by_role('button',name='Upravit článek').click()
                page.locator('#article-status').select_option('published');page.locator('#save-article').click();page.get_by_text('Článek uložen.',exact=True).wait_for()
                page.goto(url+'/#clanky');page.locator('#article-search').fill('Testovací vlastní článek');expect(page.locator('.article-card')).to_have_count(1)
                assert not errors,errors
                browser.close()
            print('PASS: responsive 320/390/1280px, categories, June archive, contact search, firm detail, saved firms, pages, admin login, editorial save, public correction; no JavaScript errors.')
        finally:
            server.shutdown();server.server_close();thread.join()


if __name__=='__main__':run()
