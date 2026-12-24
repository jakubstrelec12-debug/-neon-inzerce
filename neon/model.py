"""Deterministická normalizace, kategorie a konzervativní spojování firem."""
import hashlib
import re
import unicodedata
from urllib.parse import urlsplit


def fold(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.lower())
                   if not unicodedata.combining(c))


TAXONOMY = [
    ('remeslnici', 'Řemeslníci', [
        ('instalateri', 'Instalatéři a topenáři', ['vodoinstal', 'topenar', 'instalater', 'tepelna cerpad', 'tepelne cerpad']),
        ('elektrikari', 'Elektrikáři', ['elektroinstal', 'elektrikar', 'revize elektro']),
        ('stavebni-prace', 'Stavební práce', ['zednick', 'stavebni prace', 'rekonstrukc', 'tesarsk', 'kamenick']),
        ('hodinovy-manzel', 'Hodinový manžel', ['hodinovy manzel', 'drobne opravy v domacnosti']),
    ]),
    ('dum-zahrada', 'Dům a zahrada', [
        ('okna-dvere', 'Okna a dveře', ['okna', 'oken', 'dvere', 'dveri']),
        ('stineni', 'Žaluzie a stínění', ['zaluz', 'rolety', 'markyz', 'stinici']),
        ('zahrada', 'Zahrada a dřevo', ['zahrad', 'palivov', 'drevo', 'dreva', 'stromky', 'kaceni']),
        ('bydleni', 'Nábytek a vybavení', ['nabytek', 'matrac', 'povleceni', 'podlah', 'kuchyn']),
    ]),
    ('auto', 'Auto a doprava', [
        ('autoservisy', 'Autoservisy', ['autoservis', 'pneuservis', 'opravy vozu', 'servis voz']),
        ('doprava', 'Doprava a stěhování', ['stehovan', 'odvoz', 'taxi', 'dodavkou']),
    ]),
    ('servis-technika', 'Servis a technika', [
        ('pocitace', 'Počítače a elektronika', ['pocitac', 'vypocetni technik', 'pc servis', 'spotrebic', 'vhs']),
        ('tisk', 'Tisk a kopírování', ['tiskarn', 'kopirovan', 'velkoformat', 'barevne tisky']),
        ('technika', 'Stroje a technika', ['hydraul', 'hadic', 'stroju', 'ctyrkol', 'karcher']),
    ]),
    ('zdravi-krasa', 'Zdraví a krása', [
        ('pece', 'Péče, masáže a zdraví', ['masaz', 'kosmetik', 'kadernic', 'ordinace', 'alergi', 'optik']),
    ]),
    ('jidlo', 'Jídlo a restaurace', [
        ('restaurace', 'Restaurace a rozvoz', ['restaurac', 'rozvoz', 'poledni menu', 'stravovan', 'menza']),
    ]),
    ('volny-cas', 'Volný čas', [
        ('sport', 'Sport a zájmy', ['hokej', 'lyz', 'sport', 'cyklo', 'nabor']),
        ('kultura', 'Kultura a akce', ['koncert', 'kino', 'vystav', 'kulturni', 'betlemske']),
    ]),
    ('prace', 'Práce', [('nabidky-prace', 'Nabídky práce', ['hledame zamestnance', 'pracovni mist', 'prijmeme', 'operator', 'nabizi volne pracovni'])]),
    ('reality', 'Reality', [('nemovitosti', 'Nemovitosti', ['realit', 'pronajmu', 'prodam byt', 'prodam dum', 'nemovitost'])]),
    ('ostatni', 'Ostatní', [('ostatni-sluzby', 'Další služby', [])]),
]


def taxonomy():
    return [dict(id=i, name=n, children=[dict(id=j, name=k) for j, k, _ in children])
            for i, n, children in TAXONOMY]


def categorize(text):
    value = fold(text)
    matches = [(group, sub) for group, _, children in TAXONOMY for sub, _, words in children
               if any(word in value for word in words)]
    return matches or [('ostatni', 'ostatni-sluzby')]


PHONE = re.compile(r'(?<!\d)(?:(?:\+420|00420)[\s.\-]*)?([2-9]\d{2})[\s.\-]*(\d{3})[\s.\-]*(\d{3})(?!\d)')
EMAIL = re.compile(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}')
WEB = re.compile(r'(?<![\w@])(?:https?://)?(?:www\.)?[a-zA-Z0-9][a-zA-Z0-9\-]*(?:\.[a-zA-Z0-9\-]+)*\.(?:cz|eu|com|net|org|sk)(?:/[a-zA-Z0-9_\-/]*)?(?![\w@])', re.I)
PLACES = ['Jindřichův Hradec', 'Stráž nad Nežárkou', 'Nová Včelnice', 'Nové Včelnice',
          'Kamenice nad Lipou', 'Kardašova Řečice', 'Třeboň', 'Dačice', 'Děbolín', 'Otín',
          'Strmilov', 'Lomnice nad Lužnicí', 'České Budějovice', 'Soběslav', 'Jarošov nad Nežárkou']


def contacts(text):
    emails = sorted(set(m.lower().rstrip('.') for m in EMAIL.findall(text)))
    # Odstranit e-maily dřív, než hledáme web: gmail.com není web inzerenta.
    without_emails = EMAIL.sub(' ', text)
    webs = sorted(set(re.sub(r'^https?://', '', w.lower()).rstrip('./') for w in WEB.findall(without_emails)))
    phones = sorted(set(''.join(m) for m in PHONE.findall(text)))
    return dict(phones=phones, emails=emails, webs=webs)


def confirmed_contacts(first, second):
    a, b = contacts(first), contacts(second)
    return {k: sorted(set(a[k]) & set(b[k])) for k in a}


def places(text):
    value = fold(text)
    result = [p for p in PLACES if fold(p) in value]
    if re.search(r'\b(?:j\.?\s*hradec|jindr\.?\s*hradec|jindrichov\s*hradec)\b', value):
        result.append('Jindřichův Hradec')
    return sorted(set(result))


def infer_name(text, found):
    lines = [re.sub(r'^[^\w]+|[^\w]+$', '', x).strip() for x in text.splitlines()]
    # Prefer an actual personal name over a large advertising headline.
    known_places={fold(p) for p in PLACES}
    for line in lines:
        if re.fullmatch(r'[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ][a-záčďéěíňóřšťúůýž]+ [A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ][a-záčďéěíňóřšťúůýž]+',line) and fold(line) not in known_places:
            return line
    # A domain is more useful and reliable than mistaking a slogan for a company name.
    if found['webs']:
        return found['webs'][0].removeprefix('www.').split('/')[0]
    skip = ['kontakt', 'novinka', 'proc s nami', 'tel', 'www', 'email', 'e mail', 'str ', 'prodej',
            'prijem', 'prodam', 'koupim', 'pronajmu', 'daruj', 'pf 202', 'vanoce', 'vanocni', 'dekujeme']
    for line in lines:
        normal = fold(line)
        if (4 <= len(line) <= 55 and sum(c.isalpha() for c in line) / max(len(line), 1) > .75
                and not any(normal.startswith(x) for x in skip) and '@' not in line):
            return line
    if found['emails']:
        return found['emails'][0]
    return 'Inzerce z tištěného Neonu'


def uid(*parts):
    return hashlib.sha256('|'.join(map(str, parts)).encode()).hexdigest()[:20]


def same_company(a, b):
    """Telefon sám nestačí: může patřit zprostředkovateli více firem."""
    ac, bc = a['contacts'], b['contacts']
    domains_a = {w.removeprefix('www.').split('/')[0] for w in ac['webs']}
    domains_b = {w.removeprefix('www.').split('/')[0] for w in bc['webs']}
    same_name = fold(a['name']).strip() == fold(b['name']).strip() and a['name'] != 'Inzerce z tištěného Neonu'
    email = bool(set(ac['emails']) & set(bc['emails']))
    phone = bool(set(ac['phones']) & set(bc['phones']))
    domain = bool(domains_a & domains_b)
    return (same_name and (email or phone or domain)) or (domain and (email or phone)) or (email and phone)

