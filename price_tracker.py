#!/usr/bin/env python3
"""
Price tracker - dupa modelul din webscraping-course (scraper.py / ro_scraper.py).

Fluxul e acelasi ca in curs:
  1. robots.txt  -> gasim sitemap-urile (si respectam regulile Disallow)
  2. sitemap     -> lista de URL-uri de produse
  3. pagina      -> BeautifulSoup extrage titlul si pretul
  4. salvare     -> fiecare verificare se adauga in data/price_history.jsonl
Diferenta fata de un scraper simplu: tinem ISTORICUL si comparam cu pretul anterior.

Comenzi:
  python price_tracker.py add URL [URL ...]          adauga produse de urmarit
  python price_tracker.py discover SITE [--limit N]  adauga produse din sitemap (ca in ro_scraper.py)
  python price_tracker.py check                      verifica preturile acum
  python price_tracker.py history [URL]              arata istoricul
  python price_tracker.py remove URL                 scoate un produs din lista
  python price_tracker.py export                     scrie data/price_history.csv
  python price_tracker.py report                     face data/raport.html cu grafice

Pentru verificare automata, ruleaza `check` periodic (cron / Task Scheduler).
"""

# ---------------------------------------------------------------- impartirea muncii
# Proiect de echipa. Cine ce parte a facut:
#   Iliescu Ioana Melisa - descarcarea paginilor si regulile: sesiunea curl_cffi,
#                          header-ele, robots.txt, pauza de 2 secunde, oprirea la
#                          CAPTCHA (Blocked, allowed_by_robots, fetch), comanda discover
#                          si meniul de comenzi (main).
#   Sommer Miruna Maria  - extragerea pretului: JSON-LD, selectorii CSS pe site si
#                          generici, formatul eMAG cu <sup>, parse_price; plus rularea
#                          programului 2-10 decembrie si publicarea pe GitHub.
#   Manea Monica         - lista de produse si istoricul: watchlist.json,
#                          price_history.jsonl, comenzile add, remove si check
#                          (comparare si alerta).
#   Iacob Andra          - rezultatele si programarea: comenzile history, export (CSV)
#                          si report (raport.html cu grafice), fisierele .bat si .vbs
#                          pentru Task Scheduler.
#   Raportul si prezentarea: toata echipa.
import argparse
import csv
import gzip
import html as htmllib
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib import robotparser
from urllib.parse import urljoin, urlparse

from curl_cffi import requests  # ca in ro_scraper.py din curs
from curl_cffi.requests import RequestsError
from bs4 import BeautifulSoup

DATA_DIR = Path(__file__).parent / "data"
WATCHLIST = DATA_DIR / "watchlist.json"
HISTORY = DATA_DIR / "price_history.jsonl"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "ro-RO,ro;q=0.9,en-US;q=0.8,en;q=0.7",
}
DELAY_SECONDS = 2  # pauza intre cereri, ca sa nu incarcam serverul

# Selectori CSS specifici pe site (folositi daca pagina nu are JSON-LD).
SITE_SELECTORS = {
    "books.toscrape.com": {"title": ".product_main h1", "price": ".product_main .price_color"},
    "www.emag.ro": {"title": "h1.page-title", "price": ".product-new-price"},
    "altex.ro": {"title": "h1", "price": ".Price-int"},
}
# Incercati in ordine pe orice site, daca cele de mai sus nu se potrivesc.
GENERIC_PRICE_SELECTORS = ['[itemprop="price"]', 'meta[property="product:price:amount"]',
                           ".price_color", ".product-new-price", ".price"]

# Consola Windows nu afiseaza implicit diacritice / £ -> evitam erori la print.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# Ca in ro_scraper.py: curl_cffi imita un browser Chrome (impersonate="chrome110").
# Tot respectam robots.txt, facem pauze si ne oprim la CAPTCHA.
session = requests.Session(impersonate="chrome110")
session.headers.update(HEADERS)
_robots_cache = {}


# ---------------------------------------------------------------- descarcare
# Facut de: Iliescu Ioana Melisa

class Blocked(Exception):
    """Site-ul a blocat cererea (CAPTCHA / 403 / 429). Nu incercam sa ocolim."""


def allowed_by_robots(url):
    base = "{0.scheme}://{0.netloc}".format(urlparse(url))
    if base not in _robots_cache:
        rp = robotparser.RobotFileParser()
        try:
            r = session.get(base + "/robots.txt", timeout=15)
            rp.parse(r.text.splitlines() if r.ok else [])
        except RequestsError:
            rp.parse([])
        _robots_cache[base] = rp
    return _robots_cache[base].can_fetch(HEADERS["User-Agent"], url)


def fetch(url):
    if not allowed_by_robots(url):
        raise Blocked("interzis de robots.txt")
    r = session.get(url, timeout=20)
    if r.status_code in (403, 429, 511) or "captcha" in r.text[:3000].lower():
        raise Blocked(f"blocat de site (HTTP {r.status_code} / CAPTCHA)")
    r.raise_for_status()
    time.sleep(DELAY_SECONDS)
    return r


# ---------------------------------------------------------------- extragere
# Facut de: Sommer Miruna Maria

def parse_price(text):
    """'£51.77' -> 51.77 ; '3.499,99 Lei' -> 3499.99 ; '1,299.00' -> 1299.0"""
    if text is None:
        return None
    s = re.sub(r"[^\d.,]", "", str(text))
    if not s:
        return None
    if "," in s and "." in s:            # separatorul zecimal e ultimul aparut
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s:                       # '3499,99' sau '1,299'
        s = s.replace(",", ".") if len(s.split(",")[-1]) == 2 else s.replace(",", "")
    elif s.count(".") == 1 and len(s.split(".")[-1]) == 3:  # '3.499' = mii (stil RO)
        s = s.replace(".", "")
    try:
        return float(s)
    except ValueError:
        return None


def from_json_ld(soup):
    """Majoritatea magazinelor pun datele produsului in <script type=application/ld+json>."""
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except json.JSONDecodeError:
            continue
        items = data if isinstance(data, list) else data.get("@graph", [data])
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "Product":
                offers = item.get("offers") or {}
                if isinstance(offers, list):
                    offers = offers[0] if offers else {}
                price = offers.get("price") or offers.get("lowPrice")
                if price is not None:
                    return item.get("name"), parse_price(price), offers.get("priceCurrency")
    return None


def extract(url, html):
    soup = BeautifulSoup(html, "lxml")
    found = from_json_ld(soup)
    if found:
        title, price, currency = found
    else:
        sel = SITE_SELECTORS.get(urlparse(url).netloc, {})
        title_tag = soup.select_one(sel.get("title", "h1"))
        price_tag = soup.select_one(sel["price"]) if "price" in sel else None
        for generic in GENERIC_PRICE_SELECTORS:
            if price_tag is not None:
                break
            price_tag = soup.select_one(generic)
        title = title_tag.get_text(strip=True) if title_tag else None
        raw = None
        if price_tag is not None:
            raw = price_tag.get("content") or price_tag.get_text(" ", strip=True)
            sup = price_tag.find("sup")
            if sup and not price_tag.get("content"):   # stil eMAG: 1.299<sup>99</sup> Lei
                whole = "".join(price_tag.find_all(string=True, recursive=False)).strip()
                raw = f"{whole},{sup.get_text(strip=True)} {'lei' if 'lei' in raw.lower() else ''}"
        price = parse_price(raw)
        currency = "GBP" if raw and "£" in raw else ("RON" if raw and "lei" in raw.lower() else None)
    if not title and soup.title:
        title = soup.title.get_text(strip=True)
    return {"title": title, "price": price, "currency": currency}


# ---------------------------------------------------------------- date
# Facut de: Manea Monica

def load_watchlist():
    return json.loads(WATCHLIST.read_text(encoding="utf-8")) if WATCHLIST.exists() else []


def save_watchlist(urls):
    DATA_DIR.mkdir(exist_ok=True)
    WATCHLIST.write_text(json.dumps(urls, indent=2, ensure_ascii=False), encoding="utf-8")


def load_history():
    if not HISTORY.exists():
        return []
    with HISTORY.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def last_price(history, url):
    for row in reversed(history):
        if row["url"] == url and row.get("price") is not None:
            return row["price"]
    return None


def append_history(row):
    DATA_DIR.mkdir(exist_ok=True)
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------- comenzi
# Facut de: add, remove, check - Manea Monica; discover, main - Iliescu Ioana Melisa;
#            history, export, report - Iacob Andra

def cmd_add(args):
    urls = load_watchlist()
    for u in args.urls:
        if u not in urls:
            urls.append(u)
    save_watchlist(urls)
    print(f"Urmaresc {len(urls)} produse.")


def cmd_discover(args):
    """La fel ca ro_scraper.py: robots.txt -> Sitemap: -> <loc>."""
    base = args.site.rstrip("/")
    r = session.get(base + "/robots.txt", timeout=15)
    sitemaps = [l.split(":", 1)[1].strip() for l in r.text.splitlines()
                if l.lower().startswith("sitemap:")]
    if not sitemaps:
        sys.exit("Nu am gasit niciun Sitemap in robots.txt")
    product_urls = []
    queue = sitemaps[:]
    while queue and len(product_urls) < args.limit:
        sm = queue.pop(0)
        content = fetch(sm).content
        if content[:2] == b"\x1f\x8b":       # sitemap comprimat (.xml.gz)
            content = gzip.decompress(content)
        soup = BeautifulSoup(content, "xml")
        if soup.find("sitemapindex"):          # sitemap care contine alte sitemap-uri
            queue.extend(loc.text.strip() for loc in soup.find_all("loc"))
            continue
        for loc in soup.find_all("loc"):
            if re.search(args.pattern, loc.text):
                product_urls.append(loc.text.strip())
    urls = load_watchlist()
    new = [u for u in product_urls[: args.limit] if u not in urls]
    save_watchlist(urls + new)
    print(f"Adaugate {len(new)} produse din sitemap (total {len(urls) + len(new)}).")


def cmd_remove(args):
    urls = [u for u in load_watchlist() if u not in args.urls]
    save_watchlist(urls)
    print(f"Urmaresc {len(urls)} produse.")


def cmd_check(args):
    urls = load_watchlist()
    if not urls:
        sys.exit("Lista e goala. Foloseste `add` sau `discover`.")
    history = load_history()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    changes = []
    for url in urls:
        row = {"timestamp": now, "url": url}
        try:
            row.update(extract(url, fetch(url).content))
            row["status"] = "ok" if row["price"] is not None else "fara pret"
        except Blocked as e:
            row.update(title=None, price=None, currency=None, status=str(e))
        except RequestsError as e:
            row.update(title=None, price=None, currency=None, status=f"eroare: {e.__class__.__name__}")
        append_history(row)

        old = last_price(history, url)
        new = row["price"]
        if new is None:
            print(f"  ?  {url}  ->  {row['status']}")
            if row["status"].startswith("blocat"):
                print("     Site-ul blocheaza accesul automat; ma opresc aici.")
                break
            continue
        if old is None:
            tag = "NOU"
        elif new < old:
            tag = f"SCADERE {old} -> {new} ({(new - old) / old:+.1%})"
            changes.append((row, old))
        elif new > old:
            tag = f"CRESTERE {old} -> {new} ({(new - old) / old:+.1%})"
            changes.append((row, old))
        else:
            tag = "neschimbat"
        print(f"  {new:>10.2f} {row['currency'] or ''}  {row['title'][:60] if row['title'] else url}  [{tag}]")

    drops = [(r, o) for r, o in changes if r["price"] < o
             and (o - r["price"]) / o * 100 >= args.alert]
    if drops:
        print(f"\n*** {len(drops)} reduceri de cel putin {args.alert}%:")
        for r, o in drops:
            print(f"    {r['title']}: {o} -> {r['price']}  {r['url']}")


def cmd_history(args):
    rows = [r for r in load_history() if not args.url or r["url"] == args.url]
    by_url = {}
    for r in rows:
        by_url.setdefault(r["url"], []).append(r)
    for url, rs in by_url.items():
        title = next((r["title"] for r in reversed(rs) if r.get("title")), url)
        prices = [r["price"] for r in rs if r.get("price") is not None]
        print(f"\n{title}\n  {url}")
        if prices:
            print(f"  min {min(prices)}  max {max(prices)}  ultimul {prices[-1]}  ({len(prices)} verificari)")
        for r in rs[-10:]:
            print(f"    {r['timestamp']}  {r['price'] if r['price'] is not None else '-':>10}  {r['status']}")


def cmd_export(args):
    rows = load_history()
    out = DATA_DIR / "price_history.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["timestamp", "url", "title", "price", "currency", "status"])
        w.writeheader()
        w.writerows(rows)
    print(f"Scris {len(rows)} randuri in {out}")


def sparkline(prices, w=320, h=60):
    if len(prices) < 2:
        return ""
    lo, hi = min(prices), max(prices)
    span = (hi - lo) or 1
    pts = " ".join(f"{i * w / (len(prices) - 1):.1f},{h - 5 - (p - lo) / span * (h - 10):.1f}"
                   for i, p in enumerate(prices))
    return (f'<svg viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
            f'<polyline points="{pts}" fill="none" stroke="#2563eb" stroke-width="2"/></svg>')


def cmd_report(args):
    by_url = {}
    for r in load_history():
        by_url.setdefault(r["url"], []).append(r)
    cards = []
    for url, rs in by_url.items():
        ok = [r for r in rs if r.get("price") is not None]
        title = next((r["title"] for r in reversed(rs) if r.get("title")), url)
        cur = ok[-1].get("currency") or "" if ok else ""
        if ok:
            prices = [r["price"] for r in ok]
            first, last = prices[0], prices[-1]
            diff = (last - first) / first * 100 if first else 0
            cls = "down" if diff < 0 else ("up" if diff > 0 else "")
            stats = (f'<div class="price">{last:,.2f} {cur}</div>'
                     f'<div class="{cls}">{diff:+.1f}% fata de prima verificare</div>'
                     f'<div class="muted">min {min(prices):,.2f} &middot; max {max(prices):,.2f}'
                     f' &middot; {len(prices)} verificari &middot; ultima {ok[-1]["timestamp"][:16]}</div>')
        else:
            stats = f'<div class="muted">fara pret: {htmllib.escape(rs[-1]["status"])}</div>'
        cards.append(f'<div class="card"><a href="{htmllib.escape(url)}">{htmllib.escape(title)}</a>'
                     f'{stats}{sparkline([r["price"] for r in ok])}</div>')
    page = f"""<!doctype html><html lang="ro"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Price tracker</title>
<style>body{{font-family:system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem;background:#f8fafc;color:#0f172a}}
.card{{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:1rem;margin:1rem 0}}
.card a{{font-weight:600;color:#0f172a}} .price{{font-size:1.5rem;margin:.4rem 0}}
.down{{color:#15803d}} .up{{color:#b91c1c}} .muted{{color:#64748b;font-size:.9rem}} svg{{margin-top:.5rem;max-width:100%}}</style>
</head><body><h1>Price tracker</h1><p class="muted">Generat {datetime.now():%Y-%m-%d %H:%M}</p>
{''.join(cards) or '<p>Nu exista date inca. Ruleaza check.</p>'}</body></html>"""
    out = DATA_DIR / "raport.html"
    DATA_DIR.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"Raport: {out}")


def main():
    p = argparse.ArgumentParser(description="Price tracker simplu")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add"); a.add_argument("urls", nargs="+"); a.set_defaults(fn=cmd_add)
    d = sub.add_parser("discover"); d.add_argument("site")
    d.add_argument("--limit", type=int, default=20)
    d.add_argument("--pattern", default=r".", help="regex pentru URL-urile de produs, ex: /cpd/")
    d.set_defaults(fn=cmd_discover)
    c = sub.add_parser("check"); c.add_argument("--alert", type=float, default=5.0,
                                               help="prag reducere in procente (implicit 5)")
    c.set_defaults(fn=cmd_check)
    h = sub.add_parser("history"); h.add_argument("url", nargs="?"); h.set_defaults(fn=cmd_history)
    e = sub.add_parser("export"); e.set_defaults(fn=cmd_export)
    rm = sub.add_parser("remove"); rm.add_argument("urls", nargs="+"); rm.set_defaults(fn=cmd_remove)
    rp = sub.add_parser("report"); rp.set_defaults(fn=cmd_report)
    args = p.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
