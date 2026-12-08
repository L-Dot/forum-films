// Forum filmagenda plus — per-visitor list storage, ntfy notifications and a sold-out tracker (Cloudflare Worker + KV).
// A visitor is identified only by a random code that the site keeps in localStorage; the ntfy topic is random too.
const SITE = "https://l-dot.github.io/forum-films/";
const filmLink = (title) => SITE + "?film=" + encodeURIComponent(title);  // opens the site with that film expanded
const newsLink = (kind) => SITE + "?tab=nieuw&soort=" + kind;  // opens the site on Nieuw
const FORUM = "https://forum.nl/nl/agenda/";
const UA = { "User-Agent": "forum-films personal agenda (github.com/L-Dot/forum-films)" };
const CORS = { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET,PUT,POST,OPTIONS", "Access-Control-Allow-Headers": "content-type, x-dev" };
const MONTHS = "januari februari maart april mei juni juli augustus september oktober november december".split(" ");

const json = (d, status = 200) => new Response(JSON.stringify(d), { status, headers: { ...CORS, "content-type": "application/json" } });
const rand = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => "abcdefghijkmnpqrstuvwxyz23456789"[b % 32]).join("");
const pub = (u) => ({ code: u.code, topic: u.topic, films: u.films, track: u.track, prefs: u.prefs || {}, sel: u.sel || [], name: u.name || "", fid: u.fid, fcol: u.fcol || {},
  devices: Object.entries(u.devices || {}).map(([id, d]) => ({ id, ...d })).sort((a, b) => b.last.localeCompare(a.last)) });
const save = (env, u) => env.LISTS.put("u:" + u.code, JSON.stringify(u));
const isTrack = (t) => t && typeof t === "object" && /^\d\d-\d\d-\d{4}$/.test(t.d) && /^\d\d:\d\d$/.test(t.t) && /^[\w\-/]{1,200}$/.test(t.path) && typeof t.title === "string";
// "DD-MM-YYYY","HH:MM" -> sortable "YYYYMMDDHHMM" in Amsterdam time, to compare with now
const stamp = (d, t) => d.split("-").reverse().join("") + t.replace(":", "");
function nowAms() {
  const p = Object.fromEntries(new Intl.DateTimeFormat("nl-NL", { timeZone: "Europe/Amsterdam", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" })
    .formatToParts(new Date()).map((x) => [x.type, x.value]));
  return p.year + p.month + p.day + p.hour + p.minute;
}

// Notification settings (site: Meldingen). On unless switched off: lastChance, premiere, quiet; remind "60" (comma list of minutes and/or "morning", or "off");
// everything else off unless switched on.
const DEF = { lastChance: true, premiere: true, quiet: true, remind: "60", frGo: true, frWant: true };
const BOOL = ["lastChance", "premiere", "extraShow", "newFilms", "newSeries", "newByDirector", "friendBooked", "friendMine", "weekly", "quiet", "shareList", "frGo", "frWant"];  // shareList: friends see your Mijn lijst; frGo/frWant: show friends' dots (site only)
const pref = (u, k) => u?.prefs?.[k] ?? DEF[k] ?? false;
const quietNow = () => { const h = +nowAms().slice(8, 10); return h >= 23 || h < 8; };

// Returns "" when ntfy accepted the message, otherwise a short reason (so callers don't mark it as sent).
// With u: during that visitor's quiet hours (23:00-08:00) the message comes in without sound (ntfy priority 2).
// Anonymous ntfy.sh limits are per IP, and Cloudflare Workers share their IPs with many others, so the daily
// quota can run out for reasons outside this Worker; with NTFY_TOKEN (a free ntfy.sh account) the quota is our own.
let NTFY_TOKEN = "";
async function notify(topic, title, message, click, u) {
  try {
    const body = { topic, title, message, click, tags: ["clapper"], ...(u && pref(u, "quiet") && quietNow() ? { priority: 2 } : {}) };
    const r = await fetch("https://ntfy.sh/", { method: "POST", body: JSON.stringify(body), headers: NTFY_TOKEN ? { authorization: "Bearer " + NTFY_TOKEN } : {} });
    if (r.ok) return "";
    const t = await r.text();
    console.log("ntfy", r.status, t);
    let why = ""; try { why = JSON.parse(t).error || ""; } catch { why = t.slice(0, 80); }
    return "ntfy " + r.status + (why ? ": " + why : "");
  } catch (e) { console.log("ntfy", e.message); return "ntfy onbereikbaar"; }
}

async function getUser(env, code) {
  return /^[a-z0-9]{16}$/.test(code || "") ? JSON.parse((await env.LISTS.get("u:" + code)) || "null") : null;
}

// Friends. Each visitor gets a public friend id (fid, KV "f:<fid>" -> code) for the share link ?vriend=<fid>; the private code is never shown to friends.
// Friendship is mutual and stored as codes in u.friends. Friends see only each other's name and upcoming booked screenings.
// Devices that use this code: "x-dev: <id>|<name>" on GET /list; stored at most once an hour per device (KV writes).
async function seen(env, u, h) {
  const [id, enc] = (h || "").split("|");
  let name = enc;
  try { name = decodeURIComponent(enc || ""); } catch {}  // the site sends the name URI-encoded (headers are Latin-1)
  if (!/^[a-z0-9]{8,16}$/.test(id || "")) return;
  const now = new Date().toISOString().slice(0, 16), d = (u.devices ||= {})[id];
  if (d && d.name === name && now.slice(0, 13) === d.last.slice(0, 13)) return;
  u.devices[id] = { name: String(name || "Apparaat").slice(0, 40), last: now };
  const ids = Object.keys(u.devices).sort((a, b) => u.devices[b].last.localeCompare(u.devices[a].last));
  for (const x of ids.slice(10)) delete u.devices[x];  // keep the 10 most recent
  await save(env, u);
}
async function ensureFid(env, u) {
  if (u.fid) return;
  u.fid = rand(12);
  await env.LISTS.put("f:" + u.fid, u.code);
  await save(env, u);
}
const bookedOf = (u, now) => (u.sel || []).filter((t) => t.b && stamp(t.d, t.t) > now).map(({ title, path, d, t }) => ({ title, path, d, t }));
async function friendsOf(env, u) {
  const now = nowAms(), out = [];
  for (const c of u.friends || []) {
    const f = await getUser(env, c);
    if (f) out.push({ name: f.name || "Vriend", fid: f.fid, booked: bookedOf(f, now), films: pref(f, "shareList") ? (f.films || []).slice(0, 500) : [], want: pref(f, "shareList") ? (f.sel || []).filter((t) => !t.b && stamp(t.d, t.t) > now).slice(0, 200).map(({ title, path, d, t }) => ({ title, path, d, t })) : [] });  // want: shows still to book
  }
  return out;
}
async function befriend(env, u, fid, on) {
  const code = /^[a-z0-9]{12}$/.test(fid || "") ? await env.LISTS.get("f:" + fid) : null;
  const f = code && code !== u.code ? await getUser(env, code) : null;
  if (!f) return json({ error: code === u.code ? "dit is je eigen vriendlink" : "onbekende vriendlink" }, 404);
  for (const [a, b] of [[u, f], [f, u]]) {
    const s = new Set(a.friends || []);
    on ? s.add(b.code) : s.delete(b.code);
    a.friends = [...s].slice(0, 100);
    await save(env, a);
  }
  return json({ ok: true, name: f.name || "Vriend" });
}
// Tell friends who opted in about screenings that were just marked as booked: anything (friendBooked) or a film on their own list (friendMine).
async function tellFriends(env, u, before) {
  const fresh = bookedOf(u, nowAms()).filter((t) => !before.has(`${t.path}|${t.d}|${t.t}`));
  if (!fresh.length) return;
  for (const c of u.friends || []) {
    const f = await getUser(env, c);
    if (!f) continue;
    for (const t of fresh) {
      const mineToo = (f.films || []).includes(t.title);
      if (pref(f, "friendBooked") || (pref(f, "friendMine") && mineToo))
        await notify(f.topic, `${u.name || "Een vriend"} gaat naar ${t.title}`, `${t.d} om ${t.t}${mineToo ? " · staat ook op jouw lijst" : ""}`, filmLink(t.title), f);
    }
  }
}

async function allowed(rl, req) {
  if (!rl) return true;  // binding missing (local tests): no brake
  const r = await rl.limit({ key: req.headers.get("cf-connecting-ip") || "?" }).catch(() => null);
  return !r || r.success;
}
// at most NEW_PER_DAY new codes a day, counted in KV (one extra write per new code)
const NEW_PER_DAY = 200;
async function newToday(env) {
  const k = "stat:new:" + new Date().toISOString().slice(0, 10), n = +((await env.LISTS.get(k)) || 0);
  if (n >= NEW_PER_DAY) return false;
  await env.LISTS.put(k, String(n + 1), { expirationTtl: 3 * 86400 });
  return true;
}

export default {
  async fetch(req, env, ctx) {
    NTFY_TOKEN = env.NTFY_TOKEN || "";
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    const url = new URL(req.url);
    // Brake on writes, so nobody can use up the daily KV write quota for everyone.
    // shortcut: per IP per minute and per Cloudflare location (rate limit binding); with many users the real fix is Workers Paid
    if (req.method !== "GET" && !(await allowed(env.RL, req))) return json({ error: "even te veel tegelijk, probeer het zo opnieuw" }, 429);
    if (url.pathname === "/list" && req.method === "POST") {
      if (!(await allowed(env.RL_NEW, req)) || !(await newToday(env))) return json({ error: "er worden nu te veel nieuwe lijsten gemaakt, probeer het later opnieuw" }, 429);
      const u = { code: rand(16), topic: "forum-" + rand(16), films: [], track: [], sent: [] };
      await env.LISTS.put("u:" + u.code, JSON.stringify(u));
      return json(pub(u));
    }
    const u = await getUser(env, url.searchParams.get("code"));
    if (!u) return json({ error: "onbekende code" }, 404);
    if (url.pathname === "/list" && req.method === "GET") { await ensureFid(env, u); await seen(env, u, req.headers.get("x-dev")); return json(pub(u)); }
    if (url.pathname === "/friends" && req.method === "GET") return json(await friendsOf(env, u));
    if (url.pathname === "/friend" && req.method === "POST") return befriend(env, u, url.searchParams.get("f"), true);
    if (url.pathname === "/unfriend" && req.method === "POST") return befriend(env, u, url.searchParams.get("f"), false);
    if (url.pathname === "/list" && req.method === "PUT") {
      const b = await req.json().catch(() => ({})), before = new Set(bookedOf(u, nowAms()).map((t) => `${t.path}|${t.d}|${t.t}`));
      if (Array.isArray(b.films)) u.films = b.films.slice(0, 500).map((x) => String(x).slice(0, 200));
      if (Array.isArray(b.track)) {
        const old = Object.fromEntries(u.track.map((t) => [t.path + t.d + t.t, t]));
        u.track = b.track.filter(isTrack).slice(0, 50).map((t) => ({ title: t.title.slice(0, 200), path: t.path, d: t.d, t: t.t, avail: old[t.path + t.d + t.t]?.avail || false }));
      }
      if (Array.isArray(b.sel)) u.sel = b.sel.filter(isTrack).slice(0, 50).map((t) => ({ title: t.title.slice(0, 200), path: t.path, d: t.d, t: t.t, ...(t.b ? { b: 1 } : {}) }));  // b = booked
      if (b.prefs && typeof b.prefs === "object") {
        u.prefs = Object.fromEntries(BOOL.filter((k) => k in b.prefs).map((k) => [k, !!b.prefs[k]]));
        const rm = String(b.prefs.remind || "").split(","), RM = ["morning", "120", "60", "30"];
        if (b.prefs.remind === "off" || (rm.length && rm.every((x) => RM.includes(x)))) u.prefs.remind = b.prefs.remind === "off" ? "off" : RM.filter((x) => rm.includes(x)).join(",");
      }
      if (b.fcol && typeof b.fcol === "object") u.fcol = Object.fromEntries(Object.entries(b.fcol).filter(([k, v]) => /^[\w-]{1,40}$/.test(k) && Number.isInteger(v) && v >= 0 && v < 12).slice(0, 200));  // friend fid -> colour index, same on every device
      if (typeof b.name === "string") u.name = b.name.trim().slice(0, 30);
      await save(env, u);
      if (u.friends?.length) ctx.waitUntil(tellFriends(env, u, before));
      return json(pub(u));
    }
    if (url.pathname === "/check" && req.method === "POST") {
      const { data, byTitle } = await agenda();
      const list = [...(await sendNew(env, u, data, byTitle, freshFilms(data, byTitle))), ...(await sendList(env, u, byTitle, data.news))], track = await trackUser(env, u, {}, nowAms());
      return json({ list, track });
    }
    if (url.pathname === "/resend" && req.method === "POST") {
      // send one current list event again on request (e.g. the first push got lost); does not touch `sent`
      const { data, byTitle } = await agenda(), ev = listEvents(u, byTitle, data.news).find((e) => e[0] === url.searchParams.get("k"));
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
    NTFY_TOKEN = env.NTFY_TOKEN || "";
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
function listEvents(u, byTitle, news = []) {
  const msgs = [], booked = new Set((u.sel || []).filter((t) => t.b).map((t) => t.title));
  for (const title of u.films) {
    const shows = byTitle[title] || [], real = shows.filter((s) => s.t);
    if (pref(u, "extraShow")) for (const n of news.filter((n) => n.kind === "tijden" && n.title === title && byTitle[title]))
      msgs.push([`extra|${title}|${n.at}`, `Extra voorstelling${n.n > 1 ? "en" : ""}: ${title}`, `${n.n} nieuwe ${n.n > 1 ? "tijden" : "tijd"} in de agenda`, filmLink(title)]);
    if (booked.has(title)) continue;  // already has tickets: no "last chance" alerts
    const fin = pref(u, "lastChance") && real.find((s) => /laatste voorstelling/i.test(s.tag));
    if (fin) msgs.push([`final|${title}|${fin.d} ${fin.t}`, `Laatste voorstelling: ${title}`, `${fin.d} om ${fin.t}${fin.zaal ? ", " + fin.zaal : ""}`, fin.tk]);
    for (const s of pref(u, "lastChance") ? real.filter((s) => /laatste kaarten/i.test(s.st + " " + s.tag)) : [])
      msgs.push([`last|${title}|${s.d} ${s.t}`, `Laatste kaarten: ${title}`, `${s.d} om ${s.t}`, s.tk]);
    // only for films that are still awaiting their première: the moment real times appear
    if (pref(u, "premiere") && real.length && shows.some((s) => !s.t)) msgs.push([`times|${title}`, `Speeltijden bekend: ${title}`, `Eerste voorstelling ${real[0].d} om ${real[0].t}`, filmLink(title)]);
  }
  return msgs;
}

// Send the events not sent before; returns every current event with whether it went out now.
async function sendList(env, u, byTitle, news) {
  const sent = new Set(u.sent), out = [];
  for (const [k, title, msg, click] of listEvents(u, byTitle, news)) {
    const err = sent.has(k) ? "" : await notify(u.topic, title, msg, click || SITE, u), fresh = !sent.has(k) && !err;
    if (fresh) sent.add(k);
    out.push({ key: k, title, msg, fresh, err });
  }
  if (out.some((x) => x.fresh)) { u.sent = [...sent].slice(-300); await env.LISTS.put("u:" + u.code, JSON.stringify(u)); }
  return out;
}

// Hourly: list events per visitor, plus opt-in alerts for new films and new series.
async function listAlerts(env) {
  const { data, byTitle } = await agenda();
  await staleCheck(env, data);
  // New films and series: compare with everything seen before (only grows, so a film that drops out and returns is not "new").
  const seen = JSON.parse((await env.LISTS.get("state:seen")) || "null");
  const titles = Object.keys(byTitle), series = (data.series || []).map((x) => x.name);
  const fresh = freshFilms(data, byTitle);
  const newSeries = seen ? series.filter((n) => !seen.series.includes(n)) : [];
  if (!seen || titles.some((t) => !seen.titles.includes(t)) || newSeries.length)  // first run only records a baseline
    await env.LISTS.put("state:seen", JSON.stringify({ titles: [...new Set([...(seen?.titles || []), ...titles])].slice(-5000), series: [...new Set([...(seen?.series || []), ...series])].slice(-500) }));
  for (const u of await users(env)) {
    await sendNew(env, u, data, byTitle, fresh);
    if (pref(u, "newSeries")) for (const n of newSeries) await notify(u.topic, `Nieuwe reeks: ${n}`, "Bekijk de films van deze reeks op de site.", newsLink("reeks"), u);
    await sendList(env, u, byTitle, data.news);
    if (pref(u, "weekly")) await weekly(env, u, data, byTitle);
  }
}

// New films come from the scraper's news (first seen in the last 2 days) and are remembered per visitor in u.sent
// ("nf|title"), so a message ntfy refused is tried again next hour instead of being lost.
function freshFilms(data, byTitle) {
  const cut = new Date(Date.now() - 2 * 864e5).toISOString();
  return [...new Set((data.news || []).filter((n) => n.kind === "film" && n.at >= cut && byTitle[n.title]).map((n) => n.title))];
}
// Sends the new-film message(s) not sent yet; returns lines for "Controleer nu" (also when switched off or sent before).
async function sendNew(env, u, data, byTitle, fresh) {
  const sent = new Set(u.sent), n0 = sent.size, done = (t) => sent.add("nf|" + t), todo = fresh.filter((t) => !sent.has("nf|" + t)), out = [];
  const first = (t) => byTitle[t][0], when = (s) => (s.t ? `${s.d} ${s.t}` : `${s.pre || "vanaf"} ${s.d}`), list = (ts) => ts.slice(0, 15).map((t) => `${t} (${when(first(t))})`).join("\n") + (ts.length > 15 ? `\n… en ${ts.length - 15} meer` : "");
  const head = (ts) => ts.length === 1 ? `Nieuw in de agenda: ${ts[0]}` : `${ts.length} nieuwe films in de agenda`;
  if (pref(u, "newFilms")) {
    if (todo.length) { const err = await notify(u.topic, head(todo), list(todo), newsLink("film"), u); if (!err) todo.forEach(done); out.push({ title: head(todo), msg: todo.join(", "), fresh: !err, err }); }
    const before = fresh.filter((t) => !todo.includes(t));
    if (before.length) out.push({ title: head(before), msg: before.join(", "), fresh: false, err: "" });
  } else if (pref(u, "newByDirector") && todo.length) {  // only when the full "new films" message is off
    const mine = new Set(u.films.filter((t) => byTitle[t]).flatMap((t) => dirs(dirOf(data, t, byTitle))));
    for (const t of todo) {
      if (!dirs(dirOf(data, t, byTitle)).some((x) => mine.has(x))) continue;
      const title = `Nieuwe film van ${dirOf(data, t, byTitle)}: ${t}`, err = await notify(u.topic, title, when(first(t)), filmLink(t), u);
      if (!err) done(t); out.push({ title, msg: when(first(t)), fresh: !err, err });
    }
  } else if (fresh.length) out.push({ title: head(fresh), msg: fresh.join(", "), fresh: false, err: "", off: true });
  if (sent.size > n0) { u.sent = [...sent].slice(-300); await env.LISTS.put("u:" + u.code, JSON.stringify(u)); }
  return out;
}

// director of a film on the agenda (Forum's "Regie"), and its surnames for matching ("Joel Coen, Ethan Coen" -> coen)
const dirOf = (data, title, byTitle) => data.info?.[byTitle[title]?.[0]?.path]?.dir || "";
const dirs = (d) => d.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").split(/,|\ben\b|&/).map((n) => n.trim().split(/\s+/).pop()).filter((n) => n && n.length > 2);

// Monday around 08:15 (hourly cron): one overview of the week ahead. Key week|<monday> in sent.
async function weekly(env, u, data, byTitle) {
  const now = nowAms(), day = now.slice(0, 8), [y, m, d] = [now.slice(0, 4), now.slice(4, 6), now.slice(6, 8)];
  if (new Date(Date.UTC(+y, +m - 1, +d)).getUTCDay() !== 1 || now.slice(8, 10) !== "08" || (u.sent || []).includes("week|" + day)) return;
  const end = new Date(Date.UTC(+y, +m - 1, +d + 7)).toISOString().slice(0, 10).replace(/-/g, "") + "0000", inWeek = (s) => stamp(s.d, s.t || "23:59") < end;
  const lines = [], fmt = (s) => `${s.d.slice(0, 5)} ${s.t}`;
  const last = u.films.flatMap((t) => (byTitle[t] || []).filter((s) => s.t && inWeek(s) && /laatste (voorstelling|kaarten)/i.test(s.st + " " + s.tag)).slice(0, 1).map((s) => `${t} (${fmt(s)})`));
  if (last.length) lines.push("Laatste kans: " + last.join(", "));
  const mine = (u.sel || []).filter((t) => t.b && stamp(t.d, t.t) > now && stamp(t.d, t.t) < end).map((t) => `${t.title} (${fmt(t)})`);
  if (mine.length) lines.push("Jij gaat: " + mine.join(", "));
  const fr = [];
  for (const c of u.friends || []) { const f = await getUser(env, c); if (f) for (const t of bookedOf(f, now).filter((t) => stamp(t.d, t.t) < end)) fr.push(`${f.name || "Vriend"}: ${t.title} (${fmt(t)})`); }
  if (fr.length) lines.push("Vrienden: " + fr.slice(0, 6).join(", "));
  const cut = new Date(Date.now() - 7 * 864e5).toISOString(), nw = (data.news || []).filter((n) => n.kind === "film" && n.at >= cut).length;
  if (nw) lines.push(`${nw} nieuwe film${nw > 1 ? "s" : ""} op de agenda`);
  if (!(await notify(u.topic, "Je filmweek", lines.join("\n") || "Een rustige week: niets op je lijst dat bijna stopt.", SITE, u))) {
    u.sent = [...(u.sent || []), "week|" + day].slice(-300); await save(env, u);
  }
}

// films.json is refreshed every 6 hours; older than 8 means the scraper stopped. One push per stale version to ALERT_TOPIC
// (Worker secret, copied from the NTFY_TOPIC repo secret by worker.yml).
async function staleCheck(env, data) {
  const hours = (Date.now() - Date.parse(data.updated)) / 36e5;
  if (!env.ALERT_TOPIC || !(hours > 8) || (await env.LISTS.get("state:stale")) === data.updated) return;
  const err = await notify(env.ALERT_TOPIC, "Filmagenda niet bijgewerkt", `De laatste update is ${Math.round(hours)} uur oud. Kijk bij GitHub Actions of de scraper draait.`, "https://github.com/L-Dot/forum-films/actions");
  if (!err) await env.LISTS.put("state:stale", data.updated);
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
    if (avail && await notify(u.topic, `Weer tickets: ${t.title}`, `${t.d} om ${t.t} — snel zijn! Tik om direct te boeken.`, found || FORUM + t.path, u)) continue;
    t.avail = avail; changed = true;
  }
  if (changed) await env.LISTS.put("u:" + u.code, JSON.stringify(u));
  return out;
}

// Also every 5 minutes: one push about an hour before each screening the visitor marked as booked (sel item with b).
const toMin = (s) => Date.UTC(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), +s.slice(8, 10), +s.slice(10, 12)) / 6e4;
async function remind(env, u, now, site) {
  // remind: "off" or a comma list of "morning", "120", "60", "30" (several reminders per show)
  const when = String(pref(u, "remind")).split(",").filter((x) => ["morning", "120", "60", "30"].includes(x));
  if (!when.length) return;
  const key = (o, t) => `rem${o}|${t.path}|${t.d}|${t.t}`, old = (t) => `rem|${t.path}|${t.d}|${t.t}`, sent = new Set(u.sent || []), n0 = sent.size;
  const hit = (o, t, m) => o === "morning" ? stamp(t.d, t.t).slice(0, 8) === now.slice(0, 8) && +now.slice(8, 10) >= 9 : m <= +o;
  const due = (u.sel || []).filter((t) => t.b && !sent.has(old(t))).map((t) => [t, toMin(stamp(t.d, t.t)) - toMin(now)])
    .map(([t, m]) => [t, m, when.filter((o) => m > 0 && !sent.has(key(o, t)) && hit(o, t, m))]).filter(([, , os]) => os.length);
  if (!due.length) return;
  const shows = (await site()).data.shows;
  for (const [t, m, os] of due) {  // one message per show, even when several reminders fall due at once
    const s = shows.find((s) => s.path === t.path && s.d === t.d && s.t === t.t) || {};
    const film = (/Film:\s*(.+?)(?:,|$)/.exec(s.tag || "") || /\s\/\s*(.+?)(?:,|$)/.exec(s.tag || ""))?.[1].trim();  // series night: the film it shows
    const name = t.title + (film ? ` – ${film}` : "");
    const head = os.every((o) => o === "morning") ? "Vandaag" : m >= 115 ? "Over twee uur" : m >= 55 && m <= 60 ? "Over een uur" : m > 60 ? `Over ${Math.floor(m / 60)} uur ${m % 60} min` : `Over ${m} min`;
    const err = await notify(u.topic, `${head}: ${name}`, `Vandaag om ${t.t}${s.zaal ? " · " + s.zaal : ""}`, filmLink(t.title), u);
    if (!err) os.forEach((o) => sent.add(key(o, t)));
  }
  if (sent.size !== n0) { u.sent = [...sent].slice(-300); await env.LISTS.put("u:" + u.code, JSON.stringify(u)); }
}

async function tracker(env) {
  const now = nowAms(), pages = {};
  let data = null;
  const site = () => (data ||= agenda());  // films.json, fetched only when a reminder is due
  for (const u of await users(env)) { await trackUser(env, u, pages, now); await remind(env, u, now, site); }
}

// GitHub's own schedule for scrape.yml turned out unreliable (it never fired), so the Worker cron starts the scrape.
// Needs Worker secret GH_TOKEN (fine-grained token, this repo, Actions: read and write); without it nothing happens.
const SCRAPE_CRON = "0 7-22 * * *";  // every hour 7-22 UTC (8-23 NL in winter), not at night
async function startScrape(env) {
  if (!env.GH_TOKEN) return console.log("startScrape: geen GH_TOKEN");
  const r = await fetch("https://api.github.com/repos/L-Dot/forum-films/actions/workflows/scrape.yml/dispatches", {
    method: "POST", body: JSON.stringify({ ref: "main" }),
    headers: { authorization: "Bearer " + env.GH_TOKEN, accept: "application/vnd.github+json", "user-agent": "forum-films-worker" },
  });
  if (!r.ok) console.log("startScrape", r.status, await r.text());
}
