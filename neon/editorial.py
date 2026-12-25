"""Editorial overrides are separate from imported observations and survive future issues."""
import copy
import json
from pathlib import Path
import re
from datetime import date
from .content import merged_articles,load_articles
from .model import EMAIL, taxonomy
from .store import atomic_json, now


def load_overrides(root):
    p=Path(root)/'state/overrides.json'
    return json.loads(p.read_text()) if p.exists() else dict(revision=0,profiles={})


def apply_overrides(base, overrides):
    result=copy.deepcopy(base)
    by_id={p['id']:p for p in result['profiles']}
    for identity, patch in overrides.get('profiles',{}).items():
        profile=by_id.get(identity)
        if not profile:continue
        for field in ('name','places','categories','subcategories'):
            if field in patch:profile[field]=patch[field]
        if 'contacts' in patch:profile['contacts']=copy.deepcopy(patch['contacts'])
        if 'featured' in patch:profile['featured']=copy.deepcopy(patch['featured'])
        for ad in profile['ads']:
            for field in ('name','places','categories','subcategories','contacts'):
                if field in patch:ad[field]=copy.deepcopy(patch[field])
            if 'contacts' in patch:ad['contact_status']='editorial';ad['edited_at']=patch.get('edited_at')
        profile['editorial']=True
        profile['hidden']=patch.get('hidden',False)
    aliases={}
    for identity,patch in overrides.get('profiles',{}).items():
        target=patch.get('merged_into')
        if identity in by_id and target in by_id:
            visited={identity}
            while overrides.get('profiles',{}).get(target,{}).get('merged_into'):
                if target in visited:raise ValueError('Cyklické spojení firem.')
                visited.add(target);target=overrides['profiles'][target]['merged_into']
            if target==identity:raise ValueError('Firmu nelze spojit samu se sebou.')
            if target not in by_id:continue
            merged=by_id[identity];destination=by_id[target]
            destination['ads'].extend(a for a in merged['ads'] if a['id'] not in {x['id'] for x in destination['ads']})
            destination['ads'].sort(key=lambda a:a['issue'],reverse=True)
            destination['last_seen']=max(destination['last_seen'],merged['last_seen'])
            merged['hidden']=True;aliases[identity]=target
    result['profiles']=[p for p in result['profiles'] if not p.get('hidden')]
    result['aliases']=aliases
    result['editorial_revision']=overrides.get('revision',0)
    result['articles']=merged_articles(base,{},public=True)
    return result


def validate_patch(profile_id, values, base, overrides):
    ids={p['id'] for p in base['profiles']}
    if profile_id not in ids:raise ValueError('Firma nebyla nalezena.')
    if not isinstance(values,dict):raise ValueError('Neplatná oprava.')
    supported={'name','contacts','places','categories','subcategories','hidden','merged_into','featured'}
    if set(values)-supported:raise ValueError('Nepodporované pole opravy.')
    result={}
    if 'featured' in values:
        f=values['featured']
        if not isinstance(f,dict) or not isinstance(f.get('enabled'),bool):raise ValueError('Neplatné zvýraznění.')
        for key in ['start','end']:
            if f.get(key):
                try:date.fromisoformat(f[key])
                except (ValueError,TypeError):raise ValueError('Neplatné datum zvýraznění.')
        if f.get('start') and f.get('end') and f['start']>f['end']:raise ValueError('Konec musí následovat po začátku.')
        if f.get('label','Zvýrazněná firma') not in ['Zvýrazněná firma','Placené zvýraznění','Partner Neonu','Pravidelný inzerent']:raise ValueError('Neplatné označení zvýraznění.')
        if not isinstance(f.get('order',0),int) or not 0<=f.get('order',0)<=100:raise ValueError('Pořadí musí být 0 až 100.')
        result['featured']={k:f.get(k,d) for k,d in [('enabled',False),('start',''),('end',''),('order',0),('label','Zvýrazněná firma')]}
    if 'name' in values:
        if not isinstance(values['name'],str) or not 1<=len(values['name'].strip())<=150:raise ValueError('Název musí mít 1 až 150 znaků.')
        result['name']=values['name'].strip()
    for field in ('places','categories','subcategories'):
        if field in values:
            v=values[field]
            if not isinstance(v,list) or len(v)>30 or any(not isinstance(x,str) or not 1<=len(x)<=100 for x in v):raise ValueError('Neplatný seznam.')
            result[field]=sorted(set(v))
    known=taxonomy()
    if set(result.get('categories',[]))-{c['id'] for c in known}:raise ValueError('Neplatná kategorie.')
    if set(result.get('subcategories',[]))-{s['id'] for c in known for s in c['children']}:raise ValueError('Neplatná podkategorie.')
    if 'contacts' in values:
        v=values['contacts']
        if not isinstance(v,dict) or set(v)!={'phones','emails','webs'}:raise ValueError('Neplatné kontakty.')
        if any(not isinstance(a,list) or len(a)>10 or any(not isinstance(x,str) or len(x)>200 for x in a) for a in v.values()):raise ValueError('Neplatné kontakty.')
        normalized=dict(phones=[],emails=[],webs=[])
        for number in v['phones']:
            n=re.sub(r'[\s.\-()]','',number).removeprefix('+420').removeprefix('00420')
            if not re.fullmatch(r'[2-9]\d{8}',n):raise ValueError('Telefon musí mít 9 číslic.')
            normalized['phones'].append(n)
        for email in v['emails']:
            if not EMAIL.fullmatch(email):raise ValueError('Neplatný e-mail.')
            normalized['emails'].append(email.lower())
        for web in v['webs']:
            from urllib.parse import urlsplit
            u=urlsplit(web if web.startswith(('https://','http://')) else 'https://'+web)
            if u.scheme not in ('http','https') or not u.hostname or '.' not in u.hostname or u.username or u.password:raise ValueError('Neplatná webová adresa.')
            normalized['webs'].append(web)
        result['contacts']={k:sorted(set(v)) for k,v in normalized.items()}
    if 'hidden' in values:
        if not isinstance(values['hidden'],bool):raise ValueError('Neplatná viditelnost.')
        result['hidden']=values['hidden']
    if 'merged_into' in values:
        target=values['merged_into']
        if target and (target not in ids or target==profile_id):raise ValueError('Neplatný cíl spojení.')
        cursor=target;visited={profile_id}
        while cursor:
            if cursor in visited:raise ValueError('Toto spojení by vytvořilo kruh.')
            visited.add(cursor);cursor=overrides.get('profiles',{}).get(cursor,{}).get('merged_into')
        result['merged_into']=target or None
    return result


def publish(root, base):
    root=Path(root)
    atomic_json(root/'state/catalog-base.json',base)
    public=apply_overrides(base,load_overrides(root));public['articles']=merged_articles(base,load_articles(root),public=True)
    atomic_json(root/'site/catalog.json',public)


def edit(root, profile_id, patch, expected_revision):
    """Caller holds the same import lock, so publication cannot overwrite an editorial save."""
    root=Path(root);overrides=load_overrides(root)
    if overrides['revision']!=expected_revision:raise FileExistsError('Údaje mezitím změnil někdo jiný. Načtěte je znovu.')
    base=json.loads((root/'state/catalog-base.json').read_text())
    changes=validate_patch(profile_id,patch,base,overrides)
    overrides['profiles'].setdefault(profile_id,{}).update(changes,edited_at=now())
    overrides['revision']+=1
    # Validate merge graph before persistence.
    public=apply_overrides(base,overrides)
    atomic_json(root/'state/overrides.json',overrides)
    publish(root,base)
    return overrides
