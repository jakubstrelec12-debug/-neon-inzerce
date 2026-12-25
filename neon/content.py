"""Printed article discovery and independent editorial articles."""
import copy
from datetime import date,datetime
from zoneinfo import ZoneInfo
import json
from pathlib import Path
import re
import uuid
from .model import fold,contacts
from .store import atomic_json


def printed_articles(base):
    result=[]
    for p in base.get('pages',[]):
        text=p.get('text','');lines=[re.sub(r'^[|•*—\s]+','',x).strip() for x in text.splitlines() if x.strip()]
        if not lines or len(text)<1800:continue
        if len(lines[0])<5 and len(lines)>1:lines=lines[1:]
        prefix=text[:600];chars=[c for c in prefix if c.isalpha()]
        if any(contacts(prefix).values()) or not chars or sum(c.isupper() for c in chars)/len(chars)>.16:continue
        if any(s in fold(prefix) for s in ['cenova kalkulace','pozadujeme','hleda:','pracovni pozice','tajenka','krizovk']):continue
        first=' '.join(lines[:3]);normal=fold(first)
        if any(s in normal for s in ['radkova inzerce','kulturni akce','krizovk','pf 202','poukaz','prodejna','autoservis','horoskop','vse pro nejkrasnejsi']):continue
        letters=[c for c in '\n'.join(lines[:35]) if c.isalpha()]
        if not letters or sum(c.islower() for c in letters)/len(letters)<.67:continue
        if len(re.findall(r'[.!?][\s“”]',text))<7:continue
        title=lines[0]
        for extra in lines[1:3]:
            if len(extra)<=45 and ((len(title)<14 and not re.search(r'[.!?]',extra)) or title.endswith('—') or extra[:1].islower()):title+=' '+extra
            else:break
        if not 7<=len(title)<=130:continue
        result.append(dict(id=f"print-{p['issue']}-{p['page']}",title=title,excerpt=f"Čtení z Neonu {int(p['issue'][5:])}/{p['issue'][:4]}. Původní článek najdete na straně {p['page']}.",body='',photo='',status='published',source='print',source_issue=p['issue'],page=p['page'],image=p['image'],source_url=p['source_url'],published_at=p['issue']+'-01',revision=0))
    return result


def merged_articles(base,stored,public=False):
    items={a['id']:a for a in printed_articles(base)}
    for key,value in stored.items():items[key]={**items.get(key,{}),**value}
    result=list(items.values())
    if public:result=[a for a in result if a['status']=='published' and a['published_at']<=datetime.now(ZoneInfo('Europe/Prague')).date().isoformat()]
    return sorted(result,key=lambda a:(a.get('published_at',''),a['id']),reverse=True)


def load_articles(root):
    p=Path(root)/'state/articles.json'
    return json.loads(p.read_text()) if p.exists() else {}


def validate_article(values,previous=None):
    if not isinstance(values,dict):raise ValueError('Neplatný článek.')
    out={**(previous or {})}
    for key,limit in [('title',160),('excerpt',500),('body',50000),('photo',300)]:
        v=values.get(key,out.get(key,''))
        if not isinstance(v,str) or len(v)>limit:raise ValueError('Příliš dlouhé nebo neplatné pole článku.')
        out[key]=v.strip()
    if not out['title']:raise ValueError('Doplňte název článku.')
    if out['photo'] and not re.fullmatch(r'/?uploads/articles/[a-zA-Z0-9._-]+\.(jpg|png|webp)',out['photo']):raise ValueError('Neplatný obrázek článku.')
    status=values.get('status',out.get('status','draft'))
    if status not in ['draft','published','hidden']:raise ValueError('Neplatný stav článku.')
    out['status']=status
    stamp=values.get('published_at',out.get('published_at',datetime.now(ZoneInfo('Europe/Prague')).date().isoformat()))
    try:date.fromisoformat(stamp)
    except (ValueError,TypeError):raise ValueError('Neplatné datum článku.')
    out['published_at']=stamp
    if status=='published' and out.get('source')!='print' and not out['body']:raise ValueError('Před zveřejněním doplňte text článku.')
    return out


def save_article(root,body):
    root=Path(root);base=json.loads((root/'state/catalog-base.json').read_text());stored=load_articles(root)
    identity=body.get('id');previous=next((a for a in merged_articles(base,stored) if a['id']==identity),None)
    if identity and previous is None:raise ValueError('Článek nebyl nalezen.')
    if body.get('revision')!=(previous or {}).get('revision',0):raise FileExistsError('Článek mezitím změnil někdo jiný.')
    item=validate_article(body.get('values'),previous)
    item.update(id=identity or 'web-'+uuid.uuid4().hex,source=(previous or {}).get('source','web'),revision=(previous or {}).get('revision',0)+1)
    stored[item['id']]=item;atomic_json(root/'state/articles.json',stored)
    from .editorial import publish
    publish(root,base)
    return item
