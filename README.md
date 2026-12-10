# Price tracker (eMAG, Altex și alte magazine)

Urmărește prețurile unor produse și îți arată când scad sau cresc.
Construit după modelul din `webscraping-course` (`scraper.py` + `ro_scraper.py`):
robots.txt → sitemap → pagina produsului → BeautifulSoup → salvare în fișier.

## Instalare (o singură dată, pe Windows)

1. Instalează Python de pe https://www.python.org/downloads/ și bifează **„Add Python to PATH”**.
2. Dezarhivează folderul, de exemplu în `C:\price-tracker`.
3. Dublu-clic pe **`instaleaza.bat`**.

## Folosire

Deschide un terminal în folder (în VS Code: Ctrl+`):

| Comandă | Ce face |
|---|---|
| `tracker add "LINK1" "LINK2"` | adaugă produse (copiezi link-ul din browser) |
| `tracker discover https://altex.ro --pattern /cpd/ --limit 10` | adaugă produse din sitemap, ca în `ro_scraper.py` |
| `tracker check` | verifică prețurile acum |
| `tracker check --alert 10` | ... și afișează reducerile de cel puțin 10% |
| `tracker history` | istoricul fiecărui produs (min, max, ultimul preț) |
| `tracker report` | face `data\raport.html` cu grafice, îl deschizi în browser |
| `tracker export` | face `data\price_history.csv`, îl deschizi în Excel |
| `tracker remove "LINK"` | scoate un produs din listă |

În PowerShell (terminalul implicit din VS Code) scrie `.\tracker` în loc de `tracker`.

## Verificare automată

Dublu-clic pe **`programeaza.bat`**: verifică singur la 11:30 și la 18:00, până pe 10 decembrie ora 12:00 (ultima verificare: 10 decembrie, 11:30).
Dacă laptopul e oprit sau în sleep la ora respectivă, verificarea ratată rulează imediat ce îl pornești.
Merge și pe baterie.
Rezultatele apar în `log.txt` și în `data\raport.html`. Pentru oprire: `opreste-programarea.bat`.

## Cum găsește prețul

1. Datele structurate din pagină (JSON-LD `schema.org/Product`), pe care le au majoritatea magazinelor.
2. Selectori CSS pe site (`SITE_SELECTORS` în cod), pentru eMAG, Altex și books.toscrape.com.
3. Selectori generici (`[itemprop=price]`, `.price` etc.).

## Reguli de bun-simț

- Respectă `robots.txt` și face o pauză de 2 secunde între cereri.
- Cererile se fac cu `curl_cffi` și `impersonate="chrome110"`, ca în `ro_scraper.py`.
- Dacă un site răspunde cu CAPTCHA sau eroare 403/429, tracker-ul se oprește și **nu** încearcă să rezolve CAPTCHA-ul.
- Urmărește puține produse și verifică de 1–2 ori pe zi.

## Fișiere

- `price_tracker.py`: programul
- `data\watchlist.json`: lista produselor urmărite
- `data\price_history.jsonl`: fiecare verificare, câte un rând
