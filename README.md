# Forum Filmagenda +

Persoonlijk overzicht van de filmagenda van Forum Groningen: alle voorstellingen per dag, alle films met info van de filmpagina en Letterboxd, filters op soort, reeks, zaal en status, Mijn lijst, een selectie om samen te boeken, en pushmeldingen via ntfy. Live op https://l-dot.github.io/forum-films/. Geen officiële site van Forum.

- `index.html`: de website (leest `films.json`)
- `scrape.py`: haalt de agenda, filminfo, zalen en reeksen op en schrijft `films.json` (`python scrape.py --selftest` test de parsers zonder internet)
- `worker/`: Cloudflare Worker voor sync, meldingen en het 4x per dag starten van de scraper
- `.github/workflows/scrape.yml`: scrape en publiceer op GitHub Pages; `worker.yml`: deploy van de Worker

## Eenmalig instellen

Settings → Pages → Build and deployment → Source: **GitHub Actions**. Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`, `GH_DISPATCH_TOKEN` (fine-grained, deze repo, Actions: read and write) en optioneel `NTFY_TOPIC` voor foutmeldingen.

Nieuwe reeks die Forum niet op de reeksenpagina zet? Voeg een regel toe aan `EXTRA_REEKSEN` in `index.html`.
