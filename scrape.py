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
LBV = 2  # bump when the Letterboxd matcher improves, to retry earlier misses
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


PREFIX = re.compile(r"^(?:Classics|Docs|Kinderfilmspecial|Film x Philosophy|IFFR Special|Knit-along|Cinekid Presenteert"
                    r"|National Theatre Live|Framed X Kaboom Anime|Premièrefeest|Concertfilm)\b:?\s*", re.I)


def clean_title(t):
    t = PREFIX.sub("", t)
    t = re.sub(r"\s*[-–]\s*\d+\w* anniversary.*$", "", t, flags=re.I)
    return re.sub(r"\s*\[[^\]]*\]|\s*\((NL|\d+\+|Extended Edition)\)", "", t).strip()


def candidates(title, tags):
    """Titles to look up, best first: the film named in the labels ("Film: X", "... / X"), the cleaned title, the part after the last colon."""
    out = [m.strip() for m in re.findall(r"Film:\s*(.+?)(?:,|$)", tags)]
    out += [m.strip() for m in re.findall(r"\s/\s*(.+?)(?:,|$)", tags)]
    t = clean_title(title)
    out += [t, clean_title(t.rsplit(": ", 1)[-1])]
    return [c for i, c in enumerate(out) if c and c not in out[:i]]


def near(year, years):
    return not year or not years or any(abs(year - y) <= 1 for y in years)  # Forum and Letterboxd often differ by a year


def wd_pick(ids, entities, year):
    """First Wikidata hit that has a Letterboxd ID (P6127) and a release year (P577) within a year of Forum's."""
    for i in ids:
        c = entities.get(i, {}).get("claims", {})
        lb = [x["mainsnak"]["datavalue"]["value"] for x in c.get("P6127", []) if "datavalue" in x["mainsnak"]]
        years = {int(x["mainsnak"]["datavalue"]["value"]["time"][1:5]) for x in c.get("P577", []) if "datavalue" in x["mainsnak"]}
        if lb and near(year, years):
            return lb[0]


def wikidata_slug(title, year):
    """Wikidata searches Dutch and English titles and knows the Letterboxd slug, which solves translated titles."""
    api = "https://www.wikidata.org/w/api.php"
    try:
        ids = [x["id"] for x in s.get(api, params={"action": "wbsearchentities", "search": title, "language": "nl", "uselang": "nl",
                                                    "type": "item", "limit": 7, "format": "json"}, timeout=20).json().get("search", [])]
        if not ids:
            return None
        ents = s.get(api, params={"action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"}, timeout=20).json()
        return wd_pick(ids, ents.get("entities", {}), year)
    except (requests.RequestException, ValueError, KeyError):
        return None
    finally:
        time.sleep(1)


def lb_page(sl, year):
    try:
        r = s.get(f"https://letterboxd.com/film/{sl}/", timeout=20); time.sleep(1.5)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    if not near(year, {int(y) for y in re.findall(r"\((\d{4})\)", meta(soup, "og:title") or "")}):
        return None
    rating = re.match(r"([\d.]+)", meta(soup, "twitter:data2") or "")
    poster = None
    ld = soup.find("script", type="application/ld+json")
    if ld:
        try:
            poster = json.loads(re.sub(r"/\*.*?\*/", "", ld.string, flags=re.S)).get("image")
        except (ValueError, AttributeError):
            pass
    return {"url": r.url, "rating": float(rating.group(1)) if rating else None, "poster": poster}


def letterboxd(title, tags, year):
    """Try each candidate title: Wikidata's Letterboxd slug first, then guessed slugs. Letterboxd may block CI servers; then skip."""
    for i, t in enumerate(candidates(title, tags)):
        y = None if i == 0 and "Film:" in tags else year  # a series night's own year says nothing about the film it shows
        for sl in dict.fromkeys(filter(None, [wikidata_slug(t, y), y and f"{slug(t)}-{y}", slug(t)])):
            hit = lb_page(sl, y)
            if hit:
                return hit
    return None


def debug_pages():
    html = get(BASE + "/nl/film/filmseries-specials")
    (DEBUG / "series.html").write_text(html)
    links = {urljoin(BASE, a["href"]).split("?")[0] for a in BeautifulSoup(html, "html.parser").select("a[href]")}
    for u in sorted(l for l in links if l.startswith(BASE + "/nl/") and "/nl/agenda" not in l and l.count("/") == 4)[:25]:
        try:
            (DEBUG / f"series-{u.rsplit('/', 1)[1]}.html").write_text(get(u))
        except Exception as e:
            print("debug skip", u, e)


def main():
    DEBUG.mkdir(exist_ok=True)
    shows, skipped = [], []
    for p in range(1, 40):
        html = get(AGENDA.format(p))
        if p == 1:
            (DEBUG / "agenda-p1.html").write_text(html)
        page = parse_agenda(html)
        skipped.extend(str(r) for r in BeautifulSoup(html, "html.parser").select(".ticket-row") if not TIME.search(txt(r.select_one(".time"))))
        new = [x for x in page if x not in shows]
        if not new:
            break
        shows += new
    (DEBUG / "agenda-no-time.html").write_text("\n<!-- row -->\n".join(skipped))
    debug_pages()  # shortcut: temporary, saves raw HTML so the series parser can be written; remove once it exists
    if len(shows) < 20:  # parser broke on a site change: keep the old data instead of publishing an empty site
        sys.exit(f"Only {len(shows)} screenings parsed; see debug/agenda-p1.html")

    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    first, tags = {}, {}
    for x in shows:
        first.setdefault(x["title"], x["path"]); tags.setdefault(x["title"], x["tag"])
    for title, path in first.items():
        info = cache.get(path)
        try:
            if not info:
                info = film_info(path)
                if not cache:
                    (DEBUG / "film-page.html").write_text(get(f"{BASE}/nl/agenda/{path}"))
            if not info.get("lb") and info.get("lbv", 0) < LBV:  # retry misses once per matcher version, not every night
                info["lb"], info["lbv"] = letterboxd(title, tags[title], info["year"]), LBV
                print("info:", title, "| lb:", bool(info["lb"]))
            cache[path] = info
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
    assert candidates("Het boek was beter! 2026", "Film Film: The Talented Mr. Ripley")[0] == "The Talented Mr. Ripley"
    assert candidates("Koolhovens Keuze 2026", "Film Grote Vertellers Vrijheid / V for Vendetta")[0] == "V for Vendetta"
    assert candidates("Premièrefeest La La Land - 10th Anniversary", "Film")[0] == "La La Land"
    assert candidates("Framed X Kaboom Anime: 3x3 Eyes", "Film")[0] == "3x3 Eyes"
    assert candidates("Film x Philosophy: Blade Runner: The Final Cut", "Film") == ["Blade Runner: The Final Cut", "The Final Cut"]
    ents = {"Q1": {"claims": {"P577": [{"mainsnak": {"datavalue": {"value": {"time": "+2021-10-22T00:00:00Z"}}}}]}},
            "Q2": {"claims": {"P6127": [{"mainsnak": {"datavalue": {"value": "the-french-dispatch"}}}],
                              "P577": [{"mainsnak": {"datavalue": {"value": {"time": "+2021-10-22T00:00:00Z"}}}}]}}}
    assert wd_pick(["Q1", "Q2"], ents, 2020) == "the-french-dispatch" and wd_pick(["Q2"], ents, 2010) is None
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
