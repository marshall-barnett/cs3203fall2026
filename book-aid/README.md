# Best Price Book Aid

A Flask app that shows current prices for a book across many stores, cheapest first.

## Code map

The two components (Marshall Barnett, Group G) and the files each one owns:

| Component | What it does | Files | Tests |
|---|---|---|---|
| **PriceSort** | Filters stored listings by max price or title keyword, cheapest first (`PriceSorting.fetchPrice`, `fetchTitleKeyword`) | `price_sort.py` | `tests/test_price_sort.py` |
| **Scraper** | Finds a book's editions, checks every store for each ISBN, and saves the prices | `scraper/` (package), `database.py`, `isbn.py` | `tests/test_scraper_*.py`, `test_fetcher.py`, `test_stores.py`, `test_structured_data.py`, `test_catalog.py`, `test_google_books.py`, `test_ebay.py`, `test_refresher.py`, `test_database.py`, `test_isbn.py`, `test_cli.py` |

PriceSort is one file because sorting is one small job. The scraper is a folder
because it has several separate parts:

| `scraper/` module | Job |
|---|---|
| `service.py` | Entry point: `PriceService` decides when prices are stale and checks all stores in parallel |
| `catalog.py` | Turns search words into editions and ISBNs (Google Books, Open Library backup) |
| `fetcher.py` | `PoliteFetcher`: robots.txt, rate limit, timeout and size limit for every request |
| `stores.py`, `stores.json` | Store registry: which sites are checked |
| `structured_data.py` | Reads prices from a store page's schema.org data |
| `google_books.py`, `ebay.py` | Official-API sources |
| `refresher.py` | Scheduled re-check of popular books |
| `wiring.py` | Builds a ready-to-use `PriceService` |
| `__main__.py` | Command line: `python -m scraper find / prices / refresh` |

Shared by both components (not owned by either): `listing.py` (the `Listing`
record and `sort_by_price`), `validation.py` (input checks) and
`security_settings.py` with `config/*.json` (the CWE-547 settings; see
[docs/SECURITY_CONSTANTS.md](docs/SECURITY_CONSTANTS.md)). The website itself is
`app.py` and `templates/`. More detail:
[docs/SCRAPER_AND_PRICESORT.md](docs/SCRAPER_AND_PRICESORT.md).

## Run locally

    pip install -r requirements.txt
    python app.py          # http://localhost:5000

## Run the tests

    pip install -r requirements-dev.txt
    ruff check .
    pytest -v

## CI/CD

`.github/workflows/ci-cd.yml` runs on every push and pull request to `main`, `release`, `feature` and `hotfix`:

1. **Lint and test**: `ruff check` and `pytest`.
2. **Docker build check**: builds the image, starts it, and confirms `/health` responds.
3. **Deploy to staging**: on pushes to `feature`, if steps 1 and 2 pass.
4. **Deploy to Render (production)**: only on pushes to `main`, and only if steps 1 and 2 pass.

So with GitFlow: work on `feature` and check it on the staging server, merge to `release`,
then merge `release` into `main` to ship.
A failing test blocks the deploy, and the live site keeps running the last good version.

## Deployment (Render, free tier)

One-time setup (one teammate does this):

1. Sign in at render.com with GitHub. Choose **New > Blueprint** and pick this repo.
   Render reads `render.yaml` and creates the `best-price-book-aid` web service from `main`.
2. In the service, open **Settings > Deploy Hook** and copy the URL.
3. In GitHub, go to **Settings > Secrets and variables > Actions**:
   - **Secrets** tab: add `RENDER_DEPLOY_HOOK_URL` with the hook URL.
   - **Variables** tab: add `RENDER_APP_URL` with the site address (e.g. `https://best-price-book-aid.onrender.com`).
4. Push or merge to `main`. Watch the run in the **Actions** tab.

### Staging server

A second Render service, `best-price-book-aid-staging`, runs the `feature` branch so changes
can be tried on a real server before they reach `main`. One-time setup:

1. In Render, **New > Web Service**, pick this repo, and use the same settings as production
   but with **Branch** `feature` and **Auto-Deploy** off (or let the Blueprint create it from `render.yaml`).
2. Copy that service's **Deploy Hook** URL.
3. In GitHub **Settings > Secrets and variables > Actions**:
   - **Secrets**: add `RENDER_STAGING_DEPLOY_HOOK_URL` with the staging hook URL.
   - **Variables**: add `RENDER_STAGING_APP_URL` with the staging site address.
4. Push to `feature`. The **Deploy to staging** job runs after tests pass.

Free-tier note: the site sleeps after ~15 minutes idle and takes about a minute to wake on the next visit.

Other hosts also work: the `Procfile` suits Railway/Heroku, and the `Dockerfile` runs anywhere
(`docker build -t book-aid . && docker run -p 8000:8000 book-aid`).

## Endpoints

- `/` search page
- `/api/search?q=dune&field=title&max_price=12` JSON results
- `/health` health check

Replace `books.csv` with your scraped data (columns: title, author, isbn, seller, price).
