"""One-command import, safe retries, persistent history, no editorial upload."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import fcntl
import hashlib
import json
import logging
from pathlib import Path
import re
import fitz
from . import source
from .model import categorize, confirmed_contacts, contacts, fold, infer_name, places, uid
from .ocr import ocr_page, recognize, require_ocr
from .store import add_revision, atomic_json, catalogue, load, now
from .editorial import publish

LOG = logging.getLogger('neon')
EXTRACTOR_VERSION='0.2.0'


@contextmanager
def lock(root):
    with (root / '.sync.lock').open('w') as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try: yield
        finally: fcntl.flock(f, fcntl.LOCK_UN)


def process_page(pdf_path, number, issue_id, digest, media, language):
    # Keep media immutable across extraction upgrades as well as PDF replacements.
    stem = f'{issue_id}-{digest[:12]}-e{EXTRACTOR_VERSION.replace(".", "")}-p{number:02}'
    page_image, page_thumb = media/f'{stem}.webp', media/f'{stem}-thumb.webp'
    with fitz.open(pdf_path) as document:
        image, text, quality, boxes = ocr_page(document[number-1], language, page_image, page_thumb)
    records = []
    all_text = [text]
    for index, box in enumerate(boxes):
        region = image.crop(box)
        first, conf_a = recognize(region, language, 6)
        all_text.append(first)
        candidates = contacts(first)
        second, conf_b = recognize(region, language, 11)
        all_text.append(second)
        # Large type on full-page adverts may be classified as graphics. Retry small
        # overlapping horizontal bands before giving up, retaining the whole source region.
        if not any(candidates.values()) and not any(contacts(second).values()) and region.height>700:
            chunks=[]
            for start,end in ((0,.40),(.30,.70),(.60,1),(.80,1)):
                strip=region.crop((0,int(region.height*start),region.width,int(region.height*end)))
                a,qa=recognize(strip,language,6);b,qb=recognize(strip,language,11)
                if any(contacts(a).values()) or any(contacts(b).values()):chunks.append((a,b,qa,qb))
            if chunks:
                first+='\n'+'\n'.join(x[0] for x in chunks);second+='\n'+'\n'.join(x[1] for x in chunks)
                conf_a=max(conf_a,max(x[2] for x in chunks));conf_b=max(conf_b,max(x[3] for x in chunks))
                candidates=contacts(first);all_text.extend([first,second])
        if not any(candidates.values()) and not any(contacts(second).values()):continue
        safe = confirmed_contacts(first, second)
        confidence = min(conf_a, conf_b)
        if confidence < 65:
            safe = dict(phones=[],emails=[],webs=[])
        # Mixed columns stay searchable as original pages; never invent a company for a whole list.
        multiple = len(candidates['phones']) > 4 or len(re.findall(r'\b(?:prodam|koupim|pronajmu|daruji)\b',fold(first))) > 3
        if multiple: continue
        name = infer_name(first, candidates)
        is_classified = bool(re.match(r'^[^\w]*(?:prodam|koupim|pronajmu|daruji|prodej)\b', fold(first)))
        # Publisher footer is not an advertiser.
        if set(candidates['emails']) == {'neon@rain-tiskarna.cz'} and len(first)<200: continue
        filename = f'{stem}-r{index:02}.webp'
        region.save(media/filename, format='WEBP', quality=87)
        thumb_name = f'{stem}-r{index:02}-thumb.webp'
        thumb=region.copy();thumb.thumbnail((250,200));thumb.save(media/thumb_name,format='WEBP',quality=78)
        cats = categorize(first)
        records.append(dict(id=uid(issue_id,digest,number,index), kind='classified' if is_classified else 'company',
                            name=name, text=first, contacts=safe, contact_status='ocr_agreement' if any(safe.values()) else 'image_only',
                            confidence=confidence, candidates=candidates, categories=sorted({c[0] for c in cats}),
                            subcategories=sorted({c[1] for c in cats}), places=places(first), page=number,
                            image=f'media/{filename}',thumbnail=f'media/{thumb_name}',bbox=list(box)))
    page_text = '\n'.join(dict.fromkeys(t for t in all_text if t.strip()))
    cats=categorize(page_text)
    return dict(page=number, image=f'media/{page_image.name}', thumbnail=f'media/{page_thumb.name}',
                text=page_text, categories=sorted({x[0] for x in cats}), subcategories=sorted({x[1] for x in cats}),
                places=places(page_text)), records


def import_pdf(path, issue, media, language='ces+eng', workers=2):
    with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
    with fitz.open(path) as document:
        count=len(document)
        if document.is_encrypted or not 1<=count<=150: raise ValueError('PDF je šifrované nebo má neplatný počet stran.')
    LOG.info('Zpracovávám %s: %s stran', issue['id'], count)
    pages=[];records=[]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        pending=[pool.submit(process_page,path,n,issue['id'],digest,media,language) for n in range(1,count+1)]
        for future in as_completed(pending):
            page, items=future.result();pages.append(page);records.extend(items)
            LOG.info('%s strana %d/%d: %d výřezů',issue['id'],page['page'],count,len(items))
    if len(pages)!=count: raise ValueError('Chybí stránky; vydání nebylo publikováno.')
    if not any(p['text'].strip() for p in pages): raise ValueError('OCR nevrátilo žádný text; vydání nebylo publikováno.')
    return dict(sha256=digest, imported_at=now(), pages=sorted(pages,key=lambda x:x['page']),
                records=sorted(records,key=lambda x:(x['page'],x['id'])), complete=True, extractor_version=EXTRACTOR_VERSION)


def sync(root, max_issues=2, selected=None, recheck_all=False, workers=2, language='ces+eng'):
    root=Path(root);state_path=root/'state/state.json';media=root/'site/media';cache=root/'.cache'
    media.mkdir(parents=True,exist_ok=True);cache.mkdir(parents=True,exist_ok=True)
    require_ocr(language)
    with lock(root), source.client() as c:
        state=load(state_path)
        editions=source.discover(source.request(c,source.HOME).text)
        if not editions: raise ValueError('Na webu nebylo nalezeno žádné vydání; dosavadní data zůstala zachována.')
        pending=[e for e in editions if e['id'] not in state['issues']]
        if selected:
            missing=set(selected)-{e['id'] for e in editions}
            if missing: raise ValueError(f'Požadovaná vydání nejsou na webu: {missing}')
            pending=[e for e in editions if e['id'] in selected]
        elif recheck_all:
            pending=editions
        elif editions[0]['id'] in state['issues']:
            pending=[editions[0]]+pending
        processed=0;failures=[]
        for issue in pending:
            if processed>=max_issues: break
            previous=state['issues'].get(issue['id'],{})
            path=cache/f"{issue['id']}.pdf"
            try:
                previous_revision=next((r for r in previous.get('revisions',[]) if r['sha256']==previous.get('current_sha256')),None)
                upgrade=previous_revision and previous_revision.get('extractor_version')!=EXTRACTOR_VERSION
                http=source.download_pdf(c,issue['url'],path,None if upgrade else previous.get('http'))
                if http is None:
                    LOG.info('%s beze změny',issue['id']);continue
                with path.open('rb') as f: digest=hashlib.file_digest(f,'sha256').hexdigest()
                if digest==previous.get('current_sha256') and not upgrade:
                    LOG.info('%s shodný obsah',issue['id']);continue
                revision=import_pdf(path,issue,media,language,workers);revision['http']=http
                candidate=add_revision(state,issue,revision)
                # Publish only a complete edition. Both writes use atomic rename.
                generated=catalogue(candidate,editions)
                atomic_json(state_path,candidate)
                state=candidate
                publish(root,generated)
                processed+=1
            except Exception as exc:
                LOG.exception('Vydání %s nebylo aktualizováno',issue['id']);failures.append(dict(issue=issue['id'],error=str(exc)))
        state['checked_at']=now();generated=catalogue(state,editions);atomic_json(state_path,state)
        publish(root,generated)
        report=dict(checked_at=state['checked_at'], imported=processed, available=len(editions),
                    stored=len(state['issues']), failures=failures)
        atomic_json(root/'state/last-run.json',report)
        LOG.info('Výsledek: %s',json.dumps(report,ensure_ascii=False))
        if failures: raise RuntimeError(f'{len(failures)} vydání se nepodařilo zpracovat; starší data zůstala dostupná.')
        return report


def main():
    parser=argparse.ArgumentParser(description='Automaticky převzít aktuální Neon a doplnit archiv z webu.')
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--max-issues',type=int,default=2)
    parser.add_argument('--issues',nargs='+',help='Např. 2026-06 2026-12; URL se vždy zjistí z webu.')
    parser.add_argument('--recheck-all',action='store_true')
    parser.add_argument('--workers',type=int,default=2)
    parser.add_argument('--language',default='ces+eng')
    args=parser.parse_args()
    if args.max_issues<1 or not 1<=args.workers<=8: parser.error('Neplatný počet vydání nebo procesů.')
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    sync(args.root,args.max_issues,args.issues,args.recheck_all,args.workers,args.language)


if __name__=='__main__': main()
