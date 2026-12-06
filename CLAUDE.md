# Forum films: notities voor Claude

Persoonlijk overzicht van de filmagenda van Forum Groningen (forum.nl). Live op https://l-dot.github.io/forum-films/.

## Over de gebruiker
- Spreekt Nederlands: antwoord in het Nederlands. Werkt vaak vanaf de telefoon, dus houd antwoorden kort en zorg dat de site goed werkt op een smal scherm.
- Wensen tot nu toe: lijst in één verhoogd paneel (`--bg`) op een donkerdere pagina (`--page`), kalender ook als paneel. Forum's eigen afbeelding gaat voor de Letterboxd-poster; op desktop breed (max 1600px). sitenaam "Forum Filmagenda +" (de + in lichtblauw, `h1 .plus`), standaard sorteren op A–Z (tabblad Films), "Laatste kaarten" in rood (premièrelabel blijft blauw). films op alfabet, uitklapbaar met alle voorstellingen, maandkalender rechts (op mobiel in de opengeklapte film) die de speeldagen markeert. Blauwe kleuren, geen rood. Kinderfilms staan gewoon in de lijst (niet wegfilteren), maar krijgen geen eigen filterknop. Filterknoppen werken samen als EN (elke filter maakt de lijst kleiner). Geen dropdown voor het aantal voorstellingen.

## Opbouw
- `index.html`: de hele site (HTML, CSS en JS in één bestand), leest `films.json`. Geen build-stap, geen framework.
- `scrape.py`: haalt de agenda op (`/nl/agenda?categorie=film&p=N`) en per film één keer de filmpagina plus Letterboxd. Schrijft `films.json`.
- `info.json`: cache met filminfo per pad, zodat een nachtelijke run alleen nieuwe films ophaalt. Verwijder het bestand om alles opnieuw op te halen (duurt ~9 min).
- `debug/`: ruwe HTML van agendapagina 1 en een filmpagina, opgeslagen door de scraper. Gebruik deze bestanden als Forum de opmaak verandert.
- `worker/worker.js` + `wrangler.toml` + `.github/workflows/worker.yml`: Cloudflare Worker (KV `forum-films-lists`) voor Mijn lijst-sync, ntfy-meldingen en de uitverkocht-tracker. Deploy via de workflow met secrets `CLOUDFLARE_API_TOKEN` en `CLOUDFLARE_ACCOUNT_ID`; de workflow maakt de KV-opslag aan als die er niet is en schrijft het Worker-adres naar `api.json` (de site toont het 🔔-paneel alleen als `api.json` bestaat).
- LET OP: GitHub's eigen `schedule` voor scrape.yml heeft nooit gevuurd (0 schedule-runs tot 5 dec). Daarom start de Worker de scraper: cron `0 4,10,16,22 * * *` → `startScrape()` → workflow_dispatch via de GitHub-API met Worker-secret `GH_TOKEN` (komt uit GitHub-secret `GH_DISPATCH_TOKEN`, fine-grained token op deze repo met Actions: read and write; worker.yml zet hem). De GitHub-schedule blijft als reserve staan.
- `.github/workflows/scrape.yml`: draait 4x per dag op hele uren (04, 10, 16, 22 UTC; `REFRESH_UTC` in index.html toont dit op de site), bij elke push naar main, en handmatig. Doet zelftest, scrape, commit van de data, en deploy naar GitHub Pages (Source: GitHub Actions).

## Datavorm (`films.json`)
`{updated, shows:[{d:"DD-MM-YYYY", t:"HH:MM" of "", e:"HH:MM" (eindtijd), pre, title, tag, st, tk, path, zaal}], series:[{name, kind:"retro"|"reeks", url, paths}], specials:[path], info:{path:{url, desc, img, poster (staande poster van de filmpagina, `.poster-img img`), dir, year, min, land, lb:{url, rating, poster}}}}`
- `tag` = alle labels achter elkaar ("Film Drama Special, English subtitles"); de site haalt Special, Laatste voorstelling, Laatste kaarten enz. hier met regex uit.
- `st` = "Tickets" of "Uitverkocht"; `tk` = directe bestellink op tickets.forum.nl (ontbreekt bij uitverkocht).
- `t:""` + `pre` (bijv. "Première") = agenda-item zonder speeltijd. De site toont zo'n film met label "Première do 17 dec" en "nog geen tijden"; zo'n item verdwijnt aan het eind van die dag.
- Films worden op `title` gegroepeerd; info hoort bij het pad van de eerste voorstelling.

## Forum-opmaak (stand december 2026)
- Agenda: één `.ticket-row` per voorstelling, met `a.link-event[href]` (bevat `?date=`), `.title`, `.tag-wrapper > *` (labels), `.time`, en `.btn-ticket` (`data-href` = ticketlink; class `btn-sold-out` = uitverkocht).
- Reeksenpagina (`/nl/film/filmseries-specials`, `parse_series()`): h2.content-title-secties "Filmspecials" en "Filmseries" met h3-kaarten in een link; retrospectieven zijn h2.title-blokken met een "Naar films"-knop. Bij elke reeks/retro haalt `load_series()` de landingspagina op en verzamelt de /nl/agenda/-links (= de films). Linkt een reeks direct naar een agendapagina, dan is dat pad het lid.
- Zalen: de filmpagina (zonder ?date) heeft een agendablok `.calendar-day` (h5.date-title "Dinsdag 8 december") met `.ticket-row[data-location]` per voorstelling. `add_halls()` haalt een filmpagina alleen op als een voorstelling nog geen zaal heeft; cache in `halls.json` (sleutel "8-12 18:45").
- Filmpagina: intro in `.text.intro`, credits als `.credits-inside` met `.title`/`.content` (Regie, Jaar, Duur, Land), afbeelding in `og:image`, canonical link.
- Sommige paden hebben `film/` ervoor, andere niet; gebruik altijd het pad uit de agenda.
- Forum geeft HTTP 429 bij snel achter elkaar ophalen: `get()` wacht 1,5 s per verzoek en wacht langer bij 429. Houd dat zo.

## Letterboxd
Geen API. `letterboxd()` probeert per film een reeks kandidaattitels (`candidates()`): eerst de film uit de labels ("Film: X" bij reeksavonden, of "... / X"), dan de opgeschoonde titel (voorvoegsels als Classics:/Premièrefeest weg, "- 50th Anniversary", "[Double Bill]", "(NL)" weg), dan het stuk na de laatste dubbele punt. Per kandidaat eerst Wikidata (zoekt Nederlandse en Engelse titels en kent het Letterboxd-ID, P6127, dus vertaalde titels werken), daarna gegokte slugs. Jaar mag een jaar afwijken (`near()`). Een kandidaat telt alleen als de regisseur (Letterboxd `twitter:data1`) overeenkomt met Forum's Regie (`same_director()`), anders pakt hij snel een andere film met dezelfde titel (er bestaat een obscure `rocky-1976`). Score uit `twitter:data2`, poster uit JSON-LD. Werkt vanaf GitHub Actions (niet vanuit de sandbox van Claude).
- Missers worden één keer per matcherversie opnieuw geprobeerd: verhoog `LBV` in `scrape.py` na een verbetering (`LBV_ALL` verhogen controleert ook bestaande matches opnieuw). Wikidata wordt eerst in het Nederlands, dan in het Engels doorzocht; "Titel: Part One" probeert ook "Titel". Gevonden matches worden niet opnieuw opgezocht; verwijder `lb` uit `info.json` om een foute match te herstellen.

## Filters op de site
- Filterrijen nu: Soort, Reeks, Zaal, Status (incl. Première = films met een komende premièredatum). Zaal-filter werkt per voorstelling en combineert met de dagfilter.
- Reeks-filters komen volledig van Forum's reeksenpagina (naam tot de eerste ": "), dus nieuwe reeksen verschijnen en oude verdwijnen vanzelf. Lid = pad staat op de reekspagina, of (bij een reeks) de titel begint met de reeksnaam. "Grownup movies, baby friendly" wordt bewust verborgen. Reeksen die Forum niet op de reeksenpagina zet staan in `EXTRA_REEKSEN` in index.html (nu: Framed, IDFA, IFFR), gematcht op titel + labels. "Special" = Forum's specials-lijst of het label Special.
- Uitklappen: `.body` met fade/slide en `::details-content`-hoogteovergang (interpolate-size, waar ondersteund); na een klik op een film scrollt de pagina alleen als de titel boven het scherm is verdwenen of in de onderste ~220 px staat (dan naar een derde van boven); anders blijft de pagina staan (alleen bij een echte klik, niet bij hertekenen).
- Filmrij (compact): jaartal grijs en kleiner naast de titel, speelduur ("1u 37m", onder het uur "40 min") in de regel eronder na het genre. poster links | bij dagfilter de tijden (start groot, eind klein en iets omhoog) | titel met genre/data/score eronder | labels rechts, verticaal gecentreerd | aantal | hartje voor Mijn lijst. Op mobiel gaan de labels onder de titel.
- "Mijn lijst": ♡/♥ per film, opgeslagen in localStorage (`mijnlijst`, filmtitels) dus per bezoeker en per apparaat; knop "★ Mijn lijst" filtert erop. Bovenaan de lijst een "Let op"-blok voor films op je lijst met een laatste voorstelling of laatste kaarten.
- Voorstellingen waarvan de begintijd voorbij is, verbergt de site zelf (klok van de bezoeker), dus de lijst klopt ook tussen scrapes door.
- Het dagprogramma onder de kalender is weg (dubbelde met de lijst). Daarvoor in de plaats: blok "Nieuw op de agenda" (`#news`, `drawNews()`, inklapbaar; open op pc, dicht op mobiel) met soort-knopjes Alles/Films/Tijden/Reeksen. Klik op film/tijden = `goFilm(titel)`, klik op reeks = Reeks-filter. Data: `news` in films.json uit `update_news()` in scrape.py; `seen.json` bewaart per film, voorstelling (pad|datum|tijd) en reeks de eerste-gezien-tijd (UTC ISO). De eerste run legt alleen een nulmeting vast (lege stempel). Venster 14 dagen, max 40 items. Zoekveld heeft een eigen ×-knop.
- Mobiel: kalender in de zijbalk is standaard een strook met komende speeldagen (`#strip`, `drawStrip()`), knop "Hele maand" klapt de maand uit (`cal.full`, localStorage `calfull`). Met een film open staat de volledige maand in de film (`place()`; kalender gaat terug met `side.prepend`).
- Mijn lijst is een weergave: aanzetten = tabblad Films, dagfilter uit, kop "♥ Mijn lijst (n) … Alle films" (in Voorstellingen een balk `mlBar()`), en de pagina scrollt zodat die kop net onder de schuif staat (`#list` heeft op mobiel min-height zodat dat kan). Hartje gevuld zolang Mijn lijst aan staat (`hrt()`).
- Mobiel: Let op staat alleen in Mijn lijst (onder de kop; ook op pc staat Let op daar als Mijn lijst aan is), met een rood stipje op het hartje in de balk als er iets is (`alertItems()`). Nieuw op de agenda is een eigen knop "Nieuw" in de onderste balk met teller (`newsItems()`); die toont het blok (`body.shownews`). Balk: Agenda, Nieuw, Mijn lijst, Selectie, Meldingen. Nieuw, Selectie en Meldingen zijn op mobiel een eigen scherm (`body[data-screen]`, gezet in `hdrBtns()`): kop-bediening en lijst verborgen; Agenda brengt de lijst terug. Mijn lijst-knop toont teller én rood stipje (Let op). Bel gevuld en geel als Meldingen open is of je een voorstelling volgt (`BELLF`).
- Meldingenpaneel noemt de films van Mijn lijst niet meer, alleen welke meldingen je ervoor krijgt.
- Datumstrook: een dag waarop alles uitverkocht is, is grijs gestreept (`.strip .sold`).
- Selectie-paneel heeft dezelfde witte kaart als Meldingen (`:is(#npanel,#spanel)`). Mobiele balk: actieve knop krijgt een getinte pil achter het icoon.
- Met een film open blijven alle speeldagen klikbaar (puntje = andere films); kies je een dag waarop de geopende film niet draait, dan klapt die film dicht. Knop ↑ rechtsonder (na 500 px scrollen) brengt je terug naar boven; de kop is bewust niet vastgezet (te hoog op mobiel).
- Voorstellingen: elke dag is een eigen paneel (`.dayblk`) met de datum groot en wit erboven (geen gekleurde balk; die leek op een geselecteerde film) ( #list krijgt dan class `days` zonder eigen paneel). Telkolom in Films heeft vaste breedte (4.6em) zodat de labelkolom ook bij "nog geen tijden" uitlijnt.
- Tabbladen "Voorstellingen | Films" als grote schuif bovenaan de lijst, onder het Let op-blok (`tabs()`, `mode`; schuif animeert via `tabFrom` + `slideTabs()` omdat de tabs bij elke render opnieuw getekend worden; standaard Voorstellingen, net als Forum). Voorstellingen = één regel per voorstelling, per dag gegroepeerd, altijd op tijd gesorteerd (sorteerknoppen verborgen). Filters: Soort/Reeks/Letterboxd via de film (`FN`), Zaal en Status per voorstelling (`SFN`, derde element in de GROUPS-items); `passS()`/`showsOf()`. Klik op een titel = naar Films met die film open. Knoppen/labels per voorstelling: `selBtn`, `calBtn`, `trkBtn`, `labels`, `tktLink` (en `bits(x)` voor de filmweergave). Voorstellingsregel (rustig: titel en starttijd wit, zaal grijs, dagkop als band met blauwe streep links) is een grid: tijd | poster | titel | zaal + labels (midden) | Tickets | + | kalender | hartje.
- Filterbediening: op pc staat de filterbalk (dropdowns + dagknop + actieve chips, `#fwrap`) boven de lijst in `.lcol`, niet in de blauwe kop (`placeF()`). Op mobiel staat in de kop één knop "Filters (n)" + actieve chips; die opent een eigen scherm `#fsheet` (`showFilters`, `body[data-view=filters]`) met alle groepen als afvinklijst en, in Films, Sorteren; "Toon …" sluit het. De sorteerbalk `.seg` is op mobiel verborgen. Eén klikhandler `chipClick` voor balk en scherm.
- Filters: 1× tikken = alleen dit (`on`), 2× = alles behalve dit (`neg`, label "niet …"), 3× = uit. Binnen Zaal en Reeks combineren keuzes met OF (`OR`), andere groepen met EN.
- Scheiding: tabblad Films toont in de filmregel alleen filmeigenschappen (jaar, genre, duur, score; geen zaal; in de uitgeklapte voorstellingslijst wel zaal + grijze eindtijd, datum alleen op de eerste regel van een dag met een lichtere lijn ertussen; Zaal-filter verborgen en genegeerd via `filmKey`), tabblad Voorstellingen alleen voorstellingseigenschappen (tijd, zaal, labels; geen jaar/genre/duur/score).
- De schuif plakt bovenaan tijdens het scrollen (sticky). Wisselen van tab houdt hem op dezelfde plek (scrollBy na render).
- Sorteren scrolt naar het begin van de lijst. Op mobiel scrolt een gekozen dag naar de zijbalk (strook blijft in beeld), op pc naar de lijst.
- Kalenderdag kiezen gebruikt `softRender()`: past het paneel direct aan, behalve als er naar boven gescrold moet worden; dan wordt de oude hoogte alleen vastgehouden tot `scrollend` (geen harde sprong als de lijst korter wordt).
- Alle automatische scrolls lopen via `reveal(el)`: alleen als het element boven beeld/onder de schuif of onderaan het scherm staat, en altijd soepel (`SMOOTH()`, respecteert reduced motion).
- Let op-blok is inklapbaar (`<details class="alerts">`; zoek de open film daarom altijd met `details[name=film][open]`), stand onthouden in localStorage `letop`.
- Deeplink `?film=<titel>` opent de site in tabblad Films met die film open; de Worker gebruikt dit als klik-link bij "Speeltijden bekend" en bij één nieuwe film.
- Geselecteerde film (`sel`) wordt in Voorstellingen en in het dagprogramma gemarkeerd (`.hl`); in Voorstellingen selecteer je een film door op een regel te tikken (niet op knoppen/links), de titel blijft naar Films springen. Labels staan in vaste kolommen: zaal 8.6em breed, labels erachter; in Films een labelkolom van vaste breedte.
- Klik in het Let op-blok wist alle filters, zoekterm en dag, en opent die film in het tabblad Films.
- Tijden links van de titel in het tabblad Films staan uit (`FILM_DAY_TIMES=false`), op verzoek bewaard.
- Kalender: vandaag = eigen kleur paars (`--today`; groen paste niet), paarse ring + streepje (maand) en paarse rand + "vandaag" (strook); gekozen dag = wit vlak met blauwe ring; legenda noemt de gekozen dag.
- Tickets/Info is een blauw icoon (`tktLink`: ticket, of i-cirkel bij uitverkocht/zonder tijd) in een 30px-kolom naast + en 📅 (pc); op mobiel in Voorstellingen rechts op de tweede regel. Gemarkeerde voorstelling = zelfde getinte achtergrond als een open film (`.srow.hl`, geen streep). Zaalnaam overal 15px/500.
- Een in Voorstellingen gemarkeerde film (`sel`) staat als chip "Gemarkeerd: titel ✕" in `#daybar`.
- Sorteren op mobiel: eigen knop naast Filters (`[data-sortmenu]`, menu `#sortmenu`, `sortMenu()`), niet in het filterscherm. Zwevende knoppen `#fab` (filter + sorteren, linksonder) verschijnen zodra de filterbediening uit beeld is (`fabs()`); filterknop opent op mobiel het filterscherm, op pc scrolt hij naar de filterbalk.
- LET OP: body-attribuut heet `data-screen` (niet data-view): `[data-view]` is van de tabknoppen; een klik-handler met `closest('[data-view]')` matchte eerst de body.
- Kalendermarkeringen negeren de dagfilter zelf, zodat je na een dag direct een andere dag kunt kiezen. Letterboxd-sterren zijn geel (`.str`).
- Tik op een kalenderdag = dagfilter (`day`, telt mee in `pass()`); de lijst toont dan per film de tijden van die dag. Op mobiel staat de kalender boven de lijst.
- Bewust weggelaten: filter "max. 3×" (gold voor bijna alles) en de reeks "Grownup movies, baby friendly". Letterboxd-filter is ★4+.
- Filterrijen: Soort (Classics, Docs, Special, Letterboxd ★4+), Thema (= `THEMES` + automatische reeksen, bewust samengevoegd) en Status. Filters staan in één balk met uitklapmenu's per groep (`openG`; sluit bij klik erbuiten of Escape), met de actieve filters als ✕-labels eronder (`#factive`); de dagknop staat er los boven. Bijwerktijd staat rechtsboven in de kop (`#upd`). Sorteren: A–Z, eerstvolgende voorstelling (bij een dagfilter: eerste tijd op die dag) of Letterboxd-score; nog een keer op de actieve knop draait de volgorde om (films zonder score blijven onderaan). 
- "Nog tickets" als filter is afgewezen: bijna alles heeft nog tickets.

## Kopknoppen en mobiele balk
- Pc: Mijn lijst / Selectie / Meldingen zijn knoppen zonder rand met lijn-icoon (hart rood, ticket, bel) en een tellertje (`.cnt`), gevuld via `hdrBtns()`.
- Mobiel (≤760px): die knoppen zijn verborgen; onderaan staat een vaste balk `#tabbar` (Agenda, Mijn lijst, Selectie, Meldingen; optie D). De balk stuurt alleen door naar de kopknoppen/`openSel`/`openPanel`; Agenda sluit panelen en zet Mijn lijst uit. Actieve knop via `aria-current`, bijgewerkt in `hdrBtns()` (aangeroepen in render, openSel, openPanel). ↑-knop staat op mobiel boven de balk.

## Selectie (tickets bij elkaar)
- Knop "🎟 Selectie" opent `#spanel`; per voorstelling (niet uitverkocht, met ticketlink) een knop "＋ Selectie" en altijd een 📅-link naar Google Agenda (template-URL met ctz Europe/Amsterdam, eindtijd `e` of +2 uur). In het paneel per item Reserveer (directe ticketpagina) + Agenda, en "Naar winkelmand" (tickets.forum.nl shoppingbasket). Reserveren zelf gebeurt op Forum's site (Cineville), Forum's winkelmand kan meerdere voorstellingen bevatten.
- Opslag: localStorage `fsel` (variabele `picks`; `sel` is al de geselecteerde film), gesynct via de Worker als veld `sel`.
- Kleuren: Laatste voorstelling = rood (`--hot`), Laatste kaarten = oranje/geel (`--warn`). In de kalender blijven die dagen blauw gevuld met een rode (laatste voorstelling) of gele (laatste kaarten) rand als accent (inset box-shadow). Knoppen per voorstelling zijn kale lijn-iconen (optie D, inline SVG via `ic()`, Tabler-stijl): selectie = cirkel-plus / groene cirkel-check (`--ok`), agenda = kalender-plus, volgen bij uitverkocht = bel op de plek van de + (`selBtn(x)||trkBtn(x)`, geel `--warn` als je volgt). Grijs (`--mut`), blauw bij hover. De ticketlink heeft class `tkt`.

## Meldingen (Worker)
- Meldingenpaneel gebruikt kolommen die zich aanpassen aan de schermbreedte (`.ncols`, auto-fit minmax 320px): op pc naast elkaar, op mobiel onder elkaar. Let op: CSS voor voorstellingsregels is `#list ol li`, zodat het Let op-blok (ul) er niet onder valt.
- 🔔 Meldingen-knop staat naast ♥ Mijn lijst en opent een paneel met: gevolgde voorstellingen (met status en Stop), Mijn lijst, en instellingen (ntfy-onderwerp, testmelding, koppellink). Koppellink = `?koppel=<code>`: opent op een ander apparaat en koppelt automatisch (lijsten worden samengevoegd). Zonder koppelen maakt elk apparaat een eigen code én eigen ntfy-onderwerp.
- Sync: zodra een apparaat gekoppeld is, is de Worker-kopie de waarheid. Bij laden en bij terugkeren naar het tabblad (`visibilitychange`) haalt `pull()` de lijst op en vervangt de lokale lijst (dus verwijderen werkt ook door). Alleen bij het koppelen worden lijsten samengevoegd. Elke wijziging gaat na 500 ms met PUT naar de Worker.
- Bezoeker = willekeurige code (localStorage `fmeld` = {code, topic}); KV-sleutel `u:<code>` = {code, topic, films, track, sent}. Endpoints: POST /list (nieuw), GET/PUT /list?code=, POST /test?code=.
- Cron `15 * * * *` (na een scrape op het hele uur): leest films.json van de site en stuurt per film op de lijst eenmalig (sleutels in `sent`): laatste voorstelling, laatste kaarten, speeltijden bekend voor een première.
- Cron `*/5 * * * *`: tracker. Haalt de filmpagina op voor gevolgde voorstellingen (`availability()`: rij met een tickets.forum.nl/mtTicket/performance-link = beschikbaar; die link wordt de klik-link van de melding, zodat je direct kunt boeken) en meldt de overgang uitverkocht → beschikbaar. Verlopen voorstellingen worden opgeruimd.
- Opt-in (`prefs` per bezoeker, vinkjes onder "Ook melden"): `newFilms` = gebundeld bericht met nieuwe titels, `newSeries` = één bericht per nieuwe reeks. Vergelijking tegen KV-sleutel `state:seen` (alle ooit geziene titels/reeksen, groeit alleen); de eerste run legt alleen een nulmeting vast.
- POST /resend?code=&k=<sleutel>: stuurt één actuele lijstmelding opnieuw (knop "Stuur opnieuw" in de Controleer nu-resultaten); raakt `sent` niet. Worker-logs staan aan (`[observability]` in wrangler.toml): mislukte ntfy-berichten staan in het Cloudflare-dashboard → Workers → forum-films → Logs.
- POST /check?code=: draait beide controles direct voor één bezoeker (stuurt nieuwe meldingen meteen) en geeft terug wat er speelt, incl. tracker-status per voorstelling ("Forum niet bereikbaar" = Cloudflare wordt geblokkeerd). Knop "Controleer nu" in het paneel.
- "Speeltijden bekend" geldt alleen voor films die nog een première-item hebben; gewone extra voorstellingen geven geen melding.
- Pushberichten via ntfy.sh (JSON-publish, topic `forum-<random>`). `notify()` geeft "" bij succes, anders een reden (bijv. "ntfy 429"); een melding telt pas als verstuurd (`sent`, tracker-`avail`) als ntfy hem aannam, anders probeert de volgende ronde opnieuw. "Controleer nu" en de testknop tonen zo'n fout. Risico: Forum kan verzoeken vanaf Cloudflare blokkeren; check dan de Worker-logs.
- `debug/film-page-soldout.html`: verse filmpagina met een uitverkochte voorstelling, om `availability()` te controleren.

## Indeling tabbladen (dec 2026)
- Beide tabbladen hebben dezelfde opbouw: schuif op de pagina, kop (`.dhead`), lijst in panelen (`.dayblk`). Voorstellingen: één paneel per dag; Films: één paneel met kop "Films A–Z" / "op eerstvolgende voorstelling" / "op Letterboxd-score". `#list` heeft altijd class `days`. Poster in beide 36×48, titel 20px.
- Hartjes alleen in Films (niet in Voorstellingen).
- Filmregel is rustig: titel + jaar, daaronder alleen woorden die zeggen wélke film het is (`listTag`: Doc, Kinderfilm, Wes Anderson, Film: X, IDFA …) en wanneer hij draait. Gewone genres (`GENRE`-regex: Drama, Thriller, …) en de duur staan in de opengeklapte film (`.who`, `genreOnly`); Geen Letterboxd-sterren in de lijst (gebruiker wilde ze eerst als kolom, daarna toch weg); wel in het detail. Het woord "Film" valt ook weg uit de lijst, en een overgebleven tag die al in de titel staat wordt niet herhaald. Nieuw genrewoord dat in de lijst blijft staan? Voeg het toe aan `GENRE`.
- Detail van een film (`infoHTML`): poster | feitenlijst (`.facts`: Letterboxd, Regie, Jaar, Duur, Land, Genre — meerdere genres met komma's) | beschrijving + links, naast elkaar. Tot 1150px breed staat de beschrijving onder poster + feiten, op mobiel alles onder elkaar.
- In Voorstellingen staat "Première" (geen tijd) kleiner in de tijdkolom (`b.pre`), anders loopt het op mobiel door de poster.
- Filmregel heeft geen telkolom meer; het aantal staat in de opengeklapte film rechts boven de voorstellingen (`.olh`, "Voorstellingen … 9×" of "nog geen tijden").
- Voorstellingen binnen een film (`#list ol li`) volgen de Voorstellingen-regel: datum | tijd (eind) | 16px | zaal + labels (`.smid.lmid`: zaal 8.6em, labels in eigen kolom ernaast) | Tickets 5.6em | + | 📅. Tot 1150px breed (mobiel én kleine laptop): regel 1 datum | start + eind | + | 📅, regel 2 zaal + labels (naast elkaar, labels stapelen in hun kolom) | Tickets rechts. Die regel staat aan het eind van het hoofd-stijlblok, anders wint de basisregel.
- Let op-blok staat in beide tabbladen boven de schuif, op de pagina (niet in het lijstpaneel). De toggle-handler voor films negeert het (alleen `details[name=film]`).
- Mobiel voorstellingsregel: regel 1 tijd | poster | titel | + | 📅; regel 2 zaal + labels | Tickets rechts onder de twee knoppen. Hartje in de Mijn lijst-knop is rood (`.rh`).
- Swipen over de lijst wisselt van tabblad (links = Films, rechts = Voorstellingen; >70px en duidelijk horizontaal). Tabknoppen en swipe gaan via `setMode(m)`.

## App en agenda-abonnement
- PWA: `manifest.webmanifest`, `sw.js` (network-first, laatste kopie offline), `icon-192/512.png`, `apple-touch-icon.png`. Iconen gemaakt met PIL (Inter Display Black, "F+" op #1f45c9).
- Agenda-abonnement en .ics-export zijn op verzoek weer verwijderd (werkte niet goed voor de gebruiker); per voorstelling blijft de Google Agenda-link.
- Tabwissel met een geselecteerde film scrollt naar die film (Films: open kaart, Voorstellingen: eerste `.srow.hl`).
- Mobiel (≤760px) voorstellingsregel: regel 1 tijd (eindtijd eronder) | poster | titel over de hele breedte; regel 2 Tickets | zaal + labels | + | 📅 | ♥. Films (≤600px): titel krimpt (`.tm{flex:1 1 0}`), intro-tekst in de kop verborgen. Getest met Playwright + /usr/bin/google-chrome op 390px (zonder Barlow-font en zonder afbeeldingen).

## Bewaking
- Beide workflows sturen een ntfy-melding naar secret `NTFY_TOPIC` als iets misgaat (scraper kan de agenda niet uitlezen, publiceren mislukt, Worker-deploy mislukt). Test: Actions → Scrape en publiceer → Run workflow met "Stuur een testmelding" aangevinkt.

## Testen
- `python scrape.py --selftest` test de parsers op ingekorte echte HTML (geen internet nodig). Draai dit na elke wijziging aan de scraper; de workflow draait het ook.
- De sandbox van Claude kan forum.nl en letterboxd.com niet bereiken. Test tegen `debug/*.html`, push, en volg de run met `gh run list/view -R L-Dot/forum-films`.

## Open punten
- Icoon "F+" (blauw vlak) is een tijdelijke placeholder tot er een logo is; appnaam op het beginscherm "Filmagenda+".
- Optioneel: zelf "✓ Geboekt" aanvinken per voorstelling (gebruiker wil géén mail- of Forum-koppeling).
- GEPARKEERD: logo (drie gestileerde torens afgewezen; liever opnieuw met een referentie of als woordmerk).
- Mijn selectie / winkelmand: Forum's winkelmand kan meerdere voorstellingen bevatten.
- Melding bij een nieuwe reeks: `films.json` bevat `series`; vergelijk met de vorige versie in de workflow en stuur een pushbericht (ntfy).
- De repository is openbaar en de site toont teksten en beelden van Forum: niet breed delen.
