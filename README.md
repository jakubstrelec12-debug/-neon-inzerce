# Neon — firmy, inzerce a archiv

Mobilní doplněk ke stávajícímu webu [neon-jh.cz](https://www.neon-jh.cz/). Je navržený pro adresu `/inzerce/`; současný web ani jeho publikování PDF se nemění.

## Co je připravené

- Responzivní přehled firem a služeb, uložené firmy, soukromá inzerce a původní stránky všech zpracovaných vydání.
- Hledání bez diakritiky, kategorie i více podkategorií, lokality a konkrétní vydání. Výchozí hledání prochází celou historii.
- U firmy datum poslední inzerce a historie původních reklam. Kontakty se vztahují k právě zobrazené reklamě.
- Automatické zjištění vydání přímo z odkazů na současném webu. Žádné redakční nahrávání souborů.
- Lokální české OCR Tesseract, rozdělení stránky podle mezer, dva průchody rozpoznání kontaktů, průběžné doplňování archivu, detekce změny PDF a uchování jeho předchozích verzí.
- Přihlašovaná administrace `/inzerce/admin/`: název, telefony, e-maily, weby, lokality, kategorie, skrývání záznamů a vratné spojení duplicitních firem.
- Redakční opravy se ukládají odděleně od importu a automatická aktualizace je nepřepisuje. Souběžné uložení má kontrolu verze.
- Běžný provoz nepotřebuje placené AI API ani ruční schvalování každého vydání.

## Důležité omezení první verze

PDF Neonu je rastrové, nikoliv textové. OCR a rozdělení reklam nejsou bezchybné. Shoda dvou průchodů neznamená nezávislé ověření telefonu nebo e-mailu. Názvem záznamu může být rozpoznaný web nebo titulek místo obchodního názvu. Vícesloupcová drobná inzerce zatím nemusí být rozdělená po jednotlivých nabídkách. Celá původní stránka a její rozpoznaný text proto zůstávají dostupné i pro vyhledávání.

Toto je první funkční verze pro testování, nikoli potvrzení stoprocentního převzetí všech inzerentů. Před ostrým spuštěním je potřeba srovnat výsledek několika celých vydání s originálem, doladit členění a zkontrolovat praktické opravy v redakci. Historické nabídky nejsou automaticky označené za platné.

## Lokální spuštění

Python 3.12+, Node 22+ pouze pro kontroly, Tesseract 5 s češtinou a angličtinou:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
# Debian/Ubuntu:
sudo apt-get install tesseract-ocr tesseract-ocr-ces tesseract-ocr-eng
NEON_AUTO_IMPORT=0 NEON_COOKIE_SECURE=0 python -m neon.server
```

Veřejný přehled: `http://localhost:8080/`. Heslo administrace nastavte do proměnné prostředí `NEON_ADMIN_PASSWORD`; bez něj jsou administrátorské operace vypnuté. V produkci ponechte `NEON_COOKIE_SECURE=1` a používejte HTTPS. Heslo se neposílá do katalogu a neukládá se do repozitáře.

```bash
# Kontrola aktuálního vydání a zpracování nejvýše dvou vydání v jednom běhu:
python -m neon.importer --max-issues 2
# Ověření konkrétních vydání, jejich URL se stále berou přímo z webu:
python -m neon.importer --issues 2026-06 2026-12 --max-issues 2
# Znovu zkontrolovat původní PDF i u starších vydání:
python -m neon.importer --recheck-all --max-issues 2
```

Celý import nového vydání se publikuje až po zpracování všech jeho stran. Chybný import nenahradí poslední dostupná data. Další spuštění jej zopakuje. Stažené PDF zůstává v `.cache/`, takže se neukládá do GitHubu; zmenšené stránky a reklamy jsou WebP.

## Nasazení vedle současného webu s administrací

```bash
cp .env.example .env
# V .env nastavte vlastní NEON_ADMIN_PASSWORD.
docker compose up -d --build
```

Docker spustí web i automatický import každých šest hodin. Trvalé svazky drží historii, média, redakční opravy a stažené zdroje. Současný HTTPS server může doplněk připojit například takto:

```nginx
location = /inzerce { return 301 /inzerce/; }
location /inzerce/ {
    proxy_pass http://127.0.0.1:8080/;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    client_max_body_size 3m;
}
```

Veřejná adresa pak bude `https://www.neon-jh.cz/inzerce/` a redakční přihlášení `https://www.neon-jh.cz/inzerce/admin/`. Jsou to plánované adresy, repozitář sám web na této doméně nenasazuje. K tomu je potřeba přístup k hostingu nebo součinnost jeho správce.

## GitHub Actions

- `Kontrola aplikace`: jednotkové testy, syntaxe JavaScriptu, integrita katalogu a mobilní prohlížečové testy včetně administrace.
- `Automatický import Neonu`: kontrola zdroje každých šest hodin, doplnění archivu nejvýše po dvou vydáních v jednom běhu a uložení výsledků do repozitáře. Výsledný statický web je také ke stažení jako artefakt běhu.

GitHub plánování nemusí začít v přesné minutě. Na prvním běhu zkontrolujte povolení Actions a zápisu `GITHUB_TOKEN` do repozitáře. Workflow zatím nic automaticky nenahrává na současný hosting. Samotné statické soubory lze hostovat odděleně, ale přihlašování a redakční opravy vyžadují běžící Python server.

Na produkčním serveru s administrací používejte jako zdroj pravdy tamní trvalý stav a pravidelně zálohujte svazky. Nepřepisujte redakční opravy soubory vygenerovanými na jiném serveru. GitHub běhy a Docker jsou dva samostatné provozní režimy.

## Kontroly

```bash
python -m unittest discover -s tests -v
node --check site/assets/app.js
node --check site/admin/admin.js
python -m neon.validate
# Volitelné prohlížečové testy:
pip install -r requirements-dev.txt
python -m playwright install chromium --only-shell
python tests/e2e.py
```

`state/state.json` je souborová databáze vydání a jejich verzí. `state/overrides.json` obsahuje redakční opravy a nesmí se smazat při novém importu. `state/catalog-base.json` obsahuje čistý výstup importu a veřejný `site/catalog.json` z něj vzniká aplikací oprav. Původní reklamy zůstávají obrázky ze zdrojového vydání; rozpoznaný text je jen doplňuje.

## Domů, články a ruční zvýraznění

Domů je samostatná stránka. Redakce může u firmy ručně zapnout zvýraznění, označení a interval platnosti; nikdy se nezapíná podle počtu reklam ani platby. Články z tisku se rozpoznávají z uložených OCR stran a odkazují na původní stránku. Automatické rozpoznání může vyžadovat opravu názvu či skrytí položky v administraci. Vlastní články mají koncept, zveřejnění a skrytí, fotografii a text. Koncepty se neposílají do veřejného katalogu. Články a úpravy tisku jsou v `state/articles.json`, fotografie v trvalém svazku `site/uploads`.

Mobilní rozhraní používá spodní navigaci, kompaktní záhlaví, nabídku archivu a uložených firem a filtry ve vysouvacím panelu. Webový manifest dovoluje otevření samostatného webového okna; offline režim se nezavádí, aby kontakty a redakční opravy zůstaly aktuální.
