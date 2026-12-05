# Forum films

Forum filmagenda plus — overzicht van de filmagenda van Forum Groningen: welke films maar een paar keer draaien, specials, reeksen en thema's, met info van de filmpagina en Letterboxd.

- `index.html`: de website (leest `films.json`)
- `scrape.py`: haalt de agenda en filminfo op en schrijft `films.json` (`python scrape.py --selftest` test de parser zonder internet)
- `.github/workflows/scrape.yml`: draait elke nacht de scraper en publiceert de site op GitHub Pages

## Eenmalig instellen

Settings → Pages → Build and deployment → Source: **GitHub Actions**. Daarna start de workflow bij elke push, elke nacht, en handmatig via Actions → "Scrape en publiceer" → Run workflow.

Nieuw thema van Forum? Voeg een regel toe aan `THEMES` in `index.html`.
