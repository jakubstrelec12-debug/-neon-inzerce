"""Fail deployment if a generated catalogue references missing or unsafe media."""
import json
from pathlib import Path
import re


def validate(root):
    site=Path(root)/'site'
    data=json.loads((site/'catalog.json').read_text())
    assert data['schema']==1
    issues={i['id']:i for i in data['issues']}
    assert len(issues)==len(data['issues']), 'Duplicitní vydání'
    for issue in issues.values():
        pages=[p['page'] for p in data['pages'] if p['issue']==issue['id']]
        assert sorted(pages)==list(range(1,issue['page_count']+1)), f"Neúplné stránky {issue['id']}"
    entries=data['pages']+data['classifieds']+[a for p in data['profiles'] for a in p['ads']]
    for item in entries:
        assert item['issue'] in issues
        for key in ('image','thumbnail'):
            value=item[key]
            assert re.fullmatch(r'media/[a-zA-Z0-9._-]+\.(webp|jpg|png)',value), value
            assert (site/value).is_file(), value
        if 'contacts' in item:
            assert all(re.fullmatch(r'[2-9]\d{8}',p) for p in item['contacts']['phones'])
    return dict(issues=len(issues), pages=len(data['pages']), profiles=len(data['profiles']))


if __name__=='__main__':
    print(validate(Path(__file__).resolve().parents[1]))
