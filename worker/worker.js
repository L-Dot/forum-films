// Forum filmagenda plus — per-visitor list storage, ntfy notifications and a sold-out tracker (Cloudflare Worker + KV).
// A visitor is identified only by a random code that the site keeps in localStorage; the ntfy topic is random too.
const SITE = "https://l-dot.github.io/forum-films/";
const filmLink = (title) => SITE + "?film=" + encodeURIComponent(title);  // opens the site with that film expanded
const FORUM = "https://forum.nl/nl/agenda/";
const UA = { "User-Agent": "forum-films personal agenda (github.com/L-Dot/forum-films)" };
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET,PUT,POST,OPTIONS", "Access-Control-Allow-Headers": "content-type" };
const MONTHS = "januari februari maart april mei juni juli augustus september oktober november december".split(" ");

const json = (d, status = 200) => new Response(JSON.stringify(d), { status, headers: { ...CORS, "content-type": "application/json" } });
const rand = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => "abcdefghijkmnpqrstuvwxyz23456789"[b % 32]).join("");
const pub = (u) => ({ code: u.code, topic: u.topic, films: u.films, track: u.track, prefs: u.prefs || {}, sel: u.sel || [], cal: u.cal });
const isTrack = (t) => t && typeof t === "object" && /^\d\d-\d\d-\d{4}$/.test(t.d) && /^\d\d:\d\d$/.test(t.t) && /^[\w\-/]{1,200}$/.test(t.path) && typeof t.title === "string";
// "DD-MM-YYYY","HH:MM" -> sortable "YYYYMMDDHHMM" in Amsterdam time, to compare with now
const stamp = (d, t) => d.split("-").reverse().join("") + t.replace(":", "");
function nowAms() {
  const p = Object.fromEntries(new Intl.DateTimeFormat("nl-NL", { timeZone: "Europe/Amsterdam", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date()).map((x) => [x.type, x.value]));
  return p.year + p.month + p.day + p.hour + p.minute;
}

// Returns "" when ntfy accepted the message, otherwise a short reason (so callers don't mark it as sent).
async function notify(topic, title, message, click) {
  try {
    const r = await fetch("https://ntfy.sh/", { method: "POST", body: JSON.stringify({ topic, title, message, click, tags: ["clapper"] }) });
    if (r.ok) return "";
    console.log("ntfy", r.status, await r.text());
    return "ntfy " + r.status;
  } catch (e) { console.log("ntfy", e.message); return "ntfy onbereikbaar"; }
}

async function getUser(env, code) {
  return /^[a-z0-9]{16}$/.test(code || "") ? JSON.parse((await env.LISTS.get("u:" + code)) || "null") : null;
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    const url = new URL(req.url);
    if (url.pathname === "/list" && req.method === "POST") {
      const u = { code: rand(16), topic: "forum-" + rand(16), films: [], track: [], sent: [] };
      await env.LISTS.put("u:" + u.code, JSON.stringify(u));
      return json(pub(u));
    }
    const feed = url.pathname.match(/^\/cal\/([a-z0-9]{16})\.ics$/);
    if (feed && req.method === "GET") {
      const code = await env.LISTS.get("c:" + feed[1]), cu = code && (await getUser(env, code));
      if (!cu) return new Response("onbekende agenda", { status: 404, headers: CORS });
      return new Response(await calendar(cu), { headers: { ...CORS, "content-type": "text/calendar; charset=utf-8", "cache-control": "max-age=900" } });
    }
    const u = await getUser(env, url.searchParams.get("code"));
    if (!u) return json({ error: "onbekende code" }, 404);
    if (url.pathname === "/list" && req.method === "GET") {
      // separate read-only token for the calendar feed: the list code itself also allows changes, so it must not end up in a calendar app
      if (!u.cal) { u.cal = rand(16); await env.LISTS.put("c:" + u.cal, u.code); await env.LISTS.put("u:" + u.code, JSON.stringify(u)); }
      return json(pub(u));
    }
    if (url.pathname === "/list" && req.method === "PUT") {
      const b = await req.json().catch(() => ({}));
      if (Array.isArray(b.films)) u.films = b.films.slice(0, 500).map((x) => String(x).slice(0, 200));
      if (Array.isArray(b.track)) {
        const old = Object.fromEntries(u.track.map((t) => [t.path + t.d + t.t, t]));
        u.track = b.track.filter(isTrack).slice(0, 50).map((t) => ({ title: t.title.slice(0, 200), path: t.path, d: t.d, t: t.t, avail: old[t.path + t.d + t.t]?.avail || false }));
      }
      if (Array.isArray(b.sel)) u.sel = b.sel.filter(isTrack).slice(0, 50).map((t) => ({ title: t.title.slice(0, 200), path: t.path, d: t.d, t: t.t }));
      if (b.prefs && typeof b.prefs === "object") u.prefs = { newFilms: !!b.prefs.newFilms, newSeries: !!b.prefs.newSeries };
      await env.LISTS.put("u:" + u.code, JSON.stringify(u));
      return json(pub(u));
    }
    if (url.pathname === "/check" && req.method === "POST") {
      const { byTitle } = await agenda();
      const list = await sendList(env, u, byTitle), track = await trackUser(env, u, {}, nowAms());
      return json({ list, track });
    }
    if (url.pathname === "/resend" && req.method === "POST") {
      // send one current list event again on request (e.g. the first push got lost); does not touch `sent`
      const { byTitle } = await agenda(), ev = listEvents(u, byTitle).find((e) => e[0] === url.searchParams.get("k"));
      if (!ev) return json({ error: "deze melding is niet meer actueel" }, 404);
      const err = await notify(u.topic, ev[1], ev[2], ev[3] || SITE);
      return json({ ok: !err, err });
    }
    if (url.pathname === "/test" && req.method === "POST") {
      const err = await notify(u.topic, "Forum filmagenda plus", "Meldingen werken! Je krijgt hier berichten over films op je lijst.", SITE);
      return json({ ok: !err, err });
    }
    return json({ error: "niet gevonden" }, 404);
  },

  async scheduled(evt, env, ctx) {
    ctx.waitUntil(evt.cron === "*/5 * * * *" ? tracker(env) : evt.cron === SCRAPE_CRON ? startScrape(env) : listAlerts(env));
  },
};

async function users(env) {
  const out = [];
  let cursor;
  do {
    const page = await env.LISTS.list({ prefix: "u:", cursor });
    for (const k of page.keys) out.push(JSON.parse((await env.LISTS.get(k.name)) || "null"));
    cursor = page.list_complete ? null : page.cursor;
  } while (cursor);
  return out.filter(Boolean);
}

// Upcoming screenings from the published site data, grouped by film title.
async function agenda() {
  const data = await (await fetch(SITE + "films.json?" + Date.now())).json();
  const now = nowAms(), byTitle = {};
  for (const s of data.shows) if (stamp(s.d, s.t || "23:59") > now) (byTitle[s.title] ||= []).push(s);
  return { data, byTitle };
}

// Events for films on one visitor's list: [key, title, message, click]. Keys make each event go out once.
function listEvents(u, byTitle) {
  const msgs = [];
  for (const title of u.films) {
    const shows = byTitle[title] || [], real = shows.filter((s) => s.t);
    const fin = real.find((s) => /laatste voorstelling/i.test(s.tag));
    if (fin) msgs.push([`final|${title}|${fin.d} ${fin.t}`, `Laatste voorstelling: ${title}`, `${fin.d} om ${fin.t}${fin.zaal ? ", " + fin.zaal : ""}`, fin.tk]);
    for (const s of real.filter((s) => /laatste kaarten/i.test(s.st + " " + s.tag)))
      msgs.push([`last|${title}|${s.d} ${s.t}`, `Laatste kaarten: ${title}`, `${s.d} om ${s.t}`, s.tk]);
    // only for films that are still awaiting their première: the moment real times appear
    if (real.length && shows.some((s) => !s.t)) msgs.push([`times|${title}`, `Speeltijden bekend: ${title}`, `Eerste voorstelling ${real[0].d} om ${real[0].t}`, filmLink(title)]);
  }
  return msgs;
}

// Send the events not sent before; returns every current event with whether it went out now.
async function sendList(env, u, byTitle) {
  const sent = new Set(u.sent), out = [];
  for (const [k, title, msg, click] of listEvents(u, byTitle)) {
    const err = sent.has(k) ? "" : await notify(u.topic, title, msg, click || SITE), fresh = !sent.has(k) && !err;
    if (fresh) sent.add(k);
    out.push({ key: k, title, msg, fresh, err });
  }
  if (out.some((x) => x.fresh)) { u.sent = [...sent].slice(-300); await env.LISTS.put("u:" + u.code, JSON.stringify(u)); }
  return out;
}

// Hourly: list events per visitor, plus opt-in alerts for new films and new series.
async function listAlerts(env) {
  const { data, byTitle } = await agenda();
  // New films and series: compare with everything seen before (only grows, so a film that drops out and returns is not "new").
  const seen = JSON.parse((await env.LISTS.get("state:seen")) || "null");
  const titles = Object.keys(byTitle), series = (data.series || []).map((x) => x.name);
  const newFilms = seen ? titles.filter((t) => !seen.titles.includes(t)) : [];
  const newSeries = seen ? series.filter((n) => !seen.series.includes(n)) : [];
  if (!seen || newFilms.length || newSeries.length)  // first run only records a baseline
    await env.LISTS.put("state:seen", JSON.stringify({ titles: [...new Set([...(seen?.titles || []), ...titles])].slice(-5000), series: [...new Set([...(seen?.series || []), ...series])].slice(-500) }));
  const first = (t) => byTitle[t][0], when = (s) => (s.t ? `${s.d} ${s.t}` : `${s.pre || "vanaf"} ${s.d}`);
  for (const u of await users(env)) {
    if (u.prefs?.newFilms && newFilms.length)
      await notify(u.topic, newFilms.length === 1 ? `Nieuw in de agenda: ${newFilms[0]}` : `${newFilms.length} nieuwe films in de agenda`,
        newFilms.slice(0, 15).map((t) => `${t} (${when(first(t))})`).join("\n") + (newFilms.length > 15 ? `\n… en ${newFilms.length - 15} meer` : ""), newFilms.length === 1 ? filmLink(newFilms[0]) : SITE);
    if (u.prefs?.newSeries) for (const n of newSeries) await notify(u.topic, `Nieuwe reeks: ${n}`, "Bekijk de films van deze reeks op de site.", SITE);
    await sendList(env, u, byTitle);
  }
}

// Every 5 minutes: for tracked sold-out screenings, check the film page; a row with a ticket link means tickets are back.
function availability(html) {
  const out = {};
  for (const day of html.split(/class="calendar-day\b/).slice(1)) {
    const m = /date-title">\s*\S+\s+(\d{1,2})\s+([a-z]+)/i.exec(day);
    if (!m || !MONTHS.includes(m[2].toLowerCase())) continue;
    const dm = `${+m[1]}-${MONTHS.indexOf(m[2].toLowerCase()) + 1}`;
    for (const row of day.split(/class="ticket-row\b/).slice(1)) {
      const t = /(\d{1,2}:\d{2})\s*<span[^>]*>\s*-/.exec(row) || /(\d{1,2}:\d{2})\s*-/.exec(row);
      // value = the direct booking link when tickets are on sale, false when sold out
      const link = /href="(https:\/\/tickets\.forum\.nl\/mtTicket\/performance\/[^"]+)"/.exec(row);
      if (t) out[`${dm} ${t[1].padStart(5, "0")}`] = link ? link[1].replace(/&amp;/g, "&") : false;
    }
  }
  return out;
}

// One visitor's followed screenings: drop past ones, notify on sold out -> available. pages caches one fetch per film page.
async function trackUser(env, u, pages, now) {
  const live = u.track.filter((t) => stamp(t.d, t.t) > now), out = [];
  let changed = live.length !== u.track.length;
  u.track = live;
  for (const t of live) {
    pages[t.path] ||= fetch(FORUM + t.path, { headers: UA }).then(async (r) => ({ ok: r.ok, map: r.ok ? availability(await r.text()) : {} })).catch(() => ({ ok: false, map: {} }));
    const page = await pages[t.path], [dd, mm] = t.d.split("-"), found = page.map[`${+dd}-${+mm} ${t.t}`], avail = found === undefined ? undefined : !!found;
    out.push({ title: t.title, d: t.d, t: t.t, state: !page.ok ? "Forum niet bereikbaar" : avail === undefined ? "niet gevonden op de filmpagina" : avail ? "tickets beschikbaar" : "uitverkocht" });
    if (avail === undefined || avail === t.avail) continue;
    if (avail && await notify(u.topic, `Weer tickets: ${t.title}`, `${t.d} om ${t.t} — snel zijn! Tik om direct te boeken.`, found || FORUM + t.path)) continue;
    t.avail = avail; changed = true;
  }
  if (changed) await env.LISTS.put("u:" + u.code, JSON.stringify(u));
  return out;
}

async function tracker(env) {
  const now = nowAms(), pages = {};
  for (const u of await users(env)) await trackUser(env, u, pages, now);
}

// The visitor's selection as an iCalendar feed that calendar apps subscribe to; end time, hall and ticket link come from the current agenda.
async function calendar(u) {
  const { data } = await agenda(), all = Object.fromEntries(data.shows.map((s) => [s.path + s.d + s.t, s]));
  const esc = (s) => String(s).replace(/[\\;,]/g, (m) => "\\" + m).replace(/\n/g, "\\n");
  const when = (d, t) => d.split("-").reverse().join("") + "T" + t.replace(":", "") + "00";
  const plus2h = (t) => String((+t.slice(0, 2) + 2) % 24).padStart(2, "0") + t.slice(2);
  const stampNow = new Date().toISOString().replace(/[-:]/g, "").slice(0, 15) + "Z";
  const ev = (u.sel || []).flatMap((p) => {
    const s = all[p.path + p.d + p.t] || {}, endT = s.e || plus2h(p.t);
    // an end time before the start means the screening runs past midnight
    const [dd, mm, yy] = p.d.split("-").map(Number), next = new Date(Date.UTC(yy, mm - 1, dd + 1)).toISOString().slice(0, 10).split("-").reverse().join("-");
    const endD = endT > p.t ? p.d : next;
    return ["BEGIN:VEVENT", "UID:" + (p.path + p.d + p.t).replace(/\W/g, "") + "@forum-films", "DTSTAMP:" + stampNow,
      "DTSTART;TZID=Europe/Amsterdam:" + when(p.d, p.t), "DTEND;TZID=Europe/Amsterdam:" + when(endD, endT),
      "SUMMARY:" + esc(p.title), "LOCATION:" + esc("Forum Groningen" + (s.zaal ? ", " + s.zaal : "")),
      "DESCRIPTION:" + esc("Tickets: " + (s.tk || FORUM + p.path) + "\nFilm: " + filmLink(p.title)), "URL:" + (s.tk || FORUM + p.path), "END:VEVENT"];
  });
  return ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//forum-films//NL", "CALSCALE:GREGORIAN", "X-WR-CALNAME:Forum selectie", "X-WR-TIMEZONE:Europe/Amsterdam",
    "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H", ...ev, "END:VCALENDAR"].join("\r\n") + "\r\n";
}

// GitHub's own schedule for scrape.yml turned out unreliable (it never fired), so the Worker cron starts the scrape.
// Needs Worker secret GH_TOKEN (fine-grained token, this repo, Actions: read and write); without it nothing happens.
const SCRAPE_CRON = "0 4,10,16,22 * * *";
async function startScrape(env) {
  if (!env.GH_TOKEN) return console.log("startScrape: geen GH_TOKEN");
  const r = await fetch("https://api.github.com/repos/L-Dot/forum-films/actions/workflows/scrape.yml/dispatches", {
    method: "POST", body: JSON.stringify({ ref: "main" }),
    headers: { authorization: "Bearer " + env.GH_TOKEN, accept: "application/vnd.github+json", "user-agent": "forum-films-worker" },
  });
  if (!r.ok) console.log("startScrape", r.status, await r.text());
}
