# Scraper and PriceSort Components

**Developer:** Marshall Barnett (Group G) · **Branch:** `marshall-components`

These are Marshall's two components, as assigned in the Canvas module activities:

| Component | Canvas source | Files |
|---|---|---|
| **PriceSort**: sort books by price and subject | M5-S1 Units Implementation, M5-S4 Test-Driven Development | `price_sort.py` |
| **Web/Data Scraping Component** | M7-S3 Cloud Software Architecture, M10-S2 Components SLA (99% monthly) | `scraper/`, `database.py` |

## How the pieces fit

```
python -m scraper "dune"
        │
        ▼
 BookScraper (scraper/service.py) ── validates the keyword, asks every source, skips failures
        │
        ├── GoogleBooksSource (scraper/google_books.py)        new copies, via the free Google Books API
        └── StructuredDataSource (scraper/structured_data.py)  any store listed in scraper/stores.json
                │
                ▼
        PoliteFetcher (scraper/fetcher.py) ── robots.txt, rate limit, timeout, size limit
        │
        ▼
 ListingRepository (database.py) ── SQLite: books + listings tables
        │
        ▼
 PriceSorting (price_sort.py) ── fetchPrice(price), fetchTitleKeyword(keyword)
```

Each file has one job (Single Responsibility Principle), and each website is a separate source class behind the same `search(query)` method (Adapter pattern), so adding or removing a site never touches the others. This matches the team's layered modular monolith architecture.

## Running it

From inside `book-aid/`:

```bash
pip install -r requirements-dev.txt

# Search every source and save the results to data/books.db
python -m scraper "calculus early transcendentals"

# Read one product page from any store that publishes schema.org data
python -m scraper --url https://some-bookstore.example/books/12345
```

Then, in Python:

```python
from price_sort import from_database

sorter = from_database()
sorter.fetchPrice(25.00)            # everything $25 or less, cheapest first
sorter.fetchTitleKeyword("calculus") # titles containing "calculus", cheapest first
```

Settings: `BOOKAID_ENV` (dev/staging/production) and `BOOKAID_DB_PATH` (default `data/books.db`, which git ignores).

## Which websites it can read

"Any website that sells books" is handled two ways:

1. **Official APIs** where they exist. Google Books needs no key and gives new-copy prices in US dollars. APIs are more reliable than scraping and are clearly allowed.
2. **The generic store reader** for everything else, new or used. Many bookstores put a machine-readable description of each book in their pages (schema.org `Book`/`Product` with an `Offer` price and an `itemCondition` such as `UsedCondition`). The reader looks for that data instead of each site's layout, so one class works for many stores and survives redesigns. It also reads `AggregateOffer` (a "from $X" price for many used copies).

To add a store, copy the template entry in `scraper/stores.json`, set `enabled` to `true`, and put `{query}` where the search words go in its search URL. Before enabling a store, check:

- its `robots.txt` allows the search page (the scraper refuses otherwise, and says so in the log),
- its terms of use allow automated access (some large sellers, Amazon included, do not),
- its pages contain `application/ld+json` product data (view the page source and search for `ld+json`).

Prices in currencies other than US dollars are skipped so comparisons stay fair.

## Reliability (matches the M10-S2 SLA answer)

- **One site failing never stops a search.** Timeouts, HTTP errors, blocked pages and bad data are logged as warnings, the source is skipped, and the other sources' listings are still saved.
- **Bounded work.** Every request has a timeout and a size limit, and each source returns at most `max_results_per_source` listings.
- **Repeat scrapes update, not duplicate.** The same seller's copy of the same book keeps one row; its price and `scraped_at` time are updated.
- **Tested without the internet.** The tests fake the network, so CI never depends on outside sites being up.

## Security

See [SECURITY_CONSTANTS.md](SECURITY_CONSTANTS.md) for how both components follow **CWE-547**: every security value comes from one validated `SecurityPolicy`, with no magic numbers in the code, and an automated test enforces that. The database uses parameterized queries (CWE-89), and the scraper obeys robots.txt and rate limits.

## Code quality and complexity

- `ruff` lints every push. This branch adds the McCabe complexity rule with a **maximum of 5** paths per function, so CI fails if a function gets too complex. (`book_search.py` predates the rule and is exempted until it is refactored.)
- Every function in these components scores **grade A** with `radon` (average cyclomatic complexity about 2.4). Check with: `pip install radon && radon cc -s -a price_sort.py database.py validation.py security_settings.py scraper`.
- Small functions with early returns, descriptive names, docstrings, frozen dataclasses for data, and no duplicated rules.
- PriceSort keeps the camelCase method names (`fetchPrice`, `fetchTitleKeyword`, `priceAmt`) from the Canvas design document so the code matches what was submitted.

## Tests

| File | What it covers |
|---|---|
| `tests/test_price_sort.py` | fetchPrice and fetchTitleKeyword: correct, incorrect, boundary and edge cases (M5-S4 plan), reading from the database |
| `../unit-tests/test_price_sort.py` | Individual unittest version of the M5-S4 cases, now testing the real component |
| `tests/test_fetcher.py` | URL scheme checks, robots.txt rules, rate limiting, timeouts, size limit, HTTP and network errors |
| `tests/test_google_books.py` | Parsing API results, skipping items not for sale or not in USD, ISBN choice, bad JSON |
| `tests/test_structured_data.py` | Reading schema.org data: nested lists, offers, conditions, sellers, authors, bad prices, broken blocks |
| `tests/test_scraper_service.py` | Merging sources, saving, skipping failing sources, result caps, input validation |
| `tests/test_stores.py` | Loading `stores.json`, enabled flag, `{query}` check |
| `tests/test_database.py` | Saving and reading listings, price updates, SQL-injection-shaped text |
| `tests/test_security_settings.py` | Every config file valid, overrides, hard limits, unsafe schemes |
| `tests/test_cwe547_no_magic_numbers.py` | Fails if a hard-coded number appears in these components |
| `tests/test_scraper_end_to_end.py` | Store page → scraper → SQLite → PriceSort, with only the network faked |

Run them from `book-aid/` with `pytest -v`.
