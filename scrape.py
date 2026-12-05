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


def txt(el):
    return " ".join(el.get_text(" ").split()) if el else ""


def parse_agenda(html):
    """One .ticket-row per screening (Forum markup as of Dec 2026)."""
    shows = []
    for row in BeautifulSoup(html, "html.parser").select(".ticket-row"):
        a, m = row.select_one("a.link-event[href]"), TIME.search(txt(row.select_one(".time")))
        if not a or not m:
            continue  # all-day and première markers are not screenings
        u, btn = urlparse(urljoin(BASE, a["href"])), row.select_one(".btn-ticket")
        href = btn.get("data-href", "") if btn else ""
        shows.append({"d": parse_qs(u.query)["date"][0], "t": m.group(1).zfill(5),
                      "title": txt(row.select_one(".title")) or a.get("data-title", ""),
                      "tag": " ".join(txt(x) for x in row.select(".tag-wrapper > *")),
                      "st": "Uitverkocht" if btn and "btn-sold-out" in btn.get("class", []) else (txt(btn) or "Tickets"),
                      "tk": href.split("?date=")[0] if "tickets.forum.nl" in href else None,
                      "path": u.path.split("/nl/agenda/", 1)[1].strip("/")})
    return shows


def meta(soup, *names):
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return tag["content"].strip()


def num(s):
    m = re.search(r"\d+", s or "")
    return int(m.group()) if m else None


def film_info(path, html=None):
    """Intro text, image and credits (.credits-inside title/content pairs) from the film's Forum page."""
    soup = BeautifulSoup(html or get(f"{BASE}/nl/agenda/{path}"), "html.parser")
    cred = {txt(c.select_one(".title")): txt(c.select_one(".content")) for c in soup.select(".credits-inside")}
    canon = soup.find("link", rel="canonical")
    return {"url": canon["href"] if canon else f"{BASE}/nl/agenda/{path}",
            "desc": txt(soup.select_one(".text.intro")) or meta(soup, "og:description", "description"),
            "img": meta(soup, "og:image"), "dir": cred.get("Regie"), "year": num(cred.get("Jaar")),
            "min": num(cred.get("Duur")), "land": cred.get("Land")}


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
    # Trimmed copy of two real Forum agenda rows.
    html = """<div class="ticket-row open-in-preview overview is-link space-b">
      <a data-title="Paper Tiger" href="https://forum.nl/nl/agenda/film/paper-tiger?date=05-12-2026" class="link-event"></a>
      <div class="content"><h5 class="title">Paper Tiger</h5><div class="tag-wrapper"><span class="tag"> Film </span>
        <span class="tag"> Drama </span><span class="extra-info"> English subtitles </span></div></div>
      <div class="time item"><p> 11:15 <span class="space">-</span> 13:20 </p></div><div class="ticket item"><p>&#x20AC; 15,00</p></div>
      <button data-href="https://tickets.forum.nl/mtTicket/performance/10393594?lang=nl&amp;format=&amp;stlt=gf?date=05-12-2026" class="btn btn-ticket "> Tickets </button></div>
    <div class="ticket-row"><a href="https://forum.nl/nl/agenda/film/classics-amelie-25th-anniversary?date=06-12-2026" class="link-event"></a>
      <h5 class="title">Classics: Amélie</h5><div class="tag-wrapper"><span class="tag"> Film </span><span class="extra-info"> Special </span></div>
      <div class="time item"><p> 15:30 <span class="space">-</span> 17:40 </p></div>
      <button data-href="https://forum.nl/nl/agenda/film/classics-amelie-25th-anniversary?date=06-12-2026" class="btn btn-ticket btn-sold-out "> Uitverkocht </button></div>"""
    a, b = parse_agenda(html)
    assert a == {"d": "05-12-2026", "t": "11:15", "title": "Paper Tiger", "tag": "Film Drama English subtitles", "st": "Tickets",
                 "tk": "https://tickets.forum.nl/mtTicket/performance/10393594?lang=nl&format=&stlt=gf", "path": "film/paper-tiger"}, a
    assert b["st"] == "Uitverkocht" and b["tk"] is None and b["tag"] == "Film Special", b
    film = """<link rel="canonical" href="https://forum.nl/nl/agenda/film/hen" /><div class="text intro"><p>Wat als de heldin een kip is?</p></div>
      <div class="credits-inside"><p class="title">Regie</p><p class="content">Gy&#xF6;rgy P&#xE1;lfi</p></div>
      <div class="credits-inside"><p class="title">Duur</p><p class="content">97 min</p></div>
      <div class="credits-inside"><p class="title">Jaar</p><p class="content">2025</p></div>"""
    i = film_info("film/hen", film)
    assert (i["dir"], i["min"], i["year"], i["desc"]) == ("György Pálfi", 97, 2025, "Wat als de heldin een kip is?"), i
    assert clean_title("Classics: Rocky - 50th Anniversary") == "Rocky" and slug("Forêt ivre") == "foret-ivre"
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
