(() => {
const fold=v=>String(v||'').normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase();
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Prague',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
const validDate=v=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&!Number.isNaN(Date.parse(v))&&new Date(v+'T12:00:00Z').toISOString().slice(0,10)===v;
function printed(base){return (base.pages||[]).flatMap(p=>{
 const text=p.text||'';let lines=text.split('\n').map(l=>l.replace(/^[|•*—\s]+/,'').trim()).filter(Boolean);if(!lines.length||text.length<1800)return [];
 if(lines[0].length<5&&lines[1])lines=lines.slice(1);
 const prefix=text.slice(0,600),letters=prefix.match(/\p{L}/gu)||[];
 if(/@|(?:www\.|https?:)|(?:[2-9]\d{2})[ .-]?(?:\d{3})[ .-]?(?:\d{3})/.test(prefix)||!letters.length||letters.filter(c=>c===c.toUpperCase()&&c!==c.toLowerCase()).length/letters.length>.16)return [];
 if(['cenova kalkulace','pozadujeme','hleda:','pracovni pozice','tajenka','krizovk'].some(s=>fold(prefix).includes(s)))return [];
 const head=fold(lines.slice(0,3).join(' '));if(['radkova inzerce','kulturni akce','krizovk','pf 202','poukaz','prodejna','autoservis','horoskop','vse pro nejkrasnejsi'].some(s=>head.includes(s)))return [];
 const chars=lines.slice(0,35).join('\n').match(/\p{L}/gu)||[];if(!chars.length||chars.filter(c=>c===c.toLowerCase()&&c!==c.toUpperCase()).length/chars.length<.67||(text.match(/[.!?][\s“”]/g)||[]).length<7)return [];
 let title=lines[0];for(const extra of lines.slice(1,3)){if(extra.length<=45&&((title.length<14&&!/[.!?]/.test(extra))||title.endsWith('—')||/^[a-zá-ž]/.test(extra)))title+=' '+extra;else break;}if(title.length<7||title.length>130)return [];
 return [{id:`print-${p.issue}-${p.page}`,title,excerpt:`Čtení z Neonu ${Number(p.issue.slice(5))}/${p.issue.slice(0,4)}. Původní článek najdete na straně ${p.page}.`,body:'',photo:'',status:'published',source:'print',source_issue:p.issue,page:p.page,image:p.image,source_url:p.source_url,published_at:p.issue+'-01',revision:0}];
});}
function merge(base,stored=[],publicOnly=false){const map=new Map(printed(base).map(a=>[a.id,a]));for(const a of stored)map.set(a.id,{...map.get(a.id),...a});return [...map.values()].filter(a=>!publicOnly||(a.status==='published'&&a.published_at<=today())).sort((a,b)=>b.published_at.localeCompare(a.published_at)||b.id.localeCompare(a.id));}
function article(values,previous={}){
 if(!values||typeof values!=='object'||Array.isArray(values))throw Error('Neplatný článek.');const out={...previous};
 for(const [key,limit] of [['title',160],['excerpt',500],['body',50000],['photo',300]]){const value=values[key]??out[key]??'';if(typeof value!=='string'||value.length>limit)throw Error('Příliš dlouhé nebo neplatné pole článku.');out[key]=value.trim();}
 if(!out.title)throw Error('Doplňte název článku.');if(out.photo&&!/^\/?uploads\/articles\/[a-zA-Z0-9._-]+\.(jpg|png|webp)$/.test(out.photo))throw Error('Neplatný obrázek článku.');
 out.status=values.status??out.status??'draft';if(!['draft','published','hidden'].includes(out.status))throw Error('Neplatný stav článku.');out.published_at=values.published_at??out.published_at??today();if(!validDate(out.published_at))throw Error('Neplatné datum článku.');if(out.status==='published'&&out.source!=='print'&&!out.body)throw Error('Před zveřejněním doplňte text článku.');return out;
}
function featured(f){if(!f||typeof f.enabled!=='boolean')throw Error('Neplatné zvýraznění.');for(const k of ['start','end'])if(f[k]&&!validDate(f[k]))throw Error('Neplatné datum zvýraznění.');if(f.start&&f.end&&f.start>f.end)throw Error('Konec musí následovat po začátku.');const label=f.label||'Zvýrazněná firma';if(!['Zvýrazněná firma','Placené zvýraznění','Partner Neonu','Pravidelný inzerent'].includes(label))throw Error('Neplatné označení zvýraznění.');const order=f.order??0;if(!Number.isInteger(order)||order<0||order>100)throw Error('Pořadí musí být 0 až 100.');return {enabled:f.enabled,start:f.start||'',end:f.end||'',order,label};}
const active=f=>!!f?.enabled&&(!f.start||f.start<=today())&&(!f.end||f.end>=today());
globalThis.NeonContentModel={printed,merge,article,featured,active,today};
})();
