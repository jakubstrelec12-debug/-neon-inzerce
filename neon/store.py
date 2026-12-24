"""Append-only edition revisions and atomic catalogue publication."""
import copy
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from .model import same_company, taxonomy, uid


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def load(path):
    if not path.exists(): return {'schema': 1, 'issues': {}, 'checked_at': None}
    state = json.loads(path.read_text())
    if state.get('schema') != 1: raise ValueError('Nepodporovaná verze stavu importu.')
    return state


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    try:
        with temporary.open('w') as f:
            json.dump(value, f, ensure_ascii=False, separators=(',', ':'))
            f.flush(); os.fsync(f.fileno())
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def add_revision(state, issue, revision):
    updated = copy.deepcopy(state)
    current = updated['issues'].setdefault(issue['id'], {**issue, 'revisions': []})
    if not any(r['sha256'] == revision['sha256'] for r in current['revisions']):
        current['revisions'].append(revision)
    else:
        existing=next(r for r in current['revisions'] if r['sha256']==revision['sha256'])
        if existing.get('extractor_version')!=revision.get('extractor_version'):
            history=existing.get('extraction_history',[])+[dict(imported_at=existing['imported_at'],extractor_version=existing.get('extractor_version'))]
            existing.clear();existing.update(revision,extraction_history=history)
    current['current_sha256'] = revision['sha256']
    current['http'] = revision.get('http', {})
    return updated


def catalogue(state, discovered=None):
    profiles = []; documents = []; issues = []
    registry = state.setdefault('profile_registry', {})
    for issue in sorted(state['issues'].values(), key=lambda x:x['id']):
        # A corrected PDF supersedes the earlier one in search, without deleting its revision.
        revision = next(r for r in issue['revisions'] if r['sha256'] == issue['current_sha256'])
        issues.append({k: issue[k] for k in ('id','year','month','url')} |
                      dict(page_count=len(revision['pages']), revisions=len(issue['revisions']),
                           imported_at=revision['imported_at'], sha256=revision['sha256']))
        for page in revision['pages']:
            documents.append({**page, 'issue':issue['id'], 'source_url':issue['url']})
        for record in revision['records']:
            entry = {**record, 'issue':issue['id'], 'source_url':issue['url']}
            if entry['kind'] != 'company': continue
            match = next((p for p in profiles if any(same_company(entry, a) for a in p['ads'])), None)
            if match is None:
                previous = next((identity for identity, signature in registry.items()
                                 if same_company(entry, signature)), None)
                match = {'id':previous or uid('company', entry['id']), 'ads':[]}
                # Backfilling older issues must not change existing profile IDs or editorial corrections.
                existing = next((p for p in profiles if p['id'] == match['id']), None)
                if existing is not None:
                    match = existing
                else:
                    profiles.append(match)
                registry[match['id']] = {'name':entry['name'], 'contacts':entry['contacts']}
            match['ads'].append(entry)
    for profile in profiles:
        profile['ads'].sort(key=lambda x:(x['issue'], x['page']), reverse=True)
        latest = profile['ads'][0]
        profile.update({k: latest[k] for k in ('name','contacts','image','thumbnail','confidence')})
        profile['last_seen'] = latest['issue']
        profile['categories'] = sorted({c for a in profile['ads'] for c in a['categories']})
        profile['subcategories'] = sorted({c for a in profile['ads'] for c in a['subcategories']})
        profile['places'] = sorted({c for a in profile['ads'] for c in a['places']})
        profile['search_text'] = '\n'.join(a['text'] for a in profile['ads'])
    classifieds = []
    for issue in state['issues'].values():
        r = next(r for r in issue['revisions'] if r['sha256'] == issue['current_sha256'])
        classifieds.extend({**a,'issue':issue['id'],'source_url':issue['url']} for a in r['records'] if a['kind']=='classified')
    return dict(schema=1, generated_at=now(), checked_at=state.get('checked_at'), source='https://www.neon-jh.cz/',
                taxonomy=taxonomy(), issues=sorted(issues,key=lambda x:x['id'],reverse=True),
                discovered_issues=discovered or [], profiles=sorted(profiles,key=lambda x:x['last_seen'],reverse=True),
                classifieds=classifieds, pages=documents,
                status=dict(imported_issues=len(issues), discovered_issues=len(discovered or issues)))

