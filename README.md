# Forum Filmagenda +

Persoonlijk overzicht van de filmagenda van Forum Groningen. Live op https://l-dot.github.io/forum-films/. Geen officiële site van Forum.

## Wat de site doet

- **Voorstellingen en Films**: alle voorstellingen per dag, of per film met info van de filmpagina en Letterboxd (score, regie, jaar, duur, land). Wisselen met de schuifknop of door te vegen.
- **Agenda**: een dagenrij en de hele maand. Kies een dag of een film; vandaag heeft een rand, de gekozen dag is gevuld. Bij een gekozen film zie je laatste voorstellingen (terracotta), uitverkocht, wat je geboekt hebt (groen) en wat op Wil gaan staat.
- **Zoeken en filters**: op titel, regisseur, land en jaar; filters op status, soort, kenmerk, reeks en zaal, met aantallen en uitsluiten. Op de telefoon een zwevend filtermenu, ook in dark mode.
- **Mijn lijst**: films die je wilt zien, met een seintje bij laatste kansen.
- **Tickets**: *Wil gaan* (voorstellingen die je nog wilt boeken) en *Geboekt*, met herinneringen en zetten in je agenda.
- **Vrienden**: deel een link en zie bij voorstellingen wie gaat (gevuld bolletje) en, als je vriend zijn lijst deelt, wie wil gaan (gestippeld). Elke vriend houdt overal dezelfde kleur. Beide soorten bolletjes zijn uit te zetten.
- **Nieuw**: wat er bij is gekomen op de agenda (films, tijden, reeksen), met gelezen en ongelezen.
- **Meldingen via ntfy** (geen account of e-mail): films op je lijst (laatste kans, première, extra voorstelling), nieuwe films en reeksen, vrienden, weer tickets voor een uitverkochte voorstelling, herinneringen vóór een geboekte voorstelling (meerdere tegelijk mogelijk), een weekoverzicht op maandag en stil tussen 23 en 8 uur.
- **Meerdere apparaten**: koppel ze met een code; je lijst, tickets, instellingen en vriendkleuren lopen mee.
- Werkt als app op je telefoon (toevoegen aan beginscherm) en toont offline de laatste versie.

## Bestanden

- `index.html`: de hele website (één bestand; leest `films.json`)
- `scrape.py`: haalt agenda, filminfo, zalen, reeksen en Letterboxd op en schrijft `films.json`; houdt ook *Nieuw* bij (`python scrape.py --selftest` test de parsers zonder internet)
- `worker/worker.js` + `wrangler.toml`: Cloudflare Worker voor sync, vrienden, meldingen, de ticket-tracker (elke 5 min) en het starten van de scraper (elk uur overdag)
- `sw.js`: service worker (eerst netwerk, offline de laatste kopie)
- `.github/workflows/scrape.yml`: scrapen en publiceren op GitHub Pages; `worker.yml`: deploy van de Worker
- `CLAUDE.md`: werkaantekeningen bij keuzes in de code

## Eenmalig instellen

Settings → Pages → Build and deployment → Source: **GitHub Actions**.

Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `GH_DISPATCH_TOKEN` (fine-grained, deze repo, Actions: read and write), `NTFY_TOKEN` (gratis ntfy.sh-account, zodat de meldingen een eigen dagquotum hebben) en optioneel `NTFY_TOPIC` voor foutmeldingen van scraper en deploy.

Nieuwe reeks die Forum niet op de reeksenpagina zet? Voeg een regel toe aan `EXTRA_REEKSEN` in `index.html`.
