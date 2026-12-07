# Scraper and PriceSort Components

**Developer:** Marshall Barnett (Group G) · **Branch:** `marshall-components`

These are Marshall's two components, as assigned in the Canvas module activities:

| Component | Canvas source | Files |
|---|---|---|
| **PriceSort**: put search results and each book's prices in price order | M5-S1 Units Implementation, M5-S4 Test-Driven Development | `price_sort.py` |
| **Web/Data Scraping Component** | M7-S3 Cloud Software Architecture, M10-S2 Components SLA (99% monthly) | `scraper/`, `database.py`, `isbn.py` |

## What the site does

The site shows **current prices for a book across many stores**, new and used. Visitors never type in a website. They search for a book, pick the edition, and the app checks every store in its registry for that edition's ISBN.

1. **Search** (`/?q=calculus stewart`): the catalog (Google Books, with Open Library as backup) turns the words into a list of editions, each with its ISBN-13. The page appears right away with any prices already stored, then fills in every edition's current lowest price by itself, three editions at a time (it calls `/api/prices/<isbn>?preview=1`, which checks stale prices but doesn't count as a visit for the scheduled refresh).
2. **Book page** (`/book/9780547928227`): shows every store's price for that edition, cheapest first, with "Prices checked ... ago". If the stored prices are older than `refresh_after_minutes`, or the book has never been checked, every store is checked **at the same time** before the page loads, within `search_time_budget_seconds`. A store that is slower than that is skipped for this visit.
3. **Results are sorted by price (PriceSort).** A "Sort by" dropdown on the results and book pages picks *Price: low to high* (the default) or *Price: high to low*, and the choice carries over to book pages and new searches. Search results are ordered by each edition's lowest price; editions with no price yet always go last, in the catalog's order. The page re-sorts the rows once every edition's live price is in, using the same rule. Each book page lists its prices in the chosen order and highlights the cheapest. "Only show books with prices" (ticked by default) removes any edition whose check finds no price; untick it to see every edition. Deciding which books match the search is the BookFilter component's job (`book_search.py`), not PriceSort's.
4. **Scheduled refresh**: books people look at are re-checked when their prices get old, most-viewed first, so popular books are already fresh when someone asks.

Searching by **ISBN** instead of by title makes every store's answer refer to the exact same edition, so the comparison is fair.

## How the pieces fit

```
Browser ──► app.py (Flask)
              │  /           search ──► PriceService.find_books ──► BookCatalog (Google Books → Open Library)
              │  /book/isbn  prices ──► PriceService.prices_for
              ▼
        PriceService (scraper/service.py)
              │  stale or new?  ──► check every source in parallel (ThreadPoolExecutor, time budget)
              │                       ├── GoogleBooksSource   (official API)      new ebooks
              │                       ├── EbaySource          (official API)      used + new, many sellers
              │                       └── StoreSource × N     (stores.json)       any store with schema.org data
              │                               │
              │                               ▼
              │                       PoliteFetcher (robots.txt, per-site rate limit, timeout, size limit)
              ▼
        ListingRepository (database.py) ── SQLite: books (ISBN, views, last checked) + listings
              │
              ▼
        PriceSorting (price_sort.py) ── sortEditions (search results) / sortListings (each book's prices), low→high or high→low
```

Each file has one job (Single Responsibility Principle). Every source is a separate class with the same `lookup(book)` method (Adapter pattern), so adding or removing a store never touches the others. This matches the team's layered modular monolith architecture.

## Who writes the database, who reads it

The scraper is the only component that writes to the database. Every other
component reads from it through `ListingRepository` in `database.py`, so nobody
writes SQL outside that file:

| Method | Gives back | For |
|---|---|---|
| `load_books()` | every stored price as `books.csv`-style rows (`title, author, isbn, seller, price`) | code written for the CSV, e.g. BookFilter |
| `popular_books(n)` | the most-viewed editions | the home page's "Popular books" list |
| `listings_for(isbn)` | one edition's prices, in saved order | the book page (PriceSort orders them) |

The database does not sort. PriceSort is the one place prices are put in order.

Plug-in points for teammates' components are in `app.py`: `_popular_books()`
(home page) and `_recommendations(book)` (book page). Each returns an empty list,
and its page section stays hidden, until that component fills it in.

## The store registry

The sources are chosen ahead of time, in `scraper/stores.json` plus the API sources:

| Source | Copies | Status |
|---|---|---|
| Google Books API | eBook (Google Play) | **On.** Official API. Looks up the exact ISBN, then the eBook of the same book (same main title and author, its own ISBN), shown on the printed edition's page labelled "eBook". Works without a key, but keyless requests share one quota with the whole internet and often get HTTP 429, so set a free `GOOGLE_BOOKS_API_KEY` |
| eBay Browse API | used and new, from many sellers | **On when keys are set.** Free eBay developer account; set `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET` as environment variables or Render/GitHub secrets |
| Bookshop.org | new | **Off:** terms reviewed, but it blocks the scraper with HTTP 403 (bot protection) |
| AbeBooks | used and new (lowest of each) | **On.** Verified; terms reviewed by the team |
| eCampus | used and new (rentals skipped) | **On.** Verified; terms reviewed by the team |
| Barnes & Noble | new, every format | **On.** Verified; terms reviewed by the team |
| ThriftBooks | used and new | **Keep off:** its Terms of Use forbid collecting prices with robots |

"Verified" means that on 2026-12-03 each store's ISBN page was opened without cookies (the way the scraper sees it), robots.txt allowed that page, and the page contained schema.org price data the reader understands. Each entry in `stores.json` records what was checked.

Stores that blocked automated requests outright (HTTP 403) or disallowed the page in robots.txt were not added: Better World Books, Biblio, Powell's, Books-A-Million, BooksRun, Alibris and Half Price Books.

**Before enabling a new store**, someone on the team should read its terms of use (the four above were reviewed on 2026-12-03). Many retailers forbid automated price collection even when robots.txt allows it (ThriftBooks does). Turning a store on is one line: `"enabled": true`.

**Adding a store**: find its page address for an ISBN (try `/isbn/<isbn>`, `?isbn=<isbn>`, or searching an ISBN and noting where it lands), check robots.txt allows that path, view the page source and look for `application/ld+json` with `"Offer"` and a price, then add an entry with `{isbn}` where the ISBN goes.

## What the store reader understands

- `Book` and `Product` objects anywhere in the page, including `@graph`, `ItemList` and `ProductGroup` variants.
- `Offer` and `AggregateOffer` (`price` or `lowPrice`), prices written as numbers or text like `"$13.67"`.
- `itemCondition` → new / used / unknown.
- The ISBN from the offer first, then the product, in any of `gtin13`, `isbn`, `gtin` or `sku`. Offers for **other editions** on the same page are dropped.
- Skipped: other currencies, out-of-stock offers, rentals and time-limited digital access, negative or nonsense prices, and links that aren't `http(s)`.
- "Marketplace" offers (many sellers, any condition) are kept with condition "unknown", whatever the page claims.
- The same offer listed twice (same seller, price, condition and link) counts once, even if the page gives it two titles.

## Running it

From inside `book-aid/`:

```bash
pip install -r requirements-dev.txt

python app.py                                   # website at http://localhost:5000
python -m scraper find "calculus stewart"       # list matching editions
python -m scraper prices 9780547928227          # check every store now for one ISBN
python -m scraper refresh                       # re-check popular books with old prices
```

Settings (environment variables):

| Variable | Meaning |
|---|---|
| `BOOKAID_ENV` | `dev` (default), `staging` or `production`: picks `config/<env>.json` |
| `BOOKAID_DB_PATH` | where the SQLite file lives (default `data/books.db`, ignored by git) |
| `BOOKAID_BACKGROUND_REFRESH` | `true` makes the website refresh popular books every `refresh_after_minutes` |
| `GOOGLE_BOOKS_API_KEY` | your own Google Books quota (free from Google Cloud: enable "Books API", create an API key) |
| `EBAY_CLIENT_ID`, `EBAY_CLIENT_SECRET` | turn on the eBay source |
| `BOOKAID_<SETTING>` | override any security setting, e.g. `BOOKAID_REFRESH_AFTER_MINUTES=60` |

## Deploying (Render)

- Gunicorn runs with 8 threads (`Dockerfile`, `Procfile`) so the search page's parallel price checks don't wait in line behind each other.
- The free Render web service **wipes its disk on every deploy and sleeps when idle**, so the SQLite database starts empty after each deploy. The site still works (prices are checked on first visit), but history is lost. For a permanent database, move to hosted PostgreSQL; all database code is in `ListingRepository`, so nothing else changes.
- Set `BOOKAID_BACKGROUND_REFRESH=true` on the web service for scheduled refreshes. A separate Render cron job can't share the web service's SQLite file; it would need PostgreSQL too.
- Put the Google Books and eBay keys in Render's environment settings, never in the repo.

## Reliability (matches the M10-S2 SLA answer)

- **One store failing never breaks a page.** Timeouts, HTTP errors, robots.txt blocks and bad data are logged; that store's previous prices are kept, and every other store's new prices are saved.
- **Pages stay fast.** Stores are checked in parallel with an overall time budget; fresh prices are served straight from the database.
- **A book nobody sells isn't re-checked on every visit.** The "last checked" time is recorded even when no store had it.
- **Tested without the internet.** The tests fake the network, so CI never depends on outside sites.

## Security

See [SECURITY_CONSTANTS.md](SECURITY_CONSTANTS.md) for how both components follow **CWE-547**. Also:

- **SQL injection (CWE-89):** every query uses `?` placeholders.
- **Cross-site scripting (CWE-79):** page templates escape everything, and store links that aren't `http(s)` (e.g. `javascript:`) are dropped before they are stored.
- **Secrets (CWE-798):** the only secrets (Google Books and eBay keys) come from environment variables, and error messages never include URLs, so a key can't leak into the logs.
- **Polite scraping:** robots.txt is obeyed for every scraped page (official APIs are governed by their terms instead), requests are rate-limited per site, and the bot names itself in its User-Agent.

## Code quality and complexity

- `ruff` lints every push, including the McCabe rule with a **maximum complexity of 5** per function. (`book_search.py` predates the rule and is exempted.)
- Every function in these components scores **grade A** with `radon` (average cyclomatic complexity about 2.3). Check with `pip install radon && radon cc -s -a price_sort.py database.py isbn.py validation.py security_settings.py app.py scraper`.
- Small functions, early returns, descriptive names, docstrings, frozen dataclasses for data, no duplicated rules.
- PriceSort uses camelCase method names (`sortListings`, `sortEditions`) to match the team's design documents. It replaced the earlier `fetchPrice` (max-price filter) and `fetchTitleKeyword` (title search) methods, because filtering and searching belong to BookFilter.

## Tests

About 250 tests, run from `book-aid/` with `pytest -v`:

| File | What it covers |
|---|---|
| `test_price_sort.py`, `../unit-tests/test_price_sort.py` | sortListings and sortEditions in both orders: correct, incorrect, boundary and edge cases (M5-S4 plan) |
| `test_isbn.py` | ISBN-10/13 validation, conversion, dashes, `X` check digits |
| `test_catalog.py` | Title and ISBN searches, Open Library fallback, duplicates, result cap |
| `test_google_books.py`, `test_ebay.py` | API parsing, currency and condition rules, auth headers, query parameters |
| `test_structured_data.py` | Every page shape seen on real stores: editions, aggregates, rentals, ProductGroup/sku, unsafe links |
| `test_fetcher.py` | robots.txt, rate limiting (also across threads), timeouts, size limit, POST, headers |
| `test_scraper_service.py` | Freshness rules, parallel checks, time budget, failing stores, refresh scheduling |
| `test_database.py` | Books, per-store replacement, freshness, refresh order, SQL-injection-shaped text |
| `test_refresher.py`, `test_cli.py` | Background refresh loop and command line |
| `test_app.py` | Every page and API route, filters, 404/400, escaping |
| `test_scraper_end_to_end.py` | Search → store pages → SQLite → website, with only the network faked |
| `test_security_settings.py`, `test_cwe547_no_magic_numbers.py` | CWE-547 policy limits and the no-magic-numbers guard |
