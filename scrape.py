"""Scrape the Forum Groningen film agenda into films.json for the static site.

Usage: python scrape.py            (writes films.json, info.json, halls.json, seen.json and debug/*.html)
       python scrape.py --selftest  (parser checks on trimmed real HTML, no network)
"""
import json, re, sys, time, unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs

import requests
from bs4 import BeautifulSoup

BASE = "https://forum.nl"
AGENDA = BASE + "/nl/agenda?categorie=film&p={}"
UA = {"User-Agent": "forum-films personal agenda (github.com/L-Dot/forum-films)"}
TIME = re.compile(r"(\d{1,2}:\d{2})\s*[-–]\s*(\d{1,2}:\d{2})")
MINS = re.compile(r"(\d+)(?:\s|&nbsp;|\xa0)*mins")  # Letterboxd footer line "106 mins"
OUT, CACHE, DEBUG, SEEN = Path("films.json"), Path("info.json"), Path("debug"), Path("seen.json")
LBV = 4  # bump when the Letterboxd matcher improves: films without a match are tried again once
LBV_ALL = 3  # bump to re-check films that already have a match too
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
        a, when = row.select_one("a.link-event[href]"), txt(row.select_one(".time"))
        m = TIME.search(when)
        u = urlparse(urljoin(BASE, a["href"])) if a else None
        if not u or "/nl/agenda/" not in u.path:
            continue  # umbrella pages like a festival overview are not films
        btn = row.select_one(".btn-ticket")
        href = btn.get("data-href", "") if btn else ""
        shows.append({"d": parse_qs(u.query)["date"][0], "t": m.group(1).zfill(5) if m else "", "e": m.group(2).zfill(5) if m else "",
                      "pre": None if m else when,  # e.g. "Première": a date without a screening time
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
            "img": meta(soup, "og:image"), "poster": (soup.select_one(".poster-img img[src]") or {}).get("src"), "dir": cred.get("Regie"), "year": num(cred.get("Jaar")),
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
    out += [t, re.sub(r":?\s*(Part|Deel|Chapter)\s+(One|1|I)$", "", t, flags=re.I).strip(), clean_title(t.rsplit(": ", 1)[-1])]  # "Dune: Part One" is plain "Dune" on Letterboxd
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
    """Wikidata searches Dutch, then English titles and knows the Letterboxd slug, which solves translated titles and aliases."""
    api = "https://www.wikidata.org/w/api.php"
    for lang in ("nl", "en"):
        try:
            ids = [x["id"] for x in s.get(api, params={"action": "wbsearchentities", "search": title, "language": lang, "uselang": lang,
                                                        "type": "item", "limit": 7, "format": "json"}, timeout=20).json().get("search", [])]
            if ids:
                ents = s.get(api, params={"action": "wbgetentities", "ids": "|".join(ids), "props": "claims", "format": "json"}, timeout=20).json()
                hit = wd_pick(ids, ents.get("entities", {}), year)
                if hit:
                    return hit
        except (requests.RequestException, ValueError, KeyError):
            pass
        finally:
            time.sleep(1)
    return None


def same_director(forum, lb):
    """True if any Forum director's surname appears in Letterboxd's director line (accents and case ignored)."""
    norm = lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    names = [n.split()[-1] for n in re.split(r",|\ben\b|&|\band\b", norm(forum)) if n.split()]
    return any(n in norm(lb) for n in names)


def lb_page(sl, year, director=None):
    try:
        r = s.get(f"https://letterboxd.com/film/{sl}/", timeout=20); time.sleep(1.5)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        return None
    soup = BeautifulSoup(r.text, "html.parser")
    years = [int(y) for y in re.findall(r"\((\d{4})\)", meta(soup, "og:title") or "")]
    if not near(year, years):
        return None
    lb_dir = meta(soup, "twitter:data1") or ""  # "Directed by" line; rules out same-title films (e.g. a 1976 "Rocky" that is not Rocky)
    if director and lb_dir and not same_director(director, lb_dir):
        return None
    rating = re.match(r"([\d.]+)", meta(soup, "twitter:data2") or "")
    poster = None
    ld = soup.find("script", type="application/ld+json")
    if ld:
        try:
            poster = json.loads(re.sub(r"/\*.*?\*/", "", ld.string, flags=re.S)).get("image")
        except (ValueError, AttributeError):
            pass
    mins = MINS.search(r.text)
    dirs = {a["href"]: txt(a) for a in soup.select('a[href^="/director/"]') if txt(a)}  # the director's own Letterboxd page
    return {"url": r.url, "rating": float(rating.group(1)) if rating else None, "poster": poster,
            "year": years[0] if years else None, "min": int(mins.group(1)) if mins else None,
            "dirs": [[n, "https://letterboxd.com" + h] for h, n in list(dirs.items())[:4]]}


def letterboxd(title, tags, year, director=None):
    """Try each candidate title: Wikidata's Letterboxd slug first, then guessed slugs. Letterboxd may block CI servers; then skip."""
    for i, t in enumerate(candidates(title, tags)):
        series_night = i == 0 and "Film:" in tags
        y, dr = (None, None) if series_night else (year, director)  # a series night's own year/director say nothing about the film it shows
        for sl in dict.fromkeys(filter(None, [wikidata_slug(t, y), y and f"{slug(t)}-{y}", slug(t)])):
            hit = lb_page(sl, y, dr)
            if hit:
                return hit
    return None


MONTHS = {m: i + 1 for i, m in enumerate("januari februari maart april mei juni juli augustus september oktober november december".split())}
HALLS = Path("halls.json")


def hall_key(d, t):
    dd, mm, _ = d.split("-")
    return f"{int(dd)}-{int(mm)} {t}"


def parse_halls(html):
    """Film page agenda: .calendar-day ("Dinsdag 8 december") > .ticket-row[data-location] with a .time. Returns {"8-12 18:45": hall}."""
    out = {}
    for day in BeautifulSoup(html, "html.parser").select(".calendar-day"):
        m = re.search(r"(\d{1,2})\s+([a-z]+)", txt(day.select_one(".date-title")).lower())
        if not m or m.group(2) not in MONTHS:
            continue
        for row in day.select(".ticket-row[data-location]"):
            t = TIME.search(txt(row.select_one(".time")))
            if t:
                out[f"{int(m.group(1))}-{MONTHS[m.group(2)]} {t.group(1).zfill(5)}"] = row["data-location"].strip()
    return out


def add_halls(shows):
    """Each film page lists its screenings with the hall; fetch a page only when one of its screenings has no known hall yet."""
    # shortcut: a hall change for an already-known screening is not picked up; clear halls.json if Forum moves screenings around
    halls = json.loads(HALLS.read_text()) if HALLS.exists() else {}
    for path in dict.fromkeys(x["path"] for x in shows if x["t"] and hall_key(x["d"], x["t"]) not in halls.get(x["path"], {})):
        try:
            halls.setdefault(path, {}).update(parse_halls(get(f"{BASE}/nl/agenda/{path}")))
        except Exception as e:  # a missing hall is cosmetic; keep going
            print("skip halls:", path, e)
    live = {x["path"] for x in shows}
    HALLS.write_text(json.dumps({p: v for p, v in halls.items() if p in live}, ensure_ascii=False, indent=1))
    for x in shows:
        x["zaal"] = halls.get(x["path"], {}).get(hall_key(x["d"], x["t"])) if x["t"] else None


def agenda_path(url):
    u = urljoin(BASE, url).split("?")[0]
    return u.split("/nl/agenda/", 1)[1].strip("/") if "/nl/agenda/" in u else None


def parse_series(html):
    """Forum's series page: h2 sections "Filmspecials" and "Filmseries" with h3 cards, plus retrospective blocks with a "Naar films" button."""
    soup, series, specials, section = BeautifulSoup(html, "html.parser"), [], [], None
    for el in soup.find_all(["h2", "h3"]):
        name, cls = txt(el), el.get("class", [])
        if el.name == "h2" and "content-title" in cls:
            section = name
        elif el.name == "h2":
            box = next((x for x in list(el.parents)[:3] if x.select_one("a[href]")), None)  # stay inside the retrospective's own block
            btn = [x for x in box.select("a[href]") if "Naar films" in txt(x)] if box else []
            if btn:
                series.append({"name": name, "kind": "retro", "url": urljoin(BASE, btn[0]["href"])})
        elif el.find_parent("a", href=True) and section in ("Filmspecials", "Filmseries"):
            url = urljoin(BASE, el.find_parent("a", href=True)["href"]).split("?")[0]
            if section == "Filmspecials":
                specials.append(agenda_path(url))
            else:
                series.append({"name": name, "kind": "reeks", "url": url})
    return series, [x for x in specials if x]


def series_members(html):
    """Agenda links on a series page, except a "Misschien vind je dit ook leuk" block (other events). Other related-item
    blocks hold the series' own films (Bergman, Film x Philosophy), so those stay."""
    def other(a):
        b = a.find_parent(class_="contentblock-relatedItems")
        h = b and b.find(["h1", "h2", "h3"])
        return bool(h and re.search(r"misschien|ook leuk|ook interessant", h.get_text(" "), re.I))
    return sorted({p for a in BeautifulSoup(html, "html.parser").select('a[href*="/nl/agenda/"]') if not other(a) and (p := agenda_path(a["href"]))})


def load_series():
    html = get(BASE + "/nl/film/filmseries-specials")
    (DEBUG / "series.html").write_text(html)
    series, specials = parse_series(html)
    for x in series:
        p = agenda_path(x["url"])
        try:
            x["paths"] = [p] if p else series_members(get(x["url"]))
        except Exception as e:  # one broken landing page must not drop the rest
            print("skip series:", x["name"], e); x["paths"] = []
    return series, specials


def update_news(shows, series, now, path=SEEN, days=14):
    """Remember when each film, screening and series first appeared (seen.json) and list what is new in the last `days`.
    The first run only records a baseline: whatever is already on the agenda then is not "new"."""
    seen = json.loads(path.read_text()) if path.exists() else None
    stamp = "" if seen is None else now
    seen = seen or {"films": {}, "shows": {}, "series": {}}
    key = lambda x: f'{x["path"]}|{x["d"]}|{x["t"]}'
    for x in shows:
        seen["films"].setdefault(x["title"], stamp)  # films keep their date, so one that comes back later isn't new again
        if x["t"]:
            seen["shows"].setdefault(key(x), stamp)
    for x in series:
        seen["series"].setdefault(x["name"], stamp)
    live = {key(x) for x in shows if x["t"]}
    seen["shows"] = {k: v for k, v in seen["shows"].items() if k in live}
    cut = (datetime.fromisoformat(now) - timedelta(days=days)).isoformat(timespec="minutes")
    recent = lambda v: bool(v) and v >= cut
    titles, path_title = {x["title"] for x in shows}, {x["path"]: x["title"] for x in shows}
    names = {x["name"] for x in series}
    # Gone: a film or series that was on the agenda last run and isn't now. A film only counts once it has had the
    # label "Laatste voorstelling" (otherwise it may just have a day without screenings). When more than half vanish
    # at once the scrape went wrong, not Forum; a title that comes back is no longer gone.
    final = seen.setdefault("final", {})
    for x in shows:
        if re.search(r"laatste voorstelling", x.get("tag", ""), re.I):
            final[x["title"]] = now
    gone, prev = seen.setdefault("gone", {}), seen.get("live")
    if prev and stamp:
        for what, before, cur in (("film", prev["films"], titles), ("reeks", prev["series"], names)):
            lost = set(before) - cur
            if len(lost) <= max(5, len(before) // 2):
                for t in lost:
                    if what == "reeks" or t in final:
                        gone.setdefault(f"{what}|{t}", now)
    seen["gone"] = {k: v for k, v in gone.items() if k.split("|", 1)[1] not in (titles if k[0] == "f" else names) and recent(v)
                    and (k[0] == "r" or k.split("|", 1)[1] in final)}  # also clears films marked gone before this rule
    seen["live"] = {"films": sorted(titles), "series": sorted(names)}
    seen["final"] = {t: v for t, v in final.items() if t in titles or recent(v)}
    path.write_text(json.dumps(seen, ensure_ascii=False, indent=1))
    news = [{"at": v, "kind": "film", "title": t} for t, v in seen["films"].items() if t in titles and recent(v)]
    newfilm = {(n["title"], n["at"][:10]) for n in news}
    times = {}
    for k, v in seen["shows"].items():
        t = path_title.get(k.split("|")[0])
        if t and recent(v) and (t, v[:10]) not in newfilm:  # new screenings of a film that wasn't new that same day
            n = times.setdefault((t, v[:10]), {"at": v, "kind": "tijden", "title": t, "n": 0}); n["n"] += 1; n["at"] = max(n["at"], v)
    news += times.values()
    news += [{"at": v, "kind": "reeks", "title": n} for n, v in seen["series"].items() if n in names and recent(v)]
    news += [{"at": v, "kind": "weg", "what": k.split("|", 1)[0], "title": k.split("|", 1)[1]} for k, v in seen["gone"].items()]
    # new films and series always stay their full 14 days; only the (many) extra screening times are capped
    news.sort(key=lambda n: n["at"], reverse=True)
    extra = [n for n in news if n["kind"] == "tijden"][60:]
    return [n for n in news if n not in extra]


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

    x = [s for s in shows if s["t"]][len(shows) // 3]  # fresh copy of a film page with upcoming screenings, for debugging the layout
    (DEBUG / "film-page.html").write_text(get(f"{BASE}/nl/agenda/{x['path']}?date={x['d']}"))
    sold = next((s for s in shows if s["st"] == "Uitverkocht"), None)  # the Worker's ticket tracker reads this layout
    if sold:
        (DEBUG / "film-page-soldout.html").write_text(get(f"{BASE}/nl/agenda/{sold['path']}"))
    add_halls(shows)
    try:
        series, specials = load_series()
    except Exception as e:  # keep the last known series when the page fails
        print("series failed:", e)
        old = json.loads(OUT.read_text()) if OUT.exists() else {}
        series, specials = old.get("series", []), old.get("specials", [])
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    first, tags = {}, {}
    for x in shows:
        first.setdefault(x["title"], x["path"]); tags.setdefault(x["title"], x["tag"])
    for title, path in first.items():
        info = cache.get(path)
        try:
            if not info:
                info = film_info(path)
            elif "poster" not in info:  # added later: fetch once for films cached before posters existed
                info["poster"] = film_info(path)["poster"]
            lbv = info.get("lbv") or 0
            if lbv < LBV and (not info.get("lb") or lbv < LBV_ALL):  # once per matcher version, not every night
                info["lb"], info["lbv"] = letterboxd(title, tags[title], info["year"], info.get("dir")), LBV
                print("info:", title, "| lb:", bool(info["lb"]))
            lb = info.get("lb")
            if lb and "min" not in lb and (not info.get("min") or not info.get("year")):  # matched before year/duration were read
                more = lb_page(lb["url"].rstrip("/").rsplit("/", 1)[-1], None) or {}
                lb["year"], lb["min"] = more.get("year"), more.get("min")
            if lb and "dirs" not in lb:  # added later: read once for films matched before director links existed
                more = lb_page(lb["url"].rstrip("/").rsplit("/", 1)[-1], None)
                if more:
                    lb["dirs"] = more["dirs"]
            cache[path] = info
        except Exception as e:  # one bad page must not stop the run
            print("skip info:", title, e)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    now = datetime.now(timezone.utc).isoformat(timespec="minutes")
    OUT.write_text(json.dumps({"updated": now, "shows": shows, "series": series, "specials": specials,
                               "news": update_news(shows, series, now),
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
    a, b = parse_agenda(html)[:2]
    assert a == {"d": "05-12-2026", "t": "11:15", "e": "13:20", "pre": None, "title": "Paper Tiger", "tag": "Film Drama English subtitles", "st": "Tickets",
                 "tk": "https://tickets.forum.nl/mtTicket/performance/10393594?lang=nl&format=&stlt=gf", "path": "film/paper-tiger"}, a
    assert b["st"] == "Uitverkocht" and b["tk"] is None and b["tag"] == "Film Special", b
    pre = parse_agenda("""<div class="ticket-row"><a class="link-event" href="https://forum.nl/nl/agenda/film/mouse?date=17-12-2026"></a>
      <h5 class="title">Mouse</h5><div class="time item"><p> Première </p></div></div>
      <div class="ticket-row"><a class="link-event" href="https://forum.nl/nl/roald-dahl-festival?date=28-12-2026"></a><div class="time item"><p>Hele dag</p></div></div>""")
    assert len(pre) == 1 and pre[0]["t"] == "" and pre[0]["pre"] == "Première" and pre[0]["path"] == "film/mouse", pre
    page = """<h2 class="content-title">Filmspecials</h2><a href="https://forum.nl/nl/agenda/film/classics-persona"><h3 class="title">Classics: Persona</h3></a>
      <div class="retro"><h2 class="title">The Films of Wes Anderson</h2><a href="https://forum.nl/nl/the-films-of-wes-anderson">Naar films</a></div>
      <h2 class="content-title">Filmseries</h2><a href="https://forum.nl/nl/agenda/sneak-preview-2026"><h3 class="title">Sneak Preview 2026</h3></a>
      <div><h2 class="heading-1 title">Blijf op de hoogte</h2><a href="https://forum.nl">Home</a></div>"""
    page = f"<main><div><div><div>{page}</div></div></div></main>"  # outer blocks hold every link, including "Naar films"
    ser, spec = parse_series(page)
    assert spec == ["film/classics-persona"] and [(x["name"], x["kind"]) for x in ser] == [("The Films of Wes Anderson", "retro"), ("Sneak Preview 2026", "reeks")], (ser, spec)
    halls = parse_halls("""<div class="calendar-day"><h5 class="date-title"> Dinsdag 8 december </h5>
      <div class="ticket-row" data-location="Camera 3 Deluxe"><div class="time item"><p> 18:45 <span>-</span> 20:28 </p></div></div></div>
      <div class="calendar-day"><h5 class="date-title"> Woensdag 9 december </h5><div class="ticket-row" data-location="Camera 1"><div class="time item"><p> 12:00 - 13:43 </p></div></div></div>""")
    assert halls == {"8-12 18:45": "Camera 3 Deluxe", "9-12 12:00": "Camera 1"} and hall_key("08-12-2026", "18:45") == "8-12 18:45", halls
    assert series_members('<a href="https://forum.nl/nl/agenda/film/minotaur?date=1">x</a><a href="/nl/agenda">y</a>') == ["film/minotaur"]
    film = """<link rel="canonical" href="https://forum.nl/nl/agenda/film/hen" /><div class="text intro"><p>Wat als de heldin een kip is?</p></div>
      <div class="poster-img sm-hide"><div class="poster-wrapper"><img src="https://static.forum.nl/cache/.29307/-s240x320.jpg" loading="lazy" /></div></div>
      <div class="credits-inside"><p class="title">Regie</p><p class="content">Gy&#xF6;rgy P&#xE1;lfi</p></div>
      <div class="credits-inside"><p class="title">Duur</p><p class="content">97 min</p></div>
      <div class="credits-inside"><p class="title">Jaar</p><p class="content">2025</p></div>"""
    i = film_info("film/hen", film)
    assert (i["dir"], i["min"], i["year"], i["desc"]) == ("György Pálfi", 97, 2025, "Wat als de heldin een kip is?"), i
    assert i["poster"] == "https://static.forum.nl/cache/.29307/-s240x320.jpg", i
    assert clean_title("Classics: Rocky - 50th Anniversary") == "Rocky" and slug("Forêt ivre") == "foret-ivre"
    assert same_director("John G. Avildsen", "John G. Avildsen") and not same_director("John G. Avildsen", "Some Body")
    assert same_director("Rachel Szor en Yuval Abraham", "Yuval Abraham, Rachel Szor") and same_director("Paweł Pawlikowski", "Pawel Pawlikowski")
    assert candidates("Het boek was beter! 2026", "Film Film: The Talented Mr. Ripley")[0] == "The Talented Mr. Ripley"
    assert candidates("Koolhovens Keuze 2026", "Film Grote Vertellers Vrijheid / V for Vendetta")[0] == "V for Vendetta"
    assert candidates("Premièrefeest La La Land - 10th Anniversary", "Film")[0] == "La La Land"
    assert candidates("Framed X Kaboom Anime: 3x3 Eyes", "Film")[0] == "3x3 Eyes"
    assert "Dune" in candidates("Dune: Part One [Double Bill]", "Film")
    assert candidates("Film x Philosophy: Blade Runner: The Final Cut", "Film") == ["Blade Runner: The Final Cut", "The Final Cut"]
    ents = {"Q1": {"claims": {"P577": [{"mainsnak": {"datavalue": {"value": {"time": "+2021-10-22T00:00:00Z"}}}}]}},
            "Q2": {"claims": {"P6127": [{"mainsnak": {"datavalue": {"value": "the-french-dispatch"}}}],
                              "P577": [{"mainsnak": {"datavalue": {"value": {"time": "+2021-10-22T00:00:00Z"}}}}]}}}
    assert wd_pick(["Q1", "Q2"], ents, 2020) == "the-french-dispatch" and wd_pick(["Q2"], ents, 2010) is None
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        sp, a = Path(d) / "seen.json", {"title": "A", "path": "a", "d": "10-12-2026", "t": "20:00"}
        assert update_news([a], [], "2026-12-06T10:00+00:00", sp) == []  # first run = baseline
        b, a2 = {"title": "B", "path": "b", "d": "11-12-2026", "t": "", "tag": "Film Laatste voorstelling"}, dict(a, d="12-12-2026")
        n = update_news([a, a2, b], [{"name": "IDFA"}], "2026-12-06T16:00+00:00", sp)
        assert {(x["kind"], x["title"], x.get("n")) for x in n} == {("film", "B", None), ("tijden", "A", 1), ("reeks", "IDFA", None)}, n
        n = update_news([a2], [], "2026-12-30T16:00+00:00", sp)  # older than 14 days; B and IDFA are gone now
        assert {(x["kind"], x.get("what"), x["title"]) for x in n} == {("weg", "film", "B"), ("weg", "reeks", "IDFA")}, n
        n = update_news([a2, b], [], "2026-12-30T17:00+00:00", sp)  # B is back: no longer gone, not new either
        assert {(x["kind"], x["title"]) for x in n} == {("weg", "IDFA")}, n
        many = [{"title": f"T{i}", "path": f"t{i}", "d": "10-12-2026", "t": "20:00"} for i in range(80)]
        n = update_news(many, [], "2026-12-31T10:00+00:00", sp)  # T* are films now (seen first today)
        assert {x["title"] for x in n if x["kind"] == "weg" and x["what"] == "film"} == {"B"}, n  # A never had "Laatste voorstelling": not gone
        n = update_news(many[:20], [], "2026-12-31T11:00+00:00", sp)  # 60 of 80 gone at once: a bad scrape, nothing gone
        assert not [x for x in n if x["kind"] == "weg" and x["title"].startswith("T")], n
        update_news(many, [], "2026-12-31T11:30+00:00", sp)
        more = [dict(x, d="11-12-2026") for x in many] + [dict(b, title="C", path="c")]
        n = update_news(many + more, [], "2026-12-31T12:00+00:00", sp)
        assert sum(x["kind"] == "tijden" for x in n) == 0 and {"C"} <= {x["title"] for x in n if x["kind"] == "film"}  # same day: no tijden
        n = update_news(many + more + [dict(x, d="12-12-2026") for x in many], [], "2027-01-01T12:00+00:00", sp)
        assert sum(x["kind"] == "tijden" for x in n) == 60 and sum(x["kind"] == "film" for x in n) == 81, n
    lbhtml = '<meta property="og:title" content="Behemoth! (2026)" /><p class="text-link text-footer">106&nbsp;mins &nbsp;More at</p>'
    assert MINS.search(lbhtml).group(1) == "106"
    rel = ('<section class="contentblock-relatedItems"><h2>Misschien vind je dit ook leuk</h2><a href="https://forum.nl/nl/agenda/film/lotr">x</a></section>'
           '<section class="contentblock-relatedItems"><h3>Classics: Persona</h3><a href="https://forum.nl/nl/agenda/film/persona">p</a></section><a href="https://forum.nl/nl/agenda/film/memento">y</a>')
    assert series_members(rel) == ["film/memento", "film/persona"], series_members(rel)
    print("selftest ok")


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
