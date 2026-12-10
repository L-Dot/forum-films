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
- LET OP: GitHub's eigen `schedule` heeft nooit gevuurd. De Worker-cron `0 7-22 * * *` (elk uur overdag, dec 2026; eerst 4x per dag) start de scrape met `workflow_dispatch` (`startScrape()`). `REFRESH_UTC` in index.html moet daarmee kloppen (de site toont "volgende sync rond …").

## Data (`films.json`)
`{updated, shows:[{d:"DD-MM-YYYY", t:"HH:MM"|"" , e:"HH:MM", pre, title, tag, st, tk, path, zaal}], series:[{name, kind:"retro"|"reeks", url, paths}], specials:[path], news:[{at, kind:"film"|"tijden"|"reeks"|"weg", title, n, what:"film"|"reeks" (bij weg)}], info:{path:{url, desc, img, poster, dir, year, min, land, lb:{url, rating, poster, year, min}, lbv}}}`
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
- Tik op een dag = dagfilter (`day`). Met een film gekozen zijn dagen van andere films grijs (`.oth`), zodat blauw alleen "deze film draait" betekent. Dagen zonder voorstellingen zijn altijd grijs (`.grid span.d`). Vandaag = lichtblauwe ring, gekozen dag = wit vlak met blauwe ring; voor een gekozen film (ontwerp A1, dec 2026): speeldag = lichtblauw vlak (`--cday`, tekst `--cdayt`), hele dag in labelkleur: laatste kaarten amber (`--clk`/`--clkt`, als `.b.lk`), laatste voorstelling rood (`--cfn`/`--cfnt`, als `.b.fn`; uitverkocht+laatste = rode strepen `--cfnsold`) — dec 2026, eerst een balkje onderin; uitverkocht = blauwe strepen (`--csold`), datum niet doorgestreept. Legenda = de labels zelf (Draait, Laatste kaarten, Laatste voorstelling, Uitverkocht) plus randsymbooltjes (`.sw.rg`) voor vandaag en gekozen dag. Vandaag = lichtblauwe rand (geen streepje meer), stip van vandaag ook lichtblauw; gekozen dag = alleen een rand in `--ink`, ook in de strook.

### Mijn lijst, Selectie, Meldingen, Nieuw
- Mijn lijst: hartjes (localStorage `mijnlijst`). Is een weergave (tabblad Films, dag uit) met kop "♥ Mijn lijst (n) … Alle films" en daaronder "Let op" (laatste voorstelling/kaarten van je films, inklapbaar, `letop`). Een ander tabblad in de onderste balk zet Mijn lijst uit.
- Mijn lijst, Tickets en Meldingen zijn één-tegelijk, ook op pc: Tickets/Meldingen openen zet Mijn lijst uit (`mineOff()`), Mijn lijst aanzetten sluit de panelen. Een filter of dag kiezen zet Mijn lijst ook uit (gaf bijna altijd een lege lijst). Mijn lijst aanzetten scrolt alleen op mobiel.
- Kopknoppen pc (tweede ontwerp A, dec 2026): icoon (24px) met het woord eronder, zoals de onderbalk op mobiel, zonder rand; actief = licht wit vlak (16%); teller rechtsboven op het icoon, geel stipje (nog te boeken) linksboven. Iconen: hart rood, ticket lichtblauw, vrienden roze, bel geel. (Daarvóór: glazen knoppen met rand.)
- Reeksavonden (Hoe lees ik een film?, Het boek was beter!, Spruit Cinema, Koolhovens Keuze …): de film staat in de labels ("Film: Persona" of "… / V for Vendetta"). `feat(x)` haalt hem eruit (zelfde regel als `candidates()` in de scraper); getoond als "Film: <b>…</b>" onder de titel (Voorstellingen, Films, Tickets; in Films staat het jaartal achter de film in plaats van achter de reekstitel, 12px), als feit "Film" in het detail (niet meer onder Genre), als label per voorstelling als een reeks meerdere films heeft, en in de Google Agenda-titel en de herinnering ("Hoe lees ik een film? – Persona", `fullTitle`).
- Kruisjes: weghalen in Tickets en vrienden zacht rood (`--xr`); filterchips en zoekbalk bewust in de oude stijl (gebruiker vond die mooier). Geboekt-vinkje in Tickets is groen gevuld (`.ibtn.ok`).
- Tickets (heette Selectie; in de code nog `sel`/`picks`/`#spanel`, localStorage `fsel`): titels zijn klikbaar (`data-film`: paneel dicht, filters weg, film open in Films onder de schuif). voorstellingen om samen te boeken. Paneel "Nog boeken" met per item Reserveer, ✓ geboekt, Google Agenda (`gcal()`), weghalen, en "Naar winkelmand" (Forum's winkelmand); daaronder "Geboekt".
- Geboekt = pick met `b:1` (handmatig, de gebruiker wil geen Forum-koppeling; een bookmarklet die Forum's bestellingenpagina uitleest is besproken en niet gekozen). Na Reserveer of Naar winkelmand vraagt het paneel "Gelukt?" (`askK`/`askAll`). In de lijst: groen gevuld vinkje (`.bkd`) op de plek van de + en label "Geboekt". Een geboekte film geeft geen Let op en de Worker stuurt er geen laatste-kans-meldingen voor. Teller Tickets = nog te boeken. Status-filter "Geboekt" (per voorstelling `isBooked`). Kop "Geboekt" in het paneel met extra ruimte + lijn erboven (`.bkh`), zonder icoon (gebruiker wilde het vinkje weg). "Leegmaken" laat geboekte staan.
- Meldingen-paneel (alleen met `api.json`): gevolgde uitverkochte voorstellingen, uitleg, opt-in voor nieuwe films/reeksen, "Controleer nu", ntfy-instellingen, "Je lijst op meer apparaten": code (≠ ntfy-onderwerp), Deel koppellink (`?koppel=<code>`), en een codeveld dat ook in de iPhone-beginschermapp werkt (die heeft eigen opslag; links openen in Safari). Koppelen met een code voegt de lijsten van dit apparaat samen in de andere code. Gekoppelde apparaten: elk apparaat stuurt header `x-dev: <id>|<naam>` (localStorage `fdev`, naam als "iPhone · app"); de naam gaat URI-gecodeerd mee (headers zijn Latin-1, anders werd "·" een �); de Worker bewaart ze in `u.devices` (max 10, hooguit één schrijfactie per uur per apparaat) en de site toont ze met "laatst gezien".
- Meldingen-paneel: bovenaan over de volle breedte de kaart "Gevolgde voorstellingen"; elke titel (`data-show`=tkey, `data-day`) sluit het paneel, zet Voorstellingen op die dag én die film (`day` + `sel`, beide als chip te wissen; overige filters/zoeken leeg) en laat die rij even oplichten (`.srow.flash`: blauw vlak met afgeronde blauwe rand, dooft via `.fade`); staat hij er niet meer, dan opent de film. Daaronder kaarten (`.ncards` > `.ncol` > `.ncard`): links "Wat wil je horen?" (`nsettings()`), rechts "Zo krijg je ze" (ntfy-stappen, test, Controleer nu), "Gevolgde voorstellingen" en "Je lijst op meer apparaten"; op smal scherm onder elkaar. Paneeltekst mag de volle breedte (`p{max-width:none}` binnen de panelen). De Safari-uitleg bij de code staat er alleen op iPhone/iPad (`devName`).
- Tickets ("Wil gaan" (heette Nog boeken), "Geboekt") en Vrienden (links Jij + Je vrienden, rechts Wie gaat wanneer) gebruiken dezelfde kaarten; op pc naast elkaar, op mobiel onder elkaar.
- Onderbalk mobiel: Nieuw lichtblauw, Tickets blauw (`--acc`, zoals de ticketknoppen), Mijn lijst rood, Vrienden roze; Agenda lichter grijs/wit (blauw als actief).
- Vriendenbolletjes: eigen kolom van 62px, gecentreerd, in lijst én filmdetail (`#list.hasfr ol li`), op pc op dezelfde x. Filmdetail smal (<1150px): ticket boven plus helemaal rechts (kolom 4, rij 1/2), bolletjes gestapeld links daarvan (kolom 3, over beide rijen). Filmrij (summary) smal (<1150px): bolletjes gestapeld, zo dicht mogelijk bij het hartje, zodat de titel ruimte houdt. "Wie gaat wanneer" (Vrienden) springt net als gevolgde voorstellingen naar de voorstelling (`goShow`).
- Open film in de lijst (frame A): blauwe rand (acc 55%) met ronde hoeken om de hele film, hele kaart licht getint (`--tint` 45% over `--bg`), kop loopt met een verloop in die tint over. Dichtklappen met `fill:'forwards'` en pas na sluiten `cancel()` (anders één frame volle hoogte = flits). Een andere film openen: de vorige klapt tegelijk dicht (naam tijdelijk weg, eigen animatie) en de aangetikte titel blijft staan (`scrollBy` per frame, scroll anchoring zolang uit).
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
- Meldingsinstellingen (ontwerp A, dec 2026; site `nsettings()`, Worker `pref()`/`DEF`, standaarden moeten gelijk blijven): Mijn lijst `lastChance` (aan), `premiere` (aan), `extraShow` (uit; uit de `news` van de scraper, soort "tijden"); Tickets `remind` = kommalijst van 30/60/120/morning, of off (60; ochtend = vanaf 09:00 op de dag zelf); Nieuw `newFilms`, `newSeries`; Vrienden `friendBooked`, `friendMine` (vriend boekt een film van jouw lijst); Overzicht `weekly` (maandag in de uurcron van 08:15, `weekly()`, sleutel `week|datum`), `quiet` (aan: 23:00–08:00 gaan berichten met ntfy-prioriteit 2, dus zonder geluid). Schakelaars `.swi` (gestylede checkbox), rustige tekst (400).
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
- Tickets: vinkje "Markeer als geboekt" zachtgroen (groene lijn/rand). Onder Geboekt geen vinkje; ✕ zet hem terug naar Nog boeken (`unbook`). Titels in Tickets springen naar de voorstelling (`data-show`, `goShow`), net als Meldingen en Vrienden.
- Letterboxd-sterren in de filmlijst staan voor nieuwkomers uit en zijn aan te zetten (`noStars`, localStorage `geensterren`: alleen '0' = aan): schakelaar "Sterren" naast Kinderfilms in de filterbalk (pc) en "Letterboxd-sterren tonen" in het filterscherm (mobiel), alleen in de Films-weergave. In het filmdetail blijft de score staan.
- Zwevende filterknop (`#fab`, bij wegscrollen): naast de knop chips met het actieve dagfilter en (Voorstellingen) filmfilter (`#fabd`, `.fchip`, ✕ = weghalen), dezelfde voorwaarden als `#daybar`.
- Filminfo pc: kolommen poster | feiten (`minmax(0,max-content)`) | beschrijving (min 260px), zodat een lang genre de beschrijving niet platdrukt.
- `hdrBtns()`/`fabs()` schrijven knoppen alleen bij verandering (`put(el,html)` onthoudt de laatste string in `el._h`, `att()` voor attributen); eerder herschreven ze bij elke render alle iconen, waardoor onderbalk en ronde knoppen knipperden (vooral bij vegen). Niet ergens anders `innerHTML` van die knoppen zetten, anders klopt `_h` niet meer.
- Naar-boven-knop `#totop`: zelfde stijl als de ronde filterknop (achtergrond `--bg`, rand, blauw pijl-icoon).
- Filterscherm mobiel: schakelaars Kinderfilms/Sterren klein (30×18) en dicht op elkaar.
- Snelheid wisselen (gemeten met 4× tragere cpu): Films 230–370 → ~110–160 ms, Voorstellingen 250–320 → ~140–210 ms. Hoe: het uitklapdeel van een film wordt pas gebouwd bij openen (`filmBody(f)`, `fillBody(d)` in de klik- en toggle-handler; `render()` bouwt alleen het deel van `sel`). Geen `content-visibility` meer (dec 2026): geschatte hoogtes lieten je na swipen op de verkeerde plek landen. Test: /tmp/gf.py (open film moet op ±66px eindigen).
- Hover-tint op filmrijen alleen bij een echte muis (`@media(hover:hover)`), anders bleef hij op telefoons hangen na tikken.
- Kop pc (concept A, dec 2026): knoppen (`.hbtns`) elk 70px, rechts uitgelijnd op de rechterrand van de lijstkolom (= rechterkant van de schuif); zoekveld vult de rest (minstens titelbreed). Breedtes via `topSize()` (zet `--tw`/`--bw` op `.top`; opnieuw als Vrienden/Meldingen verschijnen; te smal of mobiel → oude opmaak, `.hbtns{display:contents}`). In rust: elke knop een vaag wit vlakje (7%), hover 14%, Mijn lijst aan 20% met lichte rand. Open paneel: de knop wordt een tab in de paneelkleur (`aria-expanded=true`: `--bg`, ronde bovenhoeken, 1px over de paneelrand), paneel zonder marge eronder; icoon in lichte modus donkerder (Tickets `--acc`, Vrienden roze, Meldingen oker).
- Hulp: kaart `#intro` (`showHelp()`) in de kop, drie kolommen (Kijken; Bewaren en boeken; Meldingen en vrienden). Verschijnt vanzelf bij het eerste bezoek (tot "Begrepen", localStorage `uitleg`) en opnieuw via de knop "Hulp en uitleg" in de voettekst (`[data-help]`, scrolt naar boven).
- Voettekst: regel over privacy (geen account, e-mail of tracking; code op je apparaat; vrienden zien alleen naam en geboekte voorstellingen).
- Films-weergave met een open film, tik op een dag in de agenda (zonder actief dagfilter): draait de film die dag, dan blijven die voorstellingen in de kaart opgelicht (`li.hlr`) en krijgt de dag de rand van een gekozen dag (`hl`/`hlT`, `pk(k)`), zonder scrollen; nog eens tikken zet het uit;  Eerder filterde dit de filmlijst (sprong omhoog, film klapte dicht).
- Worker, rem op schrijven (zodat niemand de dagelijkse KV-schrijflimiet van het gratis plan opmaakt): alle niet-GET-aanvragen max 30/min per IP (`RL`), nieuwe codes max 3/min per IP (`RL_NEW`), beide rate-limit-bindings in wrangler.toml (per Cloudflare-locatie); plus max 200 nieuwe codes per dag (`stat:new:<datum>` in KV). Zonder binding (lokale tests) geen rem. Test: /tmp/rl.mjs. Bij veel gebruikers: Workers Paid.
- Agenda voor nieuwkomers: mobiel standaard alleen komende dagen (strook, `calFull` false tot iemand "Hele maand" kiest; onthouden in `calfull`). Pc toont altijd de maand.
- Oplichten (`.flash` op `.srow` en filmdetail-`li`): dunne rand (1px, acc 55%) met licht blauw vlak als `::before` achter de rij, 6px breder dan de rij (geen overlap met tekst, geen verschuiving); dooft via `.fade` (opacity).
- Filmdetail: kopje "Voorstellingen" (16px, ink) met het aantal als blauw bolletje (`.olh .n`); zonder tijden "nog geen tijden" in grijs.
- Hulp, Kijken: kaart van een voorstelling = alle voorstellingen van die film; titel = filmdetails.
- Vrienden in de agenda (ontwerp B): `fday` (dag → unieke vrienden, gevuld in `setFriends`), `cfr(k)` zet max. 3 mini-initialen (14px, vriendkleur) rechtsboven in de dag, in maand én strook; titel van de dag noemt wie er gaat. Met een film gekozen alleen vrienden die naar díe film gaan (`dfr(k,f)`), anders lijkt het alsof ze die film zien.
- Scrape elk uur van 7 tot 22 uur UTC (`SCRAPE_CRON` in worker.js, crons in wrangler.toml, `REFRESH_UTC` in index.html voor "volgende sync", hulptekst; scrape.yml-schedule voor de vorm). Per run ±15–20 pagina's bij Forum met 1,5 s pauze.
- Tickets: voorstellingen die al begonnen zijn (`upcoming`) verdwijnen uit Nog boeken en Geboekt, bij het laden (`start`) én bij het ophalen van de server (`pull`); als er iets wegvalt wordt de opgeschoonde lijst meteen weer opgeslagen (`sync`). Test: /tmp/px.py.
- Filmdetail pc (≥1151px): labels per voorstelling in een eigen kolom, precies onder de labels van de filmrij. `#list details[name=film]` is een container; `--lw:min(300px,34cqw)` = breedte van `.bs`; kolom `--lc = --lw − 42px` (verschil ticket+plus+kaartpadding t.o.v. hartje+rijpadding). `.lmid{display:contents}` op pc. Smaller: oude opmaak (labels onder de zaal). Meten: /tmp/al.py, /tmp/al3.py (met vrienden).
- Agenda met Mijn lijst aan: vriendenbolletjes alleen voor films op je lijst (`dfr`).
- Klik-combinaties testen: /tmp/fuzz.py `<seed> <breedte> <stappen>` (willekeurige kliks/vegen/zoeken/filters/panelen met nep-API en vrienden, na elke stap invarianten: geen fouten, één weergave, max. één open film/paneel, aria in sync, geen achtergebleven verschuiving, pagina niet breder dan scherm, chips bij filterknop = daybar). Vond: horizontaal vegen op het filterscherm (mobiel) werd 'terug' in de browser → `#fsheet{touch-action:pan-y pinch-zoom}`; `#list` ook `pan-y pinch-zoom` (inzoomen blijft kunnen).
- Tickets: knop "In Google Agenda" alleen bij Geboekt, niet bij Nog boeken (eerst boeken, dan pas in je agenda; wens gebruiker).
- Filmrij: Letterboxd-score (als aan) op dezelfde regel als regisseur en duur, met een stip ertussen (`sub()`), in dezelfde 14px.
- Regie in het filmdetail linkt naar de Letterboxd-pagina van de regisseur: `lb_page` leest `a[href^="/director/"]` van de Letterboxd-filmpagina (`lb.dirs = [[naam, url]]`, max. 4); films die al gematcht waren krijgen dat eenmalig bij (alleen als de pagina laadt, anders volgende run opnieuw). Zonder `dirs`: gewone tekst van Forum.
- Delen (koppellink, vriendlink): `shareLink()` probeert het deelmenu; mislukt dat (behalve zelf annuleren), dan kopiëren naar klembord met melding; lukt ook dat niet, dan staat de link in de melding. Telefoon: knoppen in panelen onder elkaar, volle breedte (`.row:not(:has(input))`); rijen met een invoerveld blijven naast elkaar.
- Filterscherm mobiel: bij openen wordt `scrollY` onthouden (`fy`), bij sluiten terug naar die plek (eerder: naar boven van de agenda). Sorteeroptie heet "Letterboxd-rating".
- Sorteren: alleen via de zwevende sorteerknop (`sortFab`) en alleen als je onder de bovenkant van de lijst zit, schuift de pagina omhoog naar de lijst; via de knop bovenaan nooit scrollen.
- Introtekst in de kop noemt: dag/filters/Mijn lijst, seintjes (weer kaarten, laatste kansen, nieuwe films) en geboekte voorstellingen van vrienden.
- Dagstrook (mobiel) met een film gekozen: alle dagen blijven staan; dagen van de film blauw (`on`, met laatste kaarten/voorstelling/uitverkocht van die film), andere dagen grijs (`oth`), zoals de maandweergave. Zonder gekozen dag schuift de strook naar de eerste dag van de film.
- Agenda met een film gekozen: alleen de dagen van die film zijn aan te tikken (maand én strook); andere dagen zijn grijs en geen knop. Legenda dan alleen filmtitel + labels (geen uitleg over vandaag/gekozen dag).
- Filmrij telefoon (≤600px): regel regisseur/duur/sterren 13px en iets kleinere tussenruimte, zodat hij vaker op één regel past (bij 390px breed wrapt nog ±40% i.p.v. 67%); "· ★ x" breekt als geheel (`.nw`).
- Pop-ups in de site (listen/toast via ntfy SSE en browsermeldingen) zijn verwijderd op verzoek (dec 2026); meldingen gaan alleen via de ntfy-app.
- Deelmenu Android: na een paar keer delen weigert Chrome soms (een eerdere deelactie 'hangt'); dan valt `shareLink` terug op kopiëren.
- Regisseurslink (`a.dl` in `.facts`) heeft dezelfde stijl als "Filmpagina op Forum ↗" en "Letterboxd ↗" (blauw, vet, geen onderstreping, ↗ vast aan het laatste woord).
- Filmrij telefoon (≤600px) is een grid: poster over twee rijen, titel+regisseur in rij 1, labels (`.bs`) direct daaronder in rij 2 naast de poster (eerder een eigen rij onder de poster → veel witruimte), vriendenbolletjes en hartje rechts over beide rijen.
- Agenda: dagfilter gaat voor op de oplichting in een open film (`pk` en `.hlr` alleen zonder `day`), anders twee omrande dagen. Klik-test controleert nu ook dat een film na het aantikken van de titel bovenaan het scherm staat.
- ntfy: anoniem publiceren telt per IP, en Cloudflare-Workers delen IP's met veel anderen → het dagquotum van ntfy.sh kan opraken buiten ons om (testmelding: "ntfy weigerde het bericht (ntfy 429 …)"). Optioneel secret `NTFY_TOKEN` (token van een gratis ntfy.sh-account; worker.yml zet het als Worker-secret) → `Authorization: Bearer`, eigen quotum. Foutmelding bevat nu ntfy's reden. Test: /tmp/nt429.mjs.
- Delen v2: weigert de browser het deelmenu (niet zelf geannuleerd), dan wordt de link gekopieerd én staat in de melding een knop "Toch het deelmenu" (`reshare`) die het met een nieuwe tik opnieuw probeert. Test: /tmp/sh3.py. Introtekst zonder 'laatste kansen'.
- Agenda met film gekozen: grijze dagen zonder bolletje. Filmrij: titelblok verticaal gecentreerd naast de poster (pc altijd; telefoon als er geen labels zijn, dan over beide rijen).
- Filmkaart, voorstellingen ontwerp A (dec 2026): per dag één regel (`.cday[data-dk]`) met tijdblokjes (`.ct`), kleur per status (`chipCls`: geboekt groen vlak, bij Tickets groene rand, uitverkocht doorgestreept/gestreept, laatste voorstelling rood, laatste kaarten geel), vriendeninitialen in het blokje. Tik = het blokje zelf klapt open (ontwerp C, `chipOpen`, `.ct.open`): begin–eindtijd, zaal, labels, vrienden, ticket, plusje/bel; loopt over meerdere regels door als het niet past (telefoon); tik op de tijd sluit. `openCk` onthoudt welke open is, ook na een render. Oude volledige lijst bewaard als `filmBodyList`; terugzetten: `SHOWLIST='list'`.
- Wisselen Voorstellingen ↔ Films: elke weergave onthoudt de eerste zichtbare rij onder de schuif en zijn plek op het scherm (`vpos`, `setMode`), en zet die na terugkomen terug (nog eens na twee frames, als de dagen eromheen zijn opgemaakt). Nog niet bezochte weergave begint bovenaan de lijst. Test: /tmp/vp.py.
- Open tijdblokje: vrienden direct naast de tijd op één regel (`.cthd`), tijd verticaal gecentreerd. Filmchip ("Film: …  ✕") staat ook in Films als er een film open is (daybar en zwevende knop); ✕ sluit de film. Chips worden bijgewerkt bij openen/sluiten van een film (toggle-handler).

## Zoeken, Wis alles, Mijn lijst (dec 2026)
- Dagstrook (mobiel) houdt altijd alle komende dagen; dagen zonder treffer (zoeken, filters, gekozen film) zijn grijze, niet-klikbare spans. drawStrip(base,f,all).
- Vriendenbolletjes in maand en strook: alleen vrienden met een geboekte voorstelling die door de huidige filters komt (visKeys, gezet in drawCal uit base). Met een film gekozen: die film. fday is weg.
- Zoekterm is een eigen actief filter: "Zoek" chip in #daybar (#qchip) en in #fabd (data-fx="q"); clearQ() wist hem.
- Wis alles (#clr): .fbtn.clr-pil in de filterbalk, zichtbaar zodra er iets filtert (filters, dag, film of zoekterm) en wist dat allemaal. Mijn lijst blijft staan.
- Mijn lijst gaat alleen uit via "Alle films" (en bij openen van Tickets/Meldingen/Vrienden of een andere tab). Filters, dag kiezen en Wis alles laten hem aan; een film uit Let op houdt hem aan als die film op je lijst staat.
- Let op: `#list details.alerts>summary` zet de filmkaart-summarystijl (grid op mobiel) uit. Op telefoons: titel op regel 1, label + datum/tijd op regel 2 (zaal verborgen).
- Uitgeklapte film: tik ergens op het blad (niet op links, knoppen, tijden of de open tijd) en hij klapt in; dat klikt de summary, dus dezelfde logica als bovenaan tikken. Tekst selecteren klapt niet in.
- Tijdknoppen (.ct): status alleen in de rand (--cb): geel laatste kaarten, rood laatste voorstelling, groen geboekt, groen gestippeld nog boeken; uitverkocht doorgestreept zonder streepjesachtergrond. Ook in de opengeklapte tijd.
- Tijd openen = ballonnetje (chipBal): de getikte tijd krijgt een ring (.ct.on), eronder een .cbal over de hele dagregel met eindtijd, zaal, labels, vrienden, ticket en plus; het puntje wijst naar de tijd via --ax (aim()). Tik op de ballon (niet op ticket/plus) of de tijd zelf om te sluiten. Ontwerp C (.ct.open) is weg.
- Tik-om-in-te-klappen negeert #cal (de agenda staat op de telefoon in de open film) en de ballon. Op de telefoon eindigt een film na inklappen bovenaan onder de tabs (d._al in de toggle-handler, tabEdge()).
- #list is in beide weergaven minstens 100dvh+24px. settle() (ResizeObserver als de lijst krimpt, na setMode en na sluiten van het filterblad): voorbij de laatste rij → terug naar de rijen (was het zwarte scherm bij Fantastic Mr. Fox: terug naar een diepe positie in een korte lijst), footer in beeld → net zo ver omhoog dat hij weg is.
- Naar Films met een film gekozen (telefoon): agenda bovenaan in beeld. Zonder film: onthouden plek.
- Dag tikken in de agenda (telefoon): agenda blijft staan (de Dag-chip erboven duwde hem omlaag), geen glide meer naar boven.
- Dagstrook: met een film gekozen geen 60-dagen-limiet; een stippeltje (.sgap) waar dagen zonder voorstellingen overgeslagen worden.
- Uitverkocht in maand, strook en legenda: doorgestreept met lichte tint, geen schuine streepjes meer.
- Hele maand/Alleen komende dagen: kleine pil met chevron.
- Telefoon: de slider (.vtabs) staat boven de agenda: render() verplaatst hem naar `main` (order:-2); op pc blijft hij in #list. Zoek hem daarom altijd met document.querySelector('.vtabs'); alleen slide() kijkt in #list (dan schuift hij niet mee).
- setMode op de telefoon zet alles in één keer (geen correcties in latere frames, die gaven zwart tijdens de slide): naar Voorstellingen → slider bovenaan, agenda eronder; naar Films met film → agenda (in de film) onder de slider; zonder film → onthouden rij, anders niet lager dan de slider.
- Film inklappen: alleen scrollen als de titel boven beeld was; anders blijft de titel op dezelfde plek op het scherm (d._al = schermpositie).
- Filters-teller (knop en zwevend bolletje) telt dag, film en zoekterm mee; het filterblad toont ze bovenaan als chips (.fcur, data-fx).
- #list min-height = --lmin (lmin(): net genoeg dat de footer buiten beeld is op de thuispositie homeY(): telefoon = slider bovenaan, pc = 0). Was 100dvh+24: dat gaf een grote zwarte vlakte onder een korte lijst (Fjord/Behemoth gekozen, naar beneden gescrold) — dat was het "zwarte scherm".
- Gekozen dag (concept A): gevuld met --acc, in strook en maand; "Gekozen:" uit de legenda (staat al in de filters). Vandaag-ring blijft voorlopig.
- Swipen kan vanaf heel main (ook agenda en slider), niet vanaf de dagstrook (die scrolt zelf) en niet in het Nieuw-scherm.
- Telefoon: geen agenda bij Films (body[data-view=films] verbergt #side); place() zet #cal altijd in #side.
- render() zet de bovenste zichtbare rij terug op dezelfde schermplek (keepRow) — structurele fix voor verspringen na een rebuild; een expliciete scroll daarna wint. Hartje herbouwt de lijst niet meer (behalve in Mijn lijst).
- settle() doet niets als de lijst niet zichtbaar is (Tickets e.d.); dat brak het scrollen naar boven ("blauw blok").
- Inklappen: scroll loopt synchroon met de fold (zelfde easing via getComputedTiming().progress); daarna geen sprongetje door de wegvallende kaartmarge.
- Nieuw/Let op/tickets → film: open film direct onder de slider (goFilm).
- Dagstrook: elke dag vanaf vandaag (max 60, met film t/m zijn laatste dag); dagen zonder voorstellingen grijs. Geen stippel-gaten meer.
- Nieuw-scherm: geen slider; swipen wisselt Alles/Films/Tijden/Reeksen; body[data-screen=nieuw] touch-action pan-y (anders browser-terug bij swipe naar rechts).
- Worker: nieuwe films komen uit data.news (laatste 2 dagen) en worden per bezoeker in u.sent ("nf|titel") onthouden; een door ntfy geweigerd bericht wordt het volgende uur opnieuw geprobeerd. Test: /tmp/nf.mjs.
- Vandaag: blauwe ring (--acc) om het vakje, vulling blijft zoals de dag anders zou zijn (filmdag gevuld). Gekozen dag = vol blauw. --today wordt niet meer gebruikt.
- Grote agenda openklappen (telefoon): scrolt de maand direct onder de slider.
- Worker: sendNew() (nieuwe films) draait elk uur én bij "Controleer nu"; /check geeft er regels voor terug (verstuurd / mislukt + reden / eerder verstuurd / off = staat uit bij Meldingen). Site toont "staat uit".
- Hartje: werkt het icoon/label bij in plaats van de lijst te herbouwen (alleen aria-pressed bijwerken liet het hartje dood lijken). Zwevend klein #fabx-bubbeltje wist alle filters (dag, film, zoekterm, filters), zichtbaar zodra er iets filtert.
- Uitverkocht in agenda (strook, maand, legenda): grijs, doorgestreept, grijze streepjes (--csold); ook als het de laatste voorstelling is.
- Let op: knoppen hebben data-letop (tkey) → goLetOp(): naar Voorstellingen, Mijn lijst blijft aan, filters/dag/film/zoekterm uit, de voorstelling op ~1/3 van het scherm met flash.
- Mijn lijst: vanaf de agenda (scherm agenda/mine/filters) blijft de huidige weergave (Voorstellingen blijft Voorstellingen); vanaf een ander scherm (Tickets, Meldingen, Vrienden, Nieuw) gaat hij naar Films. mineFrom = scherm op het moment van de tabtik.
- Fix: addEventListener('resize', lmin) stond per ongeluk achter een commentaar.
- Scrollen dynamisch: één zichtbaar gebied (viewTop() = onder de sticky slider, viewBottom() = boven de tabbalk, gemeten) met één GAP=8. reveal(el,jump) scrolt zo weinig mogelijk: bovenkant niet onder de slider, zoveel mogelijk boven de tabbalk. Gebruikt voor maand openklappen, Let op, film tonen. settle() en homeY() gebruiken dezelfde maten.
- Agenda volgt in Voorstellingen dezelfde per-voorstelling-filters als de lijst (showsOf(...,false)); voorheen telden show-filters als Uitverkocht niet mee in de agenda.
- Telefoon: zwevende filterbubbels altijd zichtbaar op de agenda.
- Meldingen nieuwe films/reeksen openen ?tab=nieuw&soort=film|reeks (start() opent Nieuw op dat soort).
- Nieuw: items van vóór dit bezoek (n.at <= newsOld, gezet bij openen van de Nieuw-tab) zonder icoon en niet vet; alleen wat sindsdien binnenkwam valt op.


## Wisselen tussen Voorstellingen en Films (dec 2026, structureel)
- Eén regel voor waar een weergave opent, telefoon en pc (`setMode`): Voorstellingen met gekozen film → `homeY()` (telefoon: slider bovenaan + agenda; pc: bovenkant lijst). Anders terug naar de rij waar je die weergave verliet (`vpos[view]` = `anchorRow()`: eerste zichtbare rij, schermpositie, gekozen film), zolang dezelfde film (of geen) gekozen is. Films met een sindsdien gekozen film → die film onder de slider. Niets om naar terug te gaan → niet lager dan `homeY()`. Alles in één keer, daarna `settle()` (footer niet in beeld). Titel aantikken in Voorstellingen bewaart `vpos.shows` net zo; `back` onthoudt alleen de film.
- `rowAt()`/`toRow()` zijn ook wat `render()` gebruikt om na elke herbouw de bekeken rij op dezelfde schermplek te houden.
- Swipen beweegt de pagina niet: alleen het blauwe bolletje van de slider volgt je vinger (`slide()` zet `--drag` op `.vtabs`, `translate` op `::before`). Bij loslaten direct `setMode`, daarna een 1px scroll-duw voor een volledige repaint. Het meeschuiven van de hele (heel hoge) lijst gaf op Android onbeschilderde zwarte vlakken en verschoven balken. Swipen vanaf heel `main`, niet vanaf de dagstrook, niet vanaf de tabbalk.
- Alleen `filmFilter()` gebruikt nog een view transition (`vtStart()`: na 650 ms afgebroken, tik breekt af, daarna 1px scroll-duw voor repaint).
- Geen `content-visibility` op `.dayblk`: alle hoogtes zijn echt.
- `#list` min-height = `--lmin` (`lmin()`): net genoeg dat de footer buiten beeld is op `homeY()`.
- Fuzzer /tmp/fuzz.py controleert na elke swipe: geen leeg scherm, geen footer in beeld, Voorstellingen-met-film met de slider bovenaan, en terug op de onthouden rij (±3px, behalve als de footer-regel of het einde van de pagina dat verhindert).
- Nieuw: het scraper-nieuws houdt nieuwe films en reeksen hun volle 14 dagen; alleen "tijden" wordt afgekapt (60 nieuwste). Vroeger was het totaal 40, waardoor een golf nieuwe tijden de films eruit duwde.
- Telefoon: keuzes in het filterblad worden pas toegepast bij sluiten ("Toon …"): render() bouwt de lijst niet zolang het blad open is, alleen het blad, de telling en de knoppen. Pc blijft live.
- Nieuw: al geziene items grijs icoon en normale tekst, nieuwe gekleurd icoon en vet.
- Tickets: ✓ (als geboekt markeren) en ✕ op een geboekte vragen eerst bevestiging (`conf` {k,a}, inline `.ask.cf` onder de regel: Ja / Annuleer). De ✓ in "Gelukt?" bevestigt al zelf.
- Let op: rustiger: dunne rand, geen rode zijbalk of achtergrond, kop met bel-icoon + teller-bolletje, kleinere regels; overschrijft de stijl van open filmkaarten (`#list details.alerts[open]`).
- Zwevende chips: tekst afgekapt met … (`.fct`), ✕ altijd zichtbaar; de rij loopt nooit onder de pijl-omhoog (#fab right) en scrolt zijwaarts als er te veel staan.
- Telefoon: maandagenda-vakjes 36px hoog i.p.v. vierkant.
- Laatste voorstelling = terracotta (`--fin`, `--cfn`, `--cfnt`): label, tijdvakje, dag in de agenda, Let op-bel/teller en de stip op Mijn lijst. Hartjes blijven rood (`--hot`).
- Regisseur: naam met stippellijn eronder (alleen onder de naam), geen ↗. Filmlinks: twee even brede knoppen "Filmpagina op Forum" en "Op Letterboxd" met een extern-icoon (`EXT`), naast elkaar als het past, anders onder elkaar.
- Zoekbalk is leeg na herladen (autocomplete=off, waarde leeg bij start, en bij terugkomen uit de cache).
- Telefoon, hele maand: knop 'Alleen komende dagen' onder de maand naast de legenda (.cfoot); legenda alleen nog 'vandaag' (uitleg staat in de hulptekst); kop compacter (36px knoppen, 21px titel). Maand ~317px hoog i.p.v. ~380.
- Nieuw: het getal bij 'Nieuw op de agenda' telt alleen wat nieuw is sinds je vorige bezoek (zelfde als de vetgedrukte items); het bolletje op de tabbalk telde dat al.
- Filmlinks: kleiner (36px, 13px tekst), altijd naast elkaar: 'Filmpagina op Forum' en 'Letterboxd'; op heel smalle telefoons kleiner en zonder icoon, desnoods afgekapt met …
- Tabbalk (ontwerp A): neutrale iconen, gekozen tab met zachte blauwe pil en vet blauw label; tellers op het icoon: blauw gewoon, terracotta (.alert) bij Mijn lijst als er iets bij Let op staat, geel (.todo) bij Tickets met het aantal nog te boeken (anders het aantal geboekt). Losse stipjes zijn weg; pc-kop gebruikt dezelfde kleuren.
- Ballon: twee regels: tijd (+eindtijd) met labels erachter (die zakken onder de tijd als ze niet passen); daaronder zaal + vrienden links, ticket en plus rechts. Mijn lijst → Tickets/Vrienden/Nieuw: de lijst wordt pas na het openen van het paneel herbouwd (flitste eerst).
- Ballon (definitief): één regel met tijd–eindtijd, zaal, labels, vrienden, ticket en plus; passen de labels niet, dan krijgt de ballon .two en staan alleen de labels op een eigen regel eronder (aim() meet dat).
- Pc: Nieuw-blok telt als gezien zodra het open in beeld staat (bij laden of openklappen): seeNews() bewaart nieuwgezien in localStorage (per apparaat). Vet blijft voor dit bezoek, bij het volgende bezoek gelezen.
- Hulptekst: openingsregel (onofficieel, geen account, alles op je eigen apparaat), uitleg Nieuw en Let op + kleuren van de tellers. NTFY_TOKEN staat sinds 7 dec 22:49 UTC op de worker.
- Telefoon: filters (#fwrap, met Dag/Film/Zoek-chips) staan niet meer in de blauwe kop maar op de donkere pagina, direct boven de lijst: slider, agenda, filters, lijst (main-volgorde -2/-1/0/1). Stijl gedeeld met pc via :is(.lcol,.fdark).
- Tabbalk: de getikte tab licht direct op; het werk (tabGo) volgt een frame later, zodat de tik niet traag voelt.
- Versheid: "volgende om 08:00" (het ophalen start precies op het hele uur; de tooltip zegt dat het een paar minuten later online staat).
- Zwevende bubbels weer alleen als de filters (#fwrap) uit beeld zijn. Telefoon: Dag- en Film-chips verborgen (daybar en bubbels); resetten via ✕-bubbel of Wis alles.
- Ticket aantikken → voorstelling op ~1/4 van het zichtbare deel. Daarvoor mag de lijst op de telefoon altijd zo hoog zijn dat elke rij onder de slider kan komen (lmin).
- Agenda-tab scrolt naar homeY() (slider bovenaan), andere tabs naar boven.
- Film kiezen in Voorstellingen: geen view transition meer. De zichtbare rijen schuiven uit (150 ms), de lijst wordt herbouwd (getikte rij blijft op zijn plek), de nieuwe zichtbare rijen schuiven gestaffeld in. Alleen losse rijen bewegen. vtStart en alle view-transition-CSS zijn weg.
- Lager: filterknoppen 34px, chips 32px; zwevende bubbels 42px, chips 32px, ✕ 30px, pijl omhoog 42px.
- Mijn lijst-tab scrolt ook naar homeY() (slider bovenaan).
- Telefoon: geen introtekst in de kop (header .lede verborgen; staat in de hulp). Dag- en Film-chips weer zichtbaar, net als op pc.
- Maand: geen blauwe stipjes meer onder dagen met voorstellingen.
- Telefoon, kop: kleinere titel, zoekbalk (40px) met rechts de tellers onder elkaar (setCount(a,b): twee spans met een " · " die op de telefoon verborgen is; textContent houdt de punt, zodat "Toon …" blijft werken). Iets minder ruimte tussen kop, slider, agenda en filters (main gap 12px). Eerste voorstelling ~90px hoger.
- Zwevende rij onderin toont alleen nog de zoekterm-chip; dag en film staan alleen bovenaan.
- Telefoon: zoekbalk 36px, 16px onder de titel, geen focusrand.

## Vrienden willen ook (dec 2026)
- Worker: pref `shareList` (in BOOL); `/friends` geeft per vriend `films` (max 500) alleen als die vriend shareList aan heeft.
- Site: `fwant` (titel → vrienden), `wants(t)`. Gestippeld bolletje (`.fdots.w`) naast de gevulde (geboekt), alleen vrienden die niet al geboekt hebben. Statusfilter "Vrienden willen" (in DYN). Schakelaar in het Vrienden-paneel bij "Jij".
- Filtergroep Status staat altijd bovenaan (sort na GROUPS-opbouw).
- Zoekbalk mobiel: placeholder 12px (11px ≤370px), zodat de hele zin past op 360px.
- Filtermenu (dec 2026): kleuren via tokens (--bg/--ink/--mut/--acc/--edge/--xr), dus ook dark mode. Telefoon: zwevende kaart (10px marge, radius 16) boven de taakbalk; bottom/max-height gemeten met viewBottom() bij het tekenen. De gedimde pagina is #fsheet::before (fixed, z-index -1); een tik daarop (target === #fsheet) sluit en past toe.
- Vrienden willen per voorstelling: worker geeft bij shareList ook `want` (toekomstige, nog niet geboekte sel-items). Site: `fwshow` (tkey → vrienden), `wantsShow(x)`; voorstellingenrij en show-filter gebruiken die, filmkaart gebruikt `wants(title)` (lijst + films met een te boeken voorstelling).
- Letter in vriendenbolletje: `<i><b>L</b></i>`, b met text-box:trim-both cap alphabetic (gecentreerd op de kapitaalhoogte, onafhankelijk van het lettertype). Wil-ook-bolletje: zachte vulling (fc 9% met --bg, dekkend), geen ring.
- Zoekbalk telefoon: placeholder clamp(11px, 4.5vw - 3.8px, 14px) (meegeschaald met de beschikbare breedte, gemeten met echte Barlow: past van 360 t/m 412px) en padding 4px boven / 8px onder zolang de placeholder zichtbaar is, zodat de kleinere letter verticaal in het midden staat (gemeten op inkt).
- Scrape-workflow: pull+push in een retry-lus (5x), want een eigen push tussen pull en push liet de run falen (cannot lock ref).
- Vriendenbolletjes op telefoon/smal: geboekt en wil-ook in één verticale stapel (.frc column, .fdots+.fdots -4px); geboekt staat eerst in de DOM en ligt dus onder.
- Wil-ook ook in de agenda (cfr: dwant, max 3 samen, geboekt eerst) en in tijdsblokjes/ballonnetje (cfd(x,max)): horizontaal overlappend.
- Maandagenda: vriendenbolletjes (.grid .cfr) over de hoek (top/right 0, translate 25% -50%), vrij van het dagcijfer. .cfd is inline-flex, zodat de bolletjes in een tijdsblokje precies in het midden staan.
- Vriendenbolletjes stijl 2 (dec 2026): geboekt = 22% vulling + doorgetrokken rand (fc 60%); wil-ook = 6% vulling, gestippelde rand fc 40%, letter fc 75%.
- Dag-, Film- en Zoek-chip zonder label vooraan in #factive (onder de Filters-knop en Wis alles); #daybar bestaat niet meer. Klikken via $(chips): #dayx, #selx, #qchip.
- `back` verwijderd: titel-tik in Voorstellingen → Films → terugswipen houdt nu de film die in Films open is als filter (eerder zette `back` de oude keuze terug, vaak geen).
- Vriendenlijst: tweede regel "Interesse: N voorstellingen, N films" (want + films, alleen bij Deel mijn lijst).
- Kopje "Nog boeken" heet nu "Wil gaan" (overal in teksten, ook de vriendenregel "Wil gaan: …" en filter "Vrienden willen gaan").
- Agenda's bij een gekozen film: dag groen (.bk) als je daar zelf geboekt hebt (gaat voor uitverkocht/laatste), groen gestippelde omlijning (.wg) als er een voorstelling op Wil gaan staat; legenda toont Geboekt / Wil gaan.
- Vrienden → 'Bij de films': prefs frGo / frWant (standaard aan, PDEF + worker DEF/BOOL, dus mee met je account). Uit: setFriends bouwt fmap resp. fwant/fwshow niet; hasfr volgt fmap/fwshow.
- Ticketherinnering: prefs.remind is "off" of een kommalijst (volgorde morning,120,60,30). Worker stuurt per optie één keer (sent-sleutel `rem<optie>|…`; oude `rem|…` dempt alles), en één bericht als er meerdere tegelijk vallen. Site: chips togglen, de laatste blijft staan.
- Tandwiel (Meldingen) op telefoon scrolt naar boven: de pagina krimpt tot het paneel, anders bleef je onderaan hangen.
- Vriend weghalen: bevestiging in de lijst zelf (unf = fid, .ask cf zoals bij Tickets) in plaats van confirm(); reveal() haalt hem boven de taakbalk.
- Filtermenu open (telefoon): drawChips laat #chips op de pagina ongemoeid. Een nieuwe chiprij eronder maakte de pagina 42px hoger en schoof scrollY mee (scroll anchoring); op Android schoof daardoor de taakbalk omhoog. Sluiten tekent de chips opnieuw.
- Zwevende knoppen: filter/sorteer en omhoog 48px (icoon 24), wis-alles-bolletje 36px, zoekchip 36px hoog.
- Vriendkleur: vast per vriend, in je account (u.fcol, fid → index; PUT /list fcol, GET geeft fcol) en lokaal ('fcol'). Bij pull wint de server; een nieuwe vriend krijgt de minst gebruikte kleur en dat gaat met sync() terug. Eerste keer in fid-volgorde (= de oude kleuren).
- Zwevende knoppen: alleen filterknop (getal = alle filters incl. dag, film en zoekterm), wis-alles en sorteren. Geen bolletjes met dag, film of zoekterm meer onderaan (#fabd weg); die staan bovenaan.
- PC-filtermenu's (.fmenu, #sortmenu) via tokens (--bg/--ink/--edge/--tint/--mut): ook donker, was wit met witte tekst.
- Melding "Nieuwe film van een regisseur uit je lijst" (newByDirector) verwijderd uit site en worker (dirOf/dirs weg). Weekoverzicht (ma 08:15, cron :15) en stil 23–08 (ntfy priority 2) gecontroleerd met /tmp/nt.mjs.
- Nieuw, soort "weg" (dec 2026): scraper bewaart in seen.json `live` (films/reeksen van de vorige run) en `gone` ("film|T"/"reeks|N" → tijd). Weg = vorige run wel, nu niet; verdwijnt meer dan de helft (min. 5) tegelijk, dan telt het als mislukte scrape en wordt niets weg. Komt een titel terug, dan is hij niet meer weg (en niet nieuw). Site: tab "Weg", terracotta min-icoon, niet klikbaar.
