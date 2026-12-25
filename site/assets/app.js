'use strict';
(() => {
  const main = document.getElementById('content');
  const icons = {
    search: '<circle cx="11" cy="11" r="7"/><path d="m16 16 4 4"/>',
    phone: '<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1 1 .4 2 .7 2.9a2 2 0 0 1-.5 2.1L8 10a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.5c.9.4 1.9.6 2.9.7a2 2 0 0 1 1.7 2z"/>',
    bookmark: '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>',
    back: '<path d="m12 19-7-7 7-7M5 12h14"/>',
    mail: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="m3 6 9 7 9-7"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a18 18 0 0 1 0 18 18 18 0 0 1 0-18"/>',
    pin: '<path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0"/><circle cx="12" cy="10" r="2.5"/>',
  };
  const icon = key => `<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[key] || ''}</svg>`;
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const fold = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const image = value => /^media\/[a-zA-Z0-9._-]+\.(?:webp|jpg|png)$/.test(value || '') ? value : '';
  const phone = value => /^[2-9]\d{8}$/.test(value || '') ? value : '';
  const formatPhone = value => value.replace(/(\d{3})(\d{3})(\d{3})/, '$1 $2 $3');
  const webUrl = value => {
    try { const u = new URL(/^https?:\/\//i.test(value) ? value : `https://${value}`); return ['https:','http:'].includes(u.protocol) && !u.username && !u.password ? u.href : ''; }
    catch { return ''; }
  };
  const sourceUrl = value => { try { const u = new URL(value); return u.protocol === 'https:' && ['www.neon-jh.cz','neon-jh.cz'].includes(u.hostname) ? u.href : 'https://www.neon-jh.cz/'; } catch { return 'https://www.neon-jh.cz/'; } };
  const monthName = id => { if (!/^\d{4}-\d{2}$/.test(id || '')) return ''; return new Intl.DateTimeFormat('cs-CZ',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(`${id}-01T12:00:00Z`)); };
  const shortIssue = id => `${Number(id.slice(5))}/${id.slice(0,4)}`;
  let data, currentView = 'firmy', selectedAd = null, resultLimit = 24;
  let saved;
  try { const parsed = JSON.parse(localStorage.getItem('neon-saved') || '[]'); saved = new Set(Array.isArray(parsed) ? parsed.filter(x => typeof x === 'string') : []); }
  catch { saved = new Set(); }
  const initial = new URLSearchParams(location.search);
  const filters = {q:initial.get('q') || '', category:initial.get('category') || '', sub:initial.get('sub') || '', place:initial.get('place') || '', issue:initial.get('issue') || ''};
  const allAds = () => data.profiles.flatMap(p => p.ads);
  const taxName = id => data.taxonomy.find(t => t.id === id)?.name || 'Ostatní';
  const subName = id => data.taxonomy.flatMap(t => t.children).find(t => t.id === id)?.name || '';
  const allPlaces = () => [...new Set(data.pages.flatMap(p => p.places).concat(data.profiles.flatMap(p => p.places)))].sort((a,b) => a.localeCompare(b,'cs'));
  const saveButton = id => `<button type="button" class="bookmark" data-save="${esc(id)}" aria-label="${saved.has(id) ? 'Odebrat z uložených' : 'Uložit firmu'}" aria-pressed="${saved.has(id)}">${icon('bookmark')}</button>`;
  const call = (p, label='Zavolat') => phone(p) ? `<a class="call" href="tel:+420${p}">${icon('phone')}${esc(label)}</a>` : '';
  function remember() { try { localStorage.setItem('neon-saved', JSON.stringify([...saved])); } catch {} document.getElementById('saved-count').textContent = saved.size ? `(${saved.size})` : ''; }
  function syncQuery() { const q = new URLSearchParams(); Object.entries(filters).forEach(([k,v]) => { if (v) q.set(k,v); }); history.replaceState(null,'',`${location.pathname}${q.size ? `?${q}` : ''}${location.hash || '#firmy'}`); }
  function matches(ad) {
    const text = fold([ad.name,ad.text,...(ad.places || []),...Object.values(ad.contacts || {}).flat()].join(' '));
    return (!filters.issue || ad.issue === filters.issue) && (!filters.category || ad.categories.includes(filters.category)) &&
      (!filters.sub || ad.subcategories.includes(filters.sub)) && (!filters.place || ad.places.includes(filters.place)) &&
      (!filters.q || fold(filters.q).split(/\s+/).every(word => text.includes(word)));
  }
  const option = (value,label,selected) => `<option value="${esc(value)}" ${value === selected ? 'selected' : ''}>${esc(label)}</option>`;
  function filterMarkup() {
    const subs = data.taxonomy.find(t => t.id === filters.category)?.children || [];
    const active=[filters.category,filters.sub,filters.place,filters.issue].filter(Boolean).length;
    return `<section class="filters app-filters" aria-label="Vyhledávání a filtry"><div class="app-search-row"><label class="search-wrap">${icon('search')}<input type="search" id="search" placeholder="Firma, služba nebo obec…" aria-label="Hledat v celé historii" value="${esc(filters.q)}"></label><button class="filter-toggle" type="button" data-filters-open aria-label="Otevřít filtry"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true"><path d="M4 7h16M4 17h16"/><circle cx="9" cy="7" r="3" fill="currentColor"/><circle cx="15" cy="17" r="3" fill="currentColor"/></svg><span>Filtry</span><b data-filter-count ${active?'':'hidden'}>${active}</b></button></div><div class="category-rail" aria-label="Kategorie firem"><button type="button" data-category-chip="" aria-pressed="${!filters.category}">Vše</button>${data.taxonomy.filter(t=>t.id!=='ostatni').map(t=>`<button type="button" data-category-chip="${t.id}" aria-pressed="${filters.category===t.id}">${esc(t.name)}</button>`).join('')}</div>
    <dialog class="filter-sheet" id="filter-sheet" aria-labelledby="filter-title"><div class="sheet-handle" aria-hidden="true"></div><div class="sheet-heading"><h2 id="filter-title">Upřesnit hledání</h2><button class="app-icon-button" type="button" data-filters-close aria-label="Zavřít filtry">×</button></div><p class="sheet-intro">Najděte kontakt i ze staršího vydání.</p><div class="filter-grid">
      <label class="field">Kategorie<select id="category">${option('','Všechny kategorie',filters.category)}${data.taxonomy.map(t => option(t.id,t.name,filters.category)).join('')}</select></label>
      <label class="field">Podkategorie<select id="sub" ${subs.length ? '' : 'disabled'}>${option('','Všechny služby',filters.sub)}${subs.map(t => option(t.id,t.name,filters.sub)).join('')}</select></label>
      <label class="field">Lokalita<select id="place">${option('','Celý region',filters.place)}${allPlaces().map(p => option(p,p,filters.place)).join('')}</select></label>
      <label class="field">Vydání<select id="issue">${option('','Celá historie',filters.issue)}${data.issues.map(i => option(i.id,monthName(i.id),filters.issue)).join('')}</select></label>
      </div><div class="sheet-actions"><button class="text-button" type="button" data-reset>Zrušit filtry</button><button class="button" type="button" data-filters-close>Zobrazit výsledky</button></div></dialog></section>`;
  }
  function hero(view) {
    const headings = {firmy:['Kontakty z vašeho okolí','Firmy a služby','Aktuální i starší inzerenti Neonu.'],ulozene:['Vaše oblíbené kontakty','Uložené firmy','Uložené firmy zůstávají v tomto prohlížeči.'],inzeraty:['Nabídky z vašeho okolí','Inzeráty','Původní nabídky z tištěných vydání. Dostupnost u starších inzerátů není ověřená.'],vydani:['Paměť měsíčníku Neon','Archiv vydání','Prolistujte původní stránky nebo vyhledejte nabídku ve starším čísle.']};
    const [k,h,p] = headings[view];
    return `<section class="hero"><div><div class="eyebrow">${k}</div><h1>${h}</h1><p>${p}</p></div>${data.issues.length ? `<div class="issue-stamp">NEJNOVĚJŠÍ ZPRACOVANÉ ČÍSLO<strong>${esc(monthName(data.issues[0].id))}</strong></div>` : ''}</section>`;
  }
  function card(profile, ad) {
    const title = ad.name || profile.name;
    return `<article class="firm"><div class="firm-main"><a class="thumb-link" href="#firma/${profile.id}" aria-label="Detail ${esc(title)}"><img src="${image(ad.thumbnail)}" alt="Reklama ${esc(title)}" loading="lazy" width="92" height="108"></a><div><div class="tag">${esc(taxName(ad.categories[0]))}</div><a class="firm-title" href="#firma/${profile.id}">${esc(title)}</a><p class="firm-desc">${esc(ad.subcategories.map(subName).filter(Boolean).join(' · ') || 'Nabídka z tištěného Neonu')}</p><p class="place">${esc(ad.places.join(' · ') || 'Lokalita v původní reklamě')}</p></div>${saveButton(profile.id)}</div><div class="firm-bottom"><div class="source-note">Naposledy: ${esc(monthName(profile.last_seen))}<br>${ad.issue !== profile.last_seen ? `Nalezeno v ${esc(shortIssue(ad.issue))}` : `Neon ${esc(shortIssue(ad.issue))}`} · str. ${ad.page}</div>${call(ad.contacts.phones[0]) || `<a class="button secondary" href="#firma/${profile.id}">Zobrazit reklamu</a>`}</div></article>`;
  }
  function pageCard(p) { return `<a class="page-card" href="#strana/${esc(p.issue)}/${p.page}"><img src="${image(p.thumbnail)}" alt="Neon ${esc(shortIssue(p.issue))}, strana ${p.page}" loading="lazy" width="210" height="297">${esc(shortIssue(p.issue))} · strana ${p.page}</a>`; }
  function results() {
    const target = document.getElementById('results'); if (!target) return;
    const list = data.profiles.filter(p => currentView !== 'ulozene' || saved.has(p.id)).map(p => ({profile:p,ad:p.ads.find(matches)})).filter(x => x.ad);
    const privateAds = data.classifieds.filter(matches).sort((a,b) => b.issue.localeCompare(a.issue));
    const count = currentView === 'inzeraty' ? privateAds.length : list.length;
    document.getElementById('result-count').textContent = `${count} ${currentView === 'inzeraty' ? 'inzerátů' : 'firem'}`;
    if (currentView === 'inzeraty') {
      target.innerHTML = privateAds.slice(0,resultLimit).map(ad => `<article class="classified-card"><div class="tag">${esc(taxName(ad.categories[0]))} · ${esc(shortIssue(ad.issue))}</div><h3>${esc(ad.name)}</h3><p>${esc(ad.text)}</p>${call(ad.contacts.phones[0]) || ''}<a class="text-button" href="#strana/${ad.issue}/${ad.page}">Původní stránka</a><p class="source-note">Dostupnost neověřena · ${esc(monthName(ad.issue))}, str. ${ad.page}</p></article>`).join('');
    } else target.innerHTML = list.slice(0,resultLimit).map(({profile,ad}) => card(profile,ad)).join('');
    if (!count) target.innerHTML = `<div class="empty"><h2>${currentView === 'ulozene' ? 'Zatím tu nemáte uloženou firmu' : 'Žádný samostatný záznam neodpovídá'}</h2><p>${currentView === 'ulozene' ? 'U firmy klepněte na záložku.' : 'Zkuste méně filtrů. Nabídka může být také na původní stránce níže.'}</p></div>`;
    document.getElementById('more').innerHTML = count > resultLimit ? '<button type="button" class="button secondary" data-more>Zobrazit další</button>' : '';
    const matchingPages = data.pages.filter(p => matches({...p,name:'',contacts:{}}));
    const archive = document.getElementById('archive-results');
    if (currentView !== 'ulozene' && (filters.q || filters.category || filters.sub || filters.place || filters.issue || currentView === 'inzeraty')) {
      archive.innerHTML = `<details class="search-archive" ${!count || currentView === 'inzeraty' ? 'open' : ''}><summary>Prohledat původní stránky (${matchingPages.length})</summary><p class="archive-note">Také drobné inzeráty, loga a reklamy, které se nepodařilo bezpečně oddělit.</p><div class="page-grid">${matchingPages.slice(0,32).map(pageCard).join('')}</div>${matchingPages.length > 32 ? '<p class="archive-note">Zpřesněte filtr vydání pro další stránky.</p>' : ''}</details>`;
    } else archive.innerHTML = '';
  }
  function listing(view) {
    currentView = view;
    main.innerHTML = `${hero(view)}${filterMarkup()}<div class="section-bar"><h2>${view === 'ulozene' ? 'Uložené firmy' : view === 'inzeraty' ? 'Soukromá inzerce' : 'Inzerenti napříč vydáními'}</h2><span class="result-count" id="result-count" aria-live="polite"></span></div><div class="grid" id="results"></div><div class="load-more" id="more"></div><div id="archive-results"></div><p class="notice">Údaje jsou rozpoznané z tištěných reklam. Původní reklama je vždy dostupná; starší nabídky a kontakty už nemusí platit.</p>`;
    document.getElementById('search').addEventListener('input',e => { filters.q=e.target.value;resultLimit=24;syncQuery();results(); });
    ['category','sub','place','issue'].forEach(key => document.getElementById(key).addEventListener('change',e => {
      filters[key]=e.target.value;resultLimit=24;
      if (key === 'category') { filters.sub='';const subs=data.taxonomy.find(t=>t.id===filters.category)?.children||[];const select=document.getElementById('sub');select.innerHTML=option('','Všechny služby','')+subs.map(t=>option(t.id,t.name,'')).join('');select.disabled=!subs.length; }
      syncQuery();results();document.querySelectorAll('[data-category-chip]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.categoryChip===filters.category)));const n=[filters.category,filters.sub,filters.place,filters.issue].filter(Boolean).length;const badge=document.querySelector('[data-filter-count]');if(badge){badge.textContent=n;badge.hidden=!n;}
    }));
    results();
  }
  function contactRows(ad) {
    const rows = [];
    ad.contacts.phones.filter(phone).forEach(p => rows.push(`<a class="contact" href="tel:+420${p}">${icon('phone')}<span><small>Telefon · ${ad.contact_status === 'editorial' ? 'upraveno redakcí' : `převzato z ${esc(shortIssue(ad.issue))}`}</small>${formatPhone(p)}</span></a>`));
    ad.contacts.emails.filter(e => /^[\w.%+\-]+@[\w.\-]+\.[a-z]{2,}$/i.test(e)).forEach(e => rows.push(`<a class="contact" href="mailto:${esc(e)}">${icon('mail')}<span><small>E-mail</small>${esc(e)}</span></a>`));
    ad.contacts.webs.forEach(w => {const url=webUrl(w);if(url) rows.push(`<a class="contact" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${icon('globe')}<span><small>Webové stránky</small>${esc(w)}</span></a>`);});
    return rows.join('') || '<p class="ad-caption">Kontakt se nepodařilo přečíst s dostatečnou jistotou. Najdete ho v původní reklamě.</p>';
  }
  function detail(id, adId) {
    id=data.aliases?.[id] || id;
    const p = data.profiles.find(p => p.id === id);
    if (!p) { notFound();return; }
    const ad = p.ads.find(a => a.id === adId) || p.ads.find(matches) || p.ads[0]; selectedAd = ad.id;
    main.innerHTML = `<a class="back" href="#firmy">${icon('back')}Zpět na výsledky</a><div class="detail-top"><div><div class="eyebrow">${esc(ad.categories.map(taxName).join(' · '))}</div><h1>${esc(ad.name)}</h1><p class="place">${esc(ad.places.join(' · ') || 'Podrobnosti v původní reklamě')}</p></div>${saveButton(p.id)}</div><div class="detail-layout"><div class="detail-column"><div class="detail-actions">${call(ad.contacts.phones[0],formatPhone(ad.contacts.phones[0] || ''))}<a class="button secondary" href="${esc(sourceUrl(ad.source_url))}#page=${ad.page}" target="_blank" rel="noopener">Zdrojové PDF</a></div><section class="panel"><h2>${ad.contact_status === 'editorial' ? 'Kontakt upravený redakcí' : 'Kontakt z této reklamy'}</h2>${contactRows(ad)}</section><section class="panel"><h2>Historie inzerce</h2>${p.ads.map(a => `<div class="history-row"><span>${esc(monthName(a.issue))}<br><small class="source-note">Strana ${a.page}</small></span><button type="button" data-ad="${a.id}" data-profile="${p.id}" aria-pressed="${a.id === ad.id}">${a.id === ad.id ? 'Zobrazeno' : 'Zobrazit reklamu'}</button></div>`).join('')}</section><p class="archive-note">Naposledy v Neonu: ${esc(monthName(p.last_seen))}. Platnost nabídky a kontaktů není ověřená.</p></div><div class="detail-column"><section class="panel"><h2>Reklama z ${esc(monthName(ad.issue))}</h2><p class="ad-caption">Neon ${esc(shortIssue(ad.issue))} · strana ${ad.page}</p><a href="${image(ad.image)}" target="_blank" rel="noopener" aria-label="Zvětšit původní reklamu"><img class="ad-image" src="${image(ad.image)}" alt="Původní reklama ${esc(ad.name)}"></a><details><summary>Text rozpoznaný z reklamy</summary><pre class="ocr-text">${esc(ad.text)}</pre></details></section></div></div>`;
  }
  function editions() {
    currentView = 'vydani';
    main.innerHTML = `${hero('vydani')}<div class="archive-grid">${data.issues.map(issue => {
      const cover = data.pages.find(p => p.issue === issue.id && p.page === 1);
      return `<a class="issue-card" href="#vydani/${issue.id}"><div class="issue-cover">${cover ? `<img src="${image(cover.thumbnail)}" alt="Obálka Neonu ${esc(shortIssue(issue.id))}" loading="lazy">` : ''}</div><div class="issue-info"><h2>${esc(monthName(issue.id))}</h2><p>${issue.page_count} stran · ${issue.revisions > 1 ? `${issue.revisions} verze PDF` : 'Původní vydání'}</p></div></a>`;
    }).join('')}</div>${data.status.imported_issues < data.status.discovered_issues ? `<p class="notice">Archiv se postupně doplňuje. Zpracováno ${data.status.imported_issues} z ${data.status.discovered_issues} dostupných vydání.</p>` : ''}`;
  }
  function edition(id) {
    const issue = data.issues.find(i => i.id === id);if(!issue){notFound();return;}
    currentView = 'vydani';
    main.innerHTML = `<a class="back" href="#vydani">${icon('back')}Všechna vydání</a><section class="hero"><div><div class="eyebrow">Archiv měsíčníku</div><h1>${esc(monthName(id))}</h1><p>${issue.page_count} stran původního vydání.</p></div><a class="button secondary" href="${esc(sourceUrl(issue.url))}" target="_blank" rel="noopener">Otevřít celé PDF</a></section><div class="page-grid">${data.pages.filter(p => p.issue === id).map(pageCard).join('')}</div>`;
  }
  function pageView(id, number) {
    const p = data.pages.find(p => p.issue === id && p.page === Number(number));if(!p){notFound();return;}
    currentView = 'vydani';
    const pages = data.pages.filter(x => x.issue === id);
    main.innerHTML = `<a class="back" href="#vydani/${id}">${icon('back')}Neon ${esc(monthName(id))}</a><div class="page-view"><div class="section-bar"><h1 style="font-size:29px">Strana ${p.page}</h1><a class="button secondary" href="${esc(sourceUrl(p.source_url))}#page=${p.page}" target="_blank" rel="noopener">PDF</a></div><div class="panel"><a href="${image(p.image)}" target="_blank" rel="noopener"><img class="ad-image" src="${image(p.image)}" alt="Neon ${esc(shortIssue(id))}, strana ${p.page}"></a><details><summary>Rozpoznaný text stránky</summary><pre class="ocr-text">${esc(p.text)}</pre></details></div><div class="page-tools">${p.page > 1 ? `<a class="button secondary" href="#strana/${id}/${p.page-1}">Předchozí</a>` : '<span></span>'}<span class="source-note">${p.page} / ${pages.length}</span>${p.page < pages.length ? `<a class="button secondary" href="#strana/${id}/${p.page+1}">Další</a>` : '<span></span>'}</div></div>`;
  }
  function notFound() { main.innerHTML = '<div class="empty"><h1>Stránka se nenašla</h1><p><a href="#firmy">Zpět na přehled firem</a></p></div>'; }
  function route() {
    const [view,id,number] = location.hash.slice(1).split('/');
    selectedAd = null;
    main.dataset.view=view||'domu';
    const back=document.getElementById('app-back');if(back)back.hidden=!(['firma','clanek','strana'].includes(view)||(view==='vydani'&&id));
    const title=document.getElementById('app-page-label');if(title)title.textContent=({domu:'Váš region v kapse',firmy:'Firmy a služby',firma:'Detail firmy',inzeraty:'Inzeráty',clanky:'Články',clanek:'Čtení z Neonu',vydani:'Archiv vydání',strana:'Tištěný Neon',ulozene:'Uložené firmy'})[view||'domu']||'Váš region v kapse';
    document.querySelectorAll('.app-menu[open]').forEach(m=>m.open=false);
    if (view === 'domu' || !view || view === 'clanky' || view === 'clanek') { currentView = (view === 'clanky' || view === 'clanek') ? 'clanky' : 'domu'; NeonExtras.render({data,main,esc,card,taxName,monthName,filters},view||'domu',id); }
    else if (view === 'firma') { currentView='firmy';detail(id); }
    else if (view === 'strana') pageView(id,number);
    else if (view === 'vydani' && id) edition(id);
    else if (view === 'vydani') editions();
    else if (['firmy','inzeraty','ulozene'].includes(view) || !view) listing(view || 'firmy');
    else notFound();
    document.querySelectorAll('[data-nav]').forEach(a => {if(a.dataset.nav===currentView)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current');});
    document.title = `${currentView === 'domu' ? 'Domů' : currentView === 'clanky' ? 'Články' : currentView === 'vydani' ? 'Archiv vydání' : currentView === 'inzeraty' ? 'Inzeráty' : 'Firmy a služby'} | Neon`;
  }
  main.addEventListener('click',event => {
    if(event.target.id==='filter-sheet'){const d=event.target,r=d.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)d.close();return;}
    if(event.target.closest('[data-filters-open]')){document.getElementById('filter-sheet')?.showModal();return;}
    if(event.target.closest('[data-filters-close]')){document.getElementById('filter-sheet')?.close();return;}
    const chip=event.target.closest('[data-category-chip]');if(chip){const select=document.getElementById('category');select.value=chip.dataset.categoryChip;select.dispatchEvent(new Event('change'));return;}
    const save = event.target.closest('[data-save]');
    if(save){const id=save.dataset.save;saved.has(id)?saved.delete(id):saved.add(id);remember();if(location.hash.startsWith('#firma/'))detail(id,selectedAd);else if(currentView==='domu')route();else results();return;}
    const ad = event.target.closest('[data-ad]');if(ad){detail(ad.dataset.profile,ad.dataset.ad);return;}
    if(event.target.closest('[data-reset]')){Object.keys(filters).forEach(k => filters[k]='');resultLimit=24;syncQuery();listing(currentView);return;}
    if(event.target.closest('[data-more]')){resultLimit+=24;results();}
  });
  const scrollPositions=new Map();let previousHash=location.hash||'#domu',firmBackRoute='firmy';
  document.getElementById('app-back')?.addEventListener('click',()=>{const [view,id]=location.hash.slice(1).split('/');location.hash=view==='clanek'?'clanky':view==='strana'?'vydani/'+id:view==='vydani'?'vydani':firmBackRoute;});
  document.addEventListener('click',e=>{document.querySelectorAll('.app-menu[open]').forEach(m=>{if(!m.contains(e.target))m.open=false;});});
  window.addEventListener('hashchange',()=>{scrollPositions.set(previousHash,window.scrollY);if(location.hash.startsWith('#firma/')&&['#domu','#firmy','#ulozene'].includes(previousHash))firmBackRoute=previousHash.slice(1);previousHash=location.hash||'#domu';route();main.focus({preventScroll:true});requestAnimationFrame(()=>window.scrollTo(0,scrollPositions.get(previousHash)||0));});
  async function load() {
    try {
      const response = await fetch('catalog.json',{cache:'no-cache'});if(!response.ok)throw new Error('Katalog není dostupný.');
      data=await response.json();if(data.schema!==1 || !Array.isArray(data.profiles) || !Array.isArray(data.issues))throw new Error('Neplatný katalog.');
      saved=new Set([...saved].map(id=>data.aliases?.[id] || id));remember();route();
      const stamp=data.checked_at || data.generated_at;
      document.getElementById('data-status').textContent=stamp ? `Poslední kontrola zdroje: ${new Intl.DateTimeFormat('cs-CZ',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Prague'}).format(new Date(stamp))}` : '';
    }catch(error){main.innerHTML='<div class="error-box"><h1>Přehled teď není dostupný</h1><p>Zkuste stránku načíst znovu. Původní vydání najdete na webu Neonu.</p><p style="margin-top:20px"><a class="button" href="https://www.neon-jh.cz/">Přejít na Neon</a></p></div>';console.error(error);}
  }
  load();
})();
