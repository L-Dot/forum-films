# Forum films: notities voor Claude

Persoonlijk overzicht van de filmagenda van Forum Groningen (forum.nl). Live op https://l-dot.github.io/forum-films/.

## Over de gebruiker
- Spreekt Nederlands: antwoord in het Nederlands, kort. Werkt vaak vanaf de telefoon: alles moet goed werken op 390px breed.
- Smaak: rustig en consequent (zelfde lettertypes en afstanden overal), soepele overgangen zonder sprongen, blauw als hoofdkleur. Geen uitlijning met harde pixelverschuivingen (translateY e.d.); los het op met het raster.
- Wil géén mail- of Forum-koppeling. Kinderfilms gewoon in de lijst; sinds dec 2026 een bewaarde instelling "Kinderfilms verbergen" (`noKids`, localStorage `geenkids`, `isKid` = label Kinderfilm, "(6+)" in de titel, of "baby friendly" (Grownup movies)): schakelaar bovenaan het filterpaneel en op pc een kleine schakelaar rechts in de filterbalk (`.kidpc`). Geen chip meer op mobiel (de schakelaar in het filterscherm laat het zien). Geldt via `kidOk()` in `pass`/`passS`, telt niet als filter.
- Afgewezen of weer weggehaald: filter "max. 3×", filter "Nog tickets", reeks "Grownup movies, baby friendly", agenda-abonnement/.ics, hoogte-animaties bij filteren, browser-'smooth' scroll over grote afstanden, Letterboxd-sterren als kolom, logo met drie torens.

## Opbouw
- `index.html`: de hele site (één stylesheet in de head, één script onderaan; geen build, geen framework). Leest `films.json`, en `api.json` (adres van de Worker; zonder dat bestand geen Meldingen).
- `scrape.py`: haalt de agenda op (`/nl/agenda?categorie=film&p=N`), per nieuwe film de filmpagina en Letterboxd, de zalen en de reeksen. Schrijft `films.json`, en de caches `info.json` (filminfo per pad; verwijderen = alles opnieuw, ~9 min), `halls.json` (zaal per voorstelling) en `seen.json` (eerste-gezien-tijden voor Nieuw).
- `debug/`: verse HTML van agendapagina 1, een filmpagina, een filmpagina met een uitverkochte voorstelling en de reeksenpagina. De sandbox kan forum.nl niet bereiken: gebruik deze bestanden als Forum de opmaak verandert.
- `sw.js` + `manifest.webmanifest` + iconen: PWA (network-first, laatste kopie offline). Icoon "F+" is een placeholder.
- `worker/worker.js` + `wrangler.toml`: Cloudflare Worker (KV `forum-films-lists`) voor sync van Mijn lijst/Selectie, ntfy-meldingen, de uitverkocht-tracker en het starten van de scraper.
- `.github/workflows/scrape.yml`: zelftest, scrape, data committen, publiceren op GitHub Pages. Start bij push naar main, handmatig, en via de Worker.
- `.github/workflows/worker.yml`: deploy van de Worker (secrets `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`), schrijft `api.json`, zet Worker-secret `GH_TOKEN` uit GitHub-secret `GH_DISPATCH_TOKEN` en test die (HTTP 204).
- LET OP: GitHub's eigen `schedule` heeft nooit gevuurd. De Worker-cron `0 4,10,16,22 * * *` start de scrape met `workflow_dispatch` (`startScrape()`). `REFRESH_UTC` in index.html moet daarmee kloppen (de site toont "volgende sync rond …").

## Data (`films.json`)
`{updated, shows:[{d:"DD-MM-YYYY", t:"HH:MM"|"" , e:"HH:MM", pre, title, tag, st, tk, path, zaal}], series:[{name, kind:"retro"|"reeks", url, paths}], specials:[path], news:[{at, kind:"film"|"tijden"|"reeks", title, n}], info:{path:{url, desc, img, poster, dir, year, min, land, lb:{url, rating, poster, year, min}, lbv}}}`
- `tag` = alle labels achter elkaar ("Film Drama Special, English subtitles"); de site haalt Special, Laatste voorstelling, Inleiding enz. eruit met regex (`TAGS`, `isSpec`, `isFinal`, `isLast`).
- `st` = "Tickets" of "Uitverkocht"; `tk` = directe bestellink (ontbreekt bij uitverkocht). `t:""` + `pre` ("Première") = datum zonder speeltijd.
- Films worden op `title` gegroepeerd; info hoort bij het pad van de eerste voorstelling. Forum's jaar/duur gaan voor; `lb.year`/`lb.min` vullen alleen aan.
- Voorstellingen waarvan de begintijd voorbij is, verbergt de site zelf (klok van de bezoeker).

## Forum-opmaak (december 2026)
- Agenda: `.ticket-row` per voorstelling met `a.link-event[href]` (bevat `?date=`), `.title`, `.tag-wrapper > *`, `.time`, `.btn-ticket` (`data-href` = ticketlink; `btn-sold-out` = uitverkocht).
- Filmpagina: intro `.text.intro`, `.credits-inside` met `.title`/`.content` (Regie, Jaar, Duur, Land), `og:image`, staande poster `.poster-img img`, canonical link. Agendablok `.calendar-day` (h5.date-title "Dinsdag 8 december") met `.ticket-row[data-location]` = zaal; de Worker leest hier ook of er weer tickets zijn.
- Reeksenpagina `/nl/film/filmseries-specials` (`parse_series()`): secties "Filmspecials" en "Filmseries" (h3-kaarten in een link) en retrospectieven (h2 + knop "Naar films"). `load_series()` haalt per reeks de landingspagina op; de /nl/agenda/-links zijn de leden.
- Paden soms met `film/` ervoor: gebruik altijd het pad uit de agenda. Forum geeft 429 bij snel ophalen: `get()` wacht 1,5 s per verzoek, langer bij 429. Houd dat zo.

## Letterboxd (in de scraper)
Geen API. `candidates()` geeft kandidaattitels (film uit de labels "Film: X" of "… / X", opgeschoonde titel, stuk na de laatste dubbele punt, "Part One" weg). Per kandidaat eerst Wikidata (P6127 = Letterboxd-ID, Nederlands dan Engels), dan gegokte slugs. Jaar mag één jaar afwijken (`near()`), regisseur moet kloppen (`same_director()`). Missers worden één keer per matcherversie opnieuw geprobeerd: verhoog `LBV` (of `LBV_ALL` om ook bestaande matches te herzien). Foute match herstellen: `lb` uit `info.json` halen. Werkt alleen vanaf GitHub Actions.

## De site
### Indeling
- Kop (blauw): titel "Forum Filmagenda +" (+ lichtblauw), rechts "bijgewerkt … / volgende sync rond …" (`drawUpd()`), introtekst, zoekveld (zoekt in titel, regisseur, land, jaar en reeksfilm, zonder accenten: `hay()`/`fold()`; Enter = toetsenbord dicht en naar de resultaten glijden), op pc knoppen Mijn lijst / Selectie / Meldingen (`hdrBtns()`), op mobiel één knop "Filters (n)".
- Hoofdkolom `#lcol` met `#list`; zijkolom `#side` met kalender en blok "Nieuw op de agenda". Voet (blauw): bron + in 12px "Gemaakt door L-Dot, met hulp van Claude (Anthropic) · broncode op GitHub".
- Bovenaan de lijst een plakkende schuif Voorstellingen | Films (`tabs()`, `setMode()`, ook swipen). Standaard Voorstellingen.
- `html{scrollbar-gutter:stable}`: een korte lijst laat de schuifbalk niet verdwijnen, dus de lay-out wordt niet ineens breder.
- Pc-voorstellingsregel: zaal + labels-kolom `clamp(260px,38%,430px)` zodat bolletjes + "Laatste kaarten" op één regel passen.
- Kleuren via `light-dark()`-tokens op `:root` (`--bg` paneel, `--page` pagina, `--acc`, `--hot` rood, `--warn` geel, `--ok` groen, `--today` lichtblauw). Labels (`.b`): getint, Laatste voorstelling rood, Laatste kaarten geel, Special paars, Première blauw, rest grijs.

### Voorstellingen
- Per dag een kop (Barlow Condensed 26px) en een paneel `.dayblk`; regel = tijd (eind klein) | poster 36×48 | titel (Barlow 600 17px) | zaal (8.6em) + labels | ticket | + (`renderShows()`).
- Ticket-icoon (`tktLink`, i-cirkel bij uitverkocht/zonder tijd) en + (`selBtn`; bel `trkBtn` bij uitverkocht) zitten in `.acts`: pc eigen kolommen, mobiel één stapel (+ boven ticket) verticaal gecentreerd over de hele regel. De Google Agenda-knop staat alleen in Selectie (gebruikerskeuze).
- Mobiel raster `3.4em 36px 1fr 30px` met rijen `1fr auto auto 1fr`: titel rij 2, zaal + labels rij 3, zodat titel + zaal samen op de poster centreren.
- Tik op een regel (niet op knop/titel) = alleen die film tonen (`sel`, chip "Film ✕"), met View Transitions (`filmFilter()`). Tik op de titel = naar Films met die film open.

### Films
- Eén paneel met kop "Films A–Z" / "op eerstvolgende voorstelling" / "op Letterboxd-score"; regel = poster 54×72 | titel + jaartal (gewone spatie ervoor, zodat een afgebroken jaartal niet inspringt) | "Regisseur · duur" en "★ score" (`sub()`) | labels (`.bs`; ≤600px eronder) | hartje.
- Openklappen: JS-vouwanimatie op de hele kaart (300 ms); de aangetikte titel blijft op dezelfde hoogte. Detail (`infoHTML`): poster | feiten (Letterboxd, Regie, Jaar, Duur, Land, Genre, Speelt) | beschrijving + links; daaronder de voorstellingen (`#list ol li`, tot 1150px in twee regels; die regel staat ná de basisregel).
- Genrewoorden (`GENRE`) gaan naar het detail; woorden die zeggen wélke film het is (Doc, Kinderfilm, Wes Anderson) blijven als label. `FILM_DAY_TIMES=false`: tijden van de gekozen dag links van de titel, uit maar op verzoek bewaard.
- Sorteren alleen in Films: knop naast de filters + menu `#sortmenu` (nog een keer = omgekeerd).

### Filters
- Groepen (`GROUPS` in `start()`): Soort (Classics, Docs, Special), Kenmerk (Letterboxd ★4+, Inleiding/nagesprek), Reeks (van Forum's reeksenpagina + `EXTRA_REEKSEN`), Zaal (alleen Voorstellingen), Status (Première, Laatste voorstelling, Laatste kaarten, Uitverkocht). Filmfilters `FN`, voorstellingsfilters `SFN`.
- Eén regel (dec 2026): binnen een groep OF, tussen groepen EN; alleen groep Kenmerk (Letterboxd ★4+, Inleiding/nagesprek) is ook binnen de groep EN (`AND`). Tik op een optie = aan/uit (`on`); het knopje ernaast (icoon `BAN`) = uitsluiten (`neg`, `data-x`), en uitsluiten gaat altijd voor. Soort is nu alleen Classics, Docs, Special.
- Pc: filterbalk met uitklapmenu's boven de lijst (`placeF()`); de zwevende filterknop opent op pc hetzelfde filterpaneel als op mobiel (`#fsheet`, `setFilters()`), als paneel boven de knop, zonder te scrollen; sluit bij klik erbuiten (composedPath) of Escape. Mobiel: `#fsheet` als vaste overlay met afvinklijst en "Toon …". De sheet-stijlen (`.fcard`, `.fdone` …) zijn gedeeld; alleen de plaatsing verschilt per media-query. Zwevende knoppen `#fab` (filter, sorteren) zodra de filterbalk uit beeld is.

### Kalender
- Pc: maand rechts, plakkend. Mobiel: strook met komende speeldagen (`drawStrip()`), "Hele maand" klapt uit (onthouden in `calfull`); met een film open staat de maand in de film (`place()`).
- Tik op een dag = dagfilter (`day`). Met een film gekozen zijn dagen van andere films grijs (`.oth`), zodat blauw alleen "deze film draait" betekent. Dagen zonder voorstellingen zijn altijd grijs (`.grid span.d`). Vandaag = lichtblauwe ring, gekozen dag = wit vlak met blauwe ring; voor een gekozen film (ontwerp A1, dec 2026): speeldag = lichtblauw vlak (`--cday`, tekst `--cdayt`), balkje onderin geel = laatste kaarten (`--barlk`), rood = laatste voorstelling (`--barfin`), uitverkocht = blauwe strepen (`--csold`), datum niet doorgestreept. Legenda = de labels zelf (Draait, Laatste kaarten, Laatste voorstelling, Uitverkocht). Vandaag = lichtblauwe rand (geen streepje meer), stip van vandaag ook lichtblauw; gekozen dag = alleen een rand in `--ink` (wit in donker, zwart in licht; legenda zegt welke), ook in de strook.

### Mijn lijst, Selectie, Meldingen, Nieuw
- Mijn lijst: hartjes (localStorage `mijnlijst`). Is een weergave (tabblad Films, dag uit) met kop "♥ Mijn lijst (n) … Alle films" en daaronder "Let op" (laatste voorstelling/kaarten van je films, inklapbaar, `letop`). Een ander tabblad in de onderste balk zet Mijn lijst uit.
- Mijn lijst, Tickets en Meldingen zijn één-tegelijk, ook op pc: Tickets/Meldingen openen zet Mijn lijst uit (`mineOff()`), Mijn lijst aanzetten sluit de panelen. Een filter of dag kiezen zet Mijn lijst ook uit (gaf bijna altijd een lege lijst). Mijn lijst aanzetten scrolt alleen op mobiel.
- Kopknoppen pc (tweede ontwerp A, dec 2026): icoon (24px) met het woord eronder, zoals de onderbalk op mobiel, zonder rand; actief = licht wit vlak (16%); teller rechtsboven op het icoon, geel stipje (nog te boeken) linksboven. Iconen: hart rood, ticket lichtblauw, vrienden roze, bel geel. (Daarvóór: glazen knoppen met rand.)
- Reeksavonden (Hoe lees ik een film?, Het boek was beter!, Spruit Cinema, Koolhovens Keuze …): de film staat in de labels ("Film: Persona" of "… / V for Vendetta"). `feat(x)` haalt hem eruit (zelfde regel als `candidates()` in de scraper); getoond als "Film: <b>…</b>" onder de titel (Voorstellingen, Films, Tickets; in Films staat het jaartal achter de film in plaats van achter de reekstitel, 12px), als feit "Film" in het detail (niet meer onder Genre), als label per voorstelling als een reeks meerdere films heeft, en in de Google Agenda-titel en de herinnering ("Hoe lees ik een film? – Persona", `fullTitle`).
- Kruisjes: weghalen in Tickets en vrienden zacht rood (`--xr`); filterchips en zoekbalk bewust in de oude stijl (gebruiker vond die mooier). Geboekt-vinkje in Tickets is groen gevuld (`.ibtn.ok`).
- Tickets (heette Selectie; in de code nog `sel`/`picks`/`#spanel`, localStorage `fsel`): titels zijn klikbaar (`data-film`: paneel dicht, filters weg, film open in Films onder de schuif). voorstellingen om samen te boeken. Paneel "Nog boeken" met per item Reserveer, ✓ geboekt, Google Agenda (`gcal()`), weghalen, en "Naar winkelmand" (Forum's winkelmand); daaronder "Geboekt".
- Geboekt = pick met `b:1` (handmatig, de gebruiker wil geen Forum-koppeling; een bookmarklet die Forum's bestellingenpagina uitleest is besproken en niet gekozen). Na Reserveer of Naar winkelmand vraagt het paneel "Gelukt?" (`askK`/`askAll`). In de lijst: groen gevuld vinkje (`.bkd`) op de plek van de + en label "Geboekt". Een geboekte film geeft geen Let op en de Worker stuurt er geen laatste-kans-meldingen voor. Teller Tickets = nog te boeken. Status-filter "Geboekt" (per voorstelling `isBooked`). Kop "Geboekt" in het paneel met extra ruimte + lijn erboven (`.bkh`), zonder icoon (gebruiker wilde het vinkje weg). "Leegmaken" laat geboekte staan.
- Meldingen-paneel (alleen met `api.json`): gevolgde uitverkochte voorstellingen, uitleg, opt-in voor nieuwe films/reeksen, "Controleer nu", ntfy-instellingen, "Je lijst op meer apparaten": code (≠ ntfy-onderwerp), Deel koppellink (`?koppel=<code>`), en een codeveld dat ook in de iPhone-beginschermapp werkt (die heeft eigen opslag; links openen in Safari). Koppelen met een code voegt de lijsten van dit apparaat samen in de andere code. Gekoppelde apparaten: elk apparaat stuurt header `x-dev: <id>|<naam>` (localStorage `fdev`, naam als "iPhone · app"); de naam gaat URI-gecodeerd mee (headers zijn Latin-1, anders werd "·" een �); de Worker bewaart ze in `u.devices` (max 10, hooguit één schrijfactie per uur per apparaat) en de site toont ze met "laatst gezien".
- Meldingen-paneel: bovenaan over de volle breedte de kaart "Gevolgde voorstellingen"; elke titel (`data-show`=tkey, `data-day`) sluit het paneel, zet Voorstellingen op die dag (filters/zoeken leeg) en laat die rij even oplichten (`.srow.flash`: blauw vlak met afgeronde blauwe rand, dooft via `.fade`); staat hij er niet meer, dan opent de film. Daaronder kaarten (`.ncards` > `.ncol` > `.ncard`): links "Wat wil je horen?" (`nsettings()`), rechts "Zo krijg je ze" (ntfy-stappen, test, Controleer nu), "Gevolgde voorstellingen" en "Je lijst op meer apparaten"; op smal scherm onder elkaar. Paneeltekst mag de volle breedte (`p{max-width:none}` binnen de panelen). De Safari-uitleg bij de code staat er alleen op iPhone/iPad (`devName`).
- Tickets ("Nog boeken", "Geboekt") en Vrienden (links Jij + Je vrienden, rechts Wie gaat wanneer) gebruiken dezelfde kaarten; op pc naast elkaar, op mobiel onder elkaar.
- Onderbalk mobiel: Nieuw lichtblauw, Tickets blauw (`--acc`, zoals de ticketknoppen), Mijn lijst rood, Vrienden roze; Agenda lichter grijs/wit (blauw als actief).
- Vriendenbolletjes: eigen kolom van 62px, gecentreerd, in lijst én filmdetail (`#list.hasfr ol li`), op pc op dezelfde x. Filmdetail smal (<1150px): bolletjes naast elkaar op regel 2 onder ticket/plus. "Wie gaat wanneer" (Vrienden) springt net als gevolgde voorstellingen naar de voorstelling (`goShow`).
- Open film in de lijst: afgeronde samenvatting met zachte blauwe rand.
- Gevolgde uitverkochte voorstelling: gevulde gele bel (`BELLF`); omgekeerde variant geprobeerd en op verzoek teruggezet.
- Verse data zonder herladen: bij terugkeren naar de site (na >5 min) en elke 30 min haalt `refresh()` films.json op; nieuwe versie → `start()` opnieuw (filters, dag, tab blijven), anders bij terugkeren alleen opnieuw tekenen zodat begonnen voorstellingen verdwijnen.
- Nieuw op de agenda (`drawNews()`): `news` uit `update_news()` in de scraper, voor iedereen gelijk, venster 14 dagen, max 40. Nulmeting was de run van 6 dec 2026 ~01:00; daarvóór bestaande films/tijden tellen nooit als nieuw. De teller telt items na localStorage `nieuwgezien` (per apparaat), gezet bij openen.
- Selectie en Meldingen delen één paneelstijl (`:is(#npanel,#spanel)`, `.it`, `.ibtn`, `.btn`, `.btn.ghost`, `.row`); Nieuw (`.news`) volgt die stijl.

### Mobiel (≤760px)
- Onderste balk `#tabbar`: Agenda, Nieuw, Mijn lijst, Tickets, Vrienden (Meldingen via tandwiel) (stuurt door naar de kopknoppen/panelen). `body[data-screen]` (gezet in `hdrBtns()`) = agenda | nieuw | mine | sel | meld | filters; Nieuw/Selectie/Meldingen/Filters zijn eigen schermen met blauwe pagina.
- LET OP: het body-attribuut heet `data-screen`, niet `data-view` (`[data-view]` is van de tabknoppen).
- Voet op elk scherm 24px onder de inhoud en doorlopend onder de balk. Een korte lijst moet toch onder de schuif kunnen scrollen: die ruimte gaat onder de voet (`--room`, `room()`), niet in de lijst.

### Scrollen
- Herijkt (dec 2026, op verzoek: minder automatisch scrollen): filters wijzigen scrolt niet (pc en chips in de kop); het filterscherm op mobiel is een vaste overlay (`#fsheet`, position:fixed) zodat de pagina eronder blijft staan, en sluiten springt (zonder glijden) alleen naar de agenda als je in de lijst zat. Dag kiezen scrolt alleen als de strook/lijst boven beeld is. `glide()` springt bij afstanden > 1,2 scherm in plaats van te glijden. Titel tikken onthoudt je plek in Voorstellingen (`back`); het tabblad Voorstellingen brengt je daar terug.
- `glideRender(target)`: houdt de lijsthoogte vast, tekent opnieuw, glijdt dan (eigen easing, 0,3–0,65 s, `glide()`) naar het doel. Gebruikt door dagkeuze (`softRender()`), filters, sorteren, Mijn lijst en titel-tik.
- Mijn lijst aan/uit (kopknop en onderbalk) scrolt nooit, ook niet op mobiel (`glideRender(()=>null)`): je blijft waar je was.
- `reveal(el)` scrollt alleen als iets onder de schuif of onderaan het scherm valt. Tabwissel houdt de schuif op zijn plek.
- Deeplink `?film=<titel>` opent Films met die film open (gebruikt door de Worker).

## Meldingen (Worker)
- Bezoeker = willekeurige code (localStorage `fmeld` = {code, topic}); KV `u:<code>` = {code, topic, films, track, sel, prefs, sent, name, fid, friends}. Endpoints: POST /list, GET/PUT /list?code=, GET /friends, POST /friend, /unfriend, /check, /resend, /test.
- Sync: na koppelen is de Worker-kopie de waarheid (`pull()` bij laden en bij terugkeren naar het tabblad); alleen bij koppelen wordt samengevoegd. Wijzigingen gaan na 500 ms met PUT.
- Cron `15 * * * *`: per film op de lijst eenmalig laatste voorstelling, laatste kaarten, speeltijden bekend (alleen voor films met een première-item); opt-in nieuwe films (gebundeld) en nieuwe reeksen (tegen `state:seen`).
- Cron `*/5 * * * *`: tracker voor gevolgde uitverkochte voorstellingen (`availability()` op de filmpagina); meldt uitverkocht → beschikbaar met de directe boeklink.
- Ook in de 5-minutencron: `remind()` stuurt één herinnering ~1 uur voor elke geboekte voorstelling (`sel` met `b`), met zaal uit films.json (alleen opgehaald als er iets te herinneren is); sleutel `rem|pad|datum|tijd` in `sent`.
- Vrienden: elk account krijgt een openbare vriend-id (`fid`, KV `f:<fid>` → code, `ensureFid()` bij GET /list) en een naam (`name`, PUT /list). Deellink `?vriend=<fid>` → POST /friend?f= maakt de vriendschap wederzijds (`u.friends` = codes, nooit naar de site). GET /friends geeft per vriend alleen naam, fid en komende geboekte voorstellingen. POST /unfriend haalt het aan beide kanten weg. Bij een PUT met nieuw geboekte voorstellingen krijgen vrienden met `prefs.friendBooked` een push ("Sanne gaat naar Dune", `tellFriends`, via ctx.waitUntil). Keuzes gebruiker: alleen geboekte voorstellingen delen, wederzijds via één link, melding optioneel.
- Eigen scherm Vrienden (proef, dec 2026; gebruiker wil misschien terug): onderbalk Agenda · Nieuw · Mijn lijst · Tickets · Vrienden; Meldingen zit op mobiel achter knop `#gear` rechtsboven in de kop (groot geel belletje naast de bijwerktijd, zonder tekst; een tandwiel was niet duidelijk, bel + woord eronder drukte de tijd weg). Het Meldingen-paneel begint met een uitlegblok (`.nintro`)., op pc blijft de knop Meldingen en komt er een knop Vrienden (`#vbtn`). Paneel `#fpanel` (`drawFriends()`, `openFriends()`), scherm `data-screen=vriend`: Jij (naam + deel vriendlink), Wie gaat wanneer (`friendShows()`/`friendList()`, ook gebruikt door het blok Vrienden gaan in Tickets), Je vrienden + meldingsvinkje. Zonder account: knop "Begin met vrienden" maakt stil een account (geen ntfy nodig). Klikhandlers gedeeld (`panelClick`, `prefChange`, `titleOpen`). Terugdraaien = de commit "Vrienden als eigen tabblad" terugzetten.
- Vrienden als bolletjes met initiaal (`fdots()`, naam in title/aria-label): letter en achtergrond in dezelfde kleur (achtergrond = kleur 22% gemengd met `--bg`). Eigen kolom rechts van de labels (`.frc`): pc-voorstellingsregel extra kolom 62px, mobiel een smalle kolom van 24px met de bolletjes onder elkaar, Films-regel vóór het hartje; alleen als je vrienden hebt (`#list.hasfr`). In het filmdetail achter de labels. In Tickets en Vrienden blijven de namen voluit.
- Site: `friends`/`fmap`/`going(x)` (vriend-objecten); label "Test gaat" / "Test en Arno gaan" / "Test, Arno en Peter gaan" (vanaf vijf: "… en 2 anderen", `goingTxt`), elke vriend een eigen kleur (`fcol`, palet `FCOL`, op volgorde van fid zodat het vast blijft), grijze rest (`.b.fr`) bij voorstellingen; Status-filter "Vrienden gaan"; (het blok "Vrienden gaan" in Tickets is op verzoek weer weg; staat in Vrienden); in Meldingen naam, "Deel je vriendlink" (navigator.share of klembord), vriendenlijst met ✕, vinkje voor de melding. `?vriend=` maakt zo nodig eerst een account. Filteropties Geboekt en Vrienden gaan (`DYN`) staan er alleen als ze iets opleveren, ook als dat pas na het laden zo is.
- Bewaking in de Worker: `staleCheck()` in de uurcron stuurt één push naar Worker-secret `ALERT_TOPIC` (door worker.yml gezet uit repo-secret `NTFY_TOPIC`) als films.json ouder is dan 8 uur; per verouderde versie één keer (`state:stale`).
- Meldingsinstellingen (ontwerp A, dec 2026; site `nsettings()`, Worker `pref()`/`DEF`, standaarden moeten gelijk blijven): Mijn lijst `lastChance` (aan), `premiere` (aan), `extraShow` (uit; uit de `news` van de scraper, soort "tijden"); Tickets `remind` = 30/60/120/morning/off (60; ochtend = vanaf 09:00 op de dag zelf); Nieuw `newFilms`, `newSeries`, `newByDirector` (alleen als newFilms uit staat; regisseur via Forum's Regie, op achternaam); Vrienden `friendBooked`, `friendMine` (vriend boekt een film van jouw lijst); Overzicht `weekly` (maandag in de uurcron van 08:15, `weekly()`, sleutel `week|datum`), `quiet` (aan: 23:00–08:00 gaan berichten met ntfy-prioriteit 2, dus zonder geluid). Schakelaars `.swi` (gestylede checkbox), rustige tekst (400).
- Tellers in balk/kop: Tickets = aantal geboekte komende voorstellingen + geel stipje (`.dot.todo`) als er nog iets te boeken is; Vrienden = boekingen van vrienden die je nog niet zag (localStorage `vriendgezien`, bij openen van Vrienden bijgewerkt; de eerste keer telt alles als gezien).
- ntfy.sh: `notify()` geeft "" bij succes, anders een reden; pas bij succes telt een melding als verstuurd. Logs: Cloudflare-dashboard → Workers → forum-films → Logs.

## Bewaking
Beide workflows sturen een ntfy-melding naar secret `NTFY_TOPIC` als iets misgaat. Test: Actions → Scrape en publiceer → Run workflow met "Stuur een testmelding".

## Testen
- `python scrape.py --selftest` (geen internet) na elke scraperwijziging; de workflow draait het ook.
- Site: Playwright met `/usr/bin/google-chrome`, 390px en 1400px, `service_workers='block'` (anders omzeilt de service worker gemockte `films.json`). Lokaal serveren met `python3 -m http.server`.
- Voor grote CSS-opruimingen: computed styles van alle elementen in vaste scenario's (vaste klok via `ctx.clock.set_fixed_time`, vaste films.json) vóór en na vergelijken.
- Na een push: `gh run list -R L-Dot/forum-films` tot "Scrape en publiceer" klaar is.

## Open punten
- Logo (nu placeholder "F+"); liever een woordmerk of met referentie.
- De repository is openbaar en de site toont teksten en beelden van Forum: niet breed delen.
- Tickets: vinkje "Markeer als geboekt" zachtgroen (groene lijn/rand); geboekt = zachtgroen vlak met groen vinkje (`.ibtn.ok`), net als het vinkje bij een gekozen voorstelling.
- Letterboxd-sterren in de filmlijst zijn uit te zetten (`noStars`, localStorage `geensterren`): schakelaar "Sterren" naast Kinderfilms in de filterbalk (pc) en "Letterboxd-sterren tonen" in het filterscherm (mobiel), alleen in de Films-weergave. In het filmdetail blijft de score staan.
- Vegen tussen Voorstellingen en Films (mobiel): de inhoud (alles behalve de schuif `.vtabs`) volgt de vinger (`touchmove`, `#list{touch-action:pan-y}`), schuift weg en de andere weergave schuift in (`slide()`); te kort of de verkeerde kant op veert terug. Met reduced motion gewoon wisselen.
