"""Scrape the Forum Groningen film agenda into films.json for the static site.

Usage: python scrape.py            (writes films.json, info cache, debug HTML)
       python scrape.py --selftest  (parser check on a synthetic card, no network)
"""
import json, re, sys, time, unicodedata
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

BASE = "https://forum.nl"
AGENDA = BASE + "/nl/agenda?categorie=film&p={}"
UA = {"User-Agent": "forum-films personal agenda (github.com/L-Dot/forum-films)"}
TIME = re.compile(r"(\d{1,2}:\d{2})\s*[-–]\s*\d{1,2}:\d{2}")
STATUS = re.compile(r"Uitverkocht|Laatste kaarten|Reeds gestart")
NOISE = re.compile(r"€\s*\d+,\d{2}|Gratis|\bTickets\b|Aanmelden|Meer info|Reeds gestart|Uitverkocht")
OUT, CACHE, DEBUG = Path("films.json"), Path("info.json"), Path("debug")
s = requests.Session(); s.headers.update(UA)


def get(url, tries=3):
    for i in range(tries):
        r = s.get(url, timeout=30)
        if r.status_code == 429:  # Forum rate-limits bursts: back off and retry
            time.sleep(10 * (i + 1)); continue
        r.raise_for_status(); time.sleep(1.5)
        return r.text
    raise RuntimeError(f"rate limited: {url}")


def parse_agenda(html):
    """Each listing is the smallest element around one '?date=' link that also holds a time range."""
    soup, shows, seen = BeautifulSoup(html, "html.parser"), [], set()
    for a in soup.select('a[href*="?date="]'):
        href = urljoin(BASE, a["href"])
        if "/nl/agenda/" not in href or href in seen:
            continue
        card = a
        while card.parent is not None:
            links = {x["href"] for x in card.select('a[href*="?date="]')}
            if len(links) > 1:
                card = None; break
            if TIME.search(card.get_text(" ")) or "Hele dag" in card.get_text(" "):
                break
            card = card.parent
        if card is None or card.parent is None:
            continue
        seen.add(href)
        text = " ".join(card.get_text(" ").split())
        head = card.find(["h2", "h3", "h4"])
        title = " ".join((head or max(card.select("a"), key=lambda x: len(x.get_text(strip=True)))).get_text(" ").split())
        m, u = TIME.search(text), urlparse(href)
        if not m or not title:
            continue  # all-day and première markers are not screenings
        st = STATUS.search(text)
        tag = NOISE.sub(" ", TIME.sub(" ", text.replace(title, " ", 1)))
        shows.append({"d": parse_qs(u.query)["date"][0], "t": m.group(1).zfill(5), "title": title,
                      "tag": " ".join(tag.split()), "st": st.group(0) if st else "Tickets",
                      "path": u.path.split("/nl/agenda/", 1)[1].strip("/")})
    return shows


def meta(soup, *names):
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return tag["content"].strip()


def field(text, label, pat=r"(.+?)"):
    m = re.search(rf"\b{label}\s*:?\s*{pat}(?:\s{{2,}}|\n|$)", text)
    return m.group(1).strip() if m else None


def film_info(path):
    """Description, image and credits from the film's own Forum page (labels are best-effort)."""
    soup = BeautifulSoup(get(f"{BASE}/nl/agenda/{path}"), "html.parser")
    text = soup.get_text("\n")
    canon = soup.find("link", rel="canonical")
    year = field(text, "Jaar", r"(\d{4})")
    mins = field(text, "(?:Duur|Speelduur)", r"(\d{2,3})")
    return {"url": canon["href"] if canon else f"{BASE}/nl/agenda/{path}",
            "desc": meta(soup, "og:description", "description"), "img": meta(soup, "og:image"),
            "dir": field(text, "Regie"), "year": int(year) if year else None,
            "min": int(mins) if mins else None, "land": field(text, "Land")}


def slug(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t.replace("'", "")).strip("-")


def clean_title(t):
    t = re.sub(r"^(Classics|Docs|Kinderfilmspecial|Film x Philosophy|IFFR Special|Knit-along|Cinekid Presenteert):\s*", "", t)
    t = re.sub(r"\s*[-–]\s*\d+\w* anniversary.*$", "", t, flags=re.I)
    return re.sub(r"\s*\[[^\]]*\]|\s*\((NL|\d+\+|Extended Edition)\)", "", t).strip()


def letterboxd(title, year):
    """Guess the Letterboxd slug, accept it only if the year matches. Letterboxd may block CI servers; then skip."""
    for sl in ([f"{slug(title)}-{year}"] if year else []) + [slug(title)]:
        try:
            r = s.get(f"https://letterboxd.com/film/{sl}/", timeout=20); time.sleep(1.5)
        except requests.RequestException:
            return None
        if r.status_code != 200:
            continue
        soup = BeautifulSoup(r.text, "html.parser")
        og = meta(soup, "og:title") or ""
        if year and str(year) not in og:
            continue
        rating = re.match(r"([\d.]+)", meta(soup, "twitter:data2") or "")
        poster = None
        ld = soup.find("script", type="application/ld+json")
        if ld:
            try:
                poster = json.loads(re.sub(r"/\*.*?\*/", "", ld.string, flags=re.S)).get("image")
            except (ValueError, AttributeError):
                pass
        return {"url": r.url, "rating": float(rating.group(1)) if rating else None, "poster": poster}
    return None


def main():
    DEBUG.mkdir(exist_ok=True)
    shows = []
    for p in range(1, 40):
        html = get(AGENDA.format(p))
        if p == 1:
            (DEBUG / "agenda-p1.html").write_text(html)
        page = parse_agenda(html)
        new = [x for x in page if x not in shows]
        if not new:
            break
        shows += new
    if len(shows) < 20:  # parser broke on a site change: keep the old data instead of publishing an empty site
        sys.exit(f"Only {len(shows)} screenings parsed; see debug/agenda-p1.html")

    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    first = {}
    for x in shows:
        first.setdefault(x["title"], x["path"])
    for title, path in first.items():
        if path in cache:
            continue
        try:
            info = film_info(path)
            if not cache:
                (DEBUG / "film-page.html").write_text(get(f"{BASE}/nl/agenda/{path}"))
            info["lb"] = letterboxd(clean_title(title), info["year"])
            cache[path] = info
            print("info:", title, "| lb:", bool(info["lb"]))
        except Exception as e:  # one bad page must not stop the run
            print("skip info:", title, e)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    OUT.write_text(json.dumps({"updated": datetime.now(timezone.utc).isoformat(timespec="minutes"), "shows": shows,
                               "info": {p: cache[p] for p in first.values() if p in cache}}, ensure_ascii=False))
    print(f"{len(shows)} screenings, {len(first)} films")


def selftest():
    html = """<div class=day><h2>Morgen</h2>
      <div class=card><a href="/nl/agenda/film/paper-tiger?date=05-12-2026"><img></a>
        <h3><a href="/nl/agenda/film/paper-tiger?date=05-12-2026">Paper Tiger</a></h3>
        <span>Film</span><span>Laatste kaarten</span><span>Drama</span><span>21:20 - 23:25</span><span>€ 15,00</span><a>Tickets</a></div>
      <div class=card><h3><a href="/nl/agenda/docs-naza?date=06-12-2026">Docs: Naza</a></h3>
        <span>Doc</span><span>14:40 - 16:00</span><span>€ 13,00</span><span>Uitverkocht</span></div></div>"""
    a, b = parse_agenda(html)
    assert a == {"d": "05-12-2026", "t": "21:20", "title": "Paper Tiger", "tag": "Film Laatste kaarten Drama",
                 "st": "Laatste kaarten", "path": "film/paper-tiger"}, a
    assert b["st"] == "Uitverkocht" and b["path"] == "docs-naza" and b["tag"] == "Doc", b
    assert clean_title("Classics: Rocky - 50th Anniversary") == "Rocky" and slug("Forêt ivre") == "foret-ivre"
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
