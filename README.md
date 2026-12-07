# CS3203 Fall 2026 – Best Price Book Aid

A cross-platform application that aggregates book prices from multiple online retailers, compares them, and helps users find the best available deal.

## Overview

Textbooks and required reading are expensive, and prices vary significantly between sellers. Best Price Book Aid removes the need to manually check multiple websites. Users search once, and the application compiles pricing, seller information, and historical trends to help identify the best available deal.

This project is developed by Group G for CS 3203 (Fall 2026) and follows a structured Scrum workflow.

## Table of Contents

- Features
- Architecture
- Setup and Installation
- Running Unit Tests
- Ticket 5: Sprint 1 Code Review 1-2
- Development Workflow
- Sprint Summary
- Contributing

## Features

Status as of December 7, 2026 (the `feature` branch). `main` was last updated from `feature` in PR #16, so the live production site does not have most of this yet.

**Legend:** ✅ Done · 🟡 Partly done · ❌ Not started

### Price Aggregation and Search

| Feature | Status | Notes |
|---|---|---|
| Search by title, author, ISBN, or keyword | ✅ | BookFilter: one search bar; editions come from Google Books (Open Library as backup), and an edition matches only if its title, author, or ISBN contains every word of the search |
| "Only show books with prices" filter | ✅ | On by default; untick it to see every edition |
| Retailer scraping | 🟡 | On: AbeBooks, eCampus, Barnes & Noble. Off: Bookshop.org (blocks the scraper with HTTP 403) and ThriftBooks (its terms forbid it). Amazon is not included. Store list: `book-aid/scraper/stores.json` |
| API integration | ✅ | Google Books API (eBook prices from Google Play, labelled "eBook"); eBay Browse API (used and new) runs when `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET` are set |
| Price normalization | ✅ | Every store is looked up by ISBN-13 so all prices refer to the same edition; prices are stored in USD with their condition (new, used, eBook) |
| Live price checks | ✅ | When a book's stored prices are old (production: after 6 hours) or missing, every store is checked at the same time within a 12-second limit; slow stores are skipped for that visit |
| Scheduled refresh | ✅ | Popular books are re-checked in the background, most-viewed first |

### Comparison and Insights

| Feature | Status | Notes |
|---|---|---|
| Best-price sorting (PriceSort) | ✅ | "Sort by" dropdown: price low to high (default) or high to low, on search results and book pages; the cheapest price on a book page is highlighted |
| Best sellers on the home page | ✅ | BookRecommender shows the best selling books before a search; the sales ranks are sample data for now |
| Recommendations page | ✅ | `/recommendations`: list books you have read to hide them, and pick genres to narrow the list |
| "You might also like" on book pages | ✅ | Books by the same author or with similar titles that have stored prices |
| Amount sold | ✅ | Book pages show how many copies a seller's page says were sold, or "Amount Sold Not Found" |
| Price history charts | ❌ | Each check replaces a store's old prices, so no history is kept yet |
| Retailer metadata (ratings, shipping speed, return policies) | ❌ | Listings store seller, price, condition, and link only |

### User Interface

| Feature | Status | Notes |
|---|---|---|
| Search page with results table | ✅ | Results appear right away and each edition's price fills in as it is checked |
| Book prices page (side-by-side store comparison) | ✅ | `/book/<isbn>`: every store's price for one edition, with when prices were last checked |
| Book details (cover, description, reviews) | ❌ | Book pages show title, author, and prices only |

### Infrastructure

| Feature | Status | Notes |
|---|---|---|
| Database | ✅ | SQLite (`data/books.db`): `books` (ISBN, title, author, views, last checked) and `listings` (seller, price, condition, link, source, amount sold) |
| Caching | 🟡 | Stored prices are reused until they get old; there is no separate cache layer |
| CI/CD pipeline | ✅ | GitHub Actions: ruff lint, pytest (470 tests passing), Docker build check, deploy to staging from `feature` and to production from `main` on Render |
| Per-environment settings | ✅ | `book-aid/config/` holds dev, staging, and production settings |

### Security and Compliance

| Feature | Status | Notes |
|---|---|---|
| Polite scraping | ✅ | Every request follows robots.txt, waits between requests to the same site, and has a timeout, a size limit, and HTTPS only |
| Compliance with store terms | ✅ | Each store's terms were reviewed before turning it on; reviews are recorded in `stores.json` |
| CWE-547 (no hard-coded security constants) | ✅ | Limits live in config files; a test checks every file of the app. See `book-aid/docs/SECURITY_CONSTANTS.md` |
| CWE-79 (cross-site scripting) | ✅ | Covered by `book-aid/tests/test_cwe79_xss.py` |
| Rate limiting for visitors to the site | ❌ | Requests the app sends out are rate limited; requests coming in to the site are not |

## Architecture

The repository is laid out as follows:

- `book-aid/` – The Flask web app
  - `app.py` – Web pages and API routes
  - `scraper/` – Scraper component: looks up editions and checks store prices (store list in `scraper/stores.json`)
  - `price_sort.py` – PriceSort component: orders results by price
  - `book_search.py`, `book_keyword_filter.py` – Book search and keyword filtering
  - `database.py` – SQLite storage for prices
  - `security_settings.py`, `config/` – Per-environment settings (CWE-547)
  - `templates/` – HTML pages
  - `tests/` – Tests run by CI (pytest)
  - `docs/` – Component and security notes
- `unit-tests/` – Individual unit test files for project components
- `.github/workflows/ci-cd.yml` – CI/CD pipeline (lint, test, Docker build, deploy)
- `render.yaml` – Render deployment for production and staging

Branching follows a GitFlow structure:

- `main` – Completed sprints for deployment
- `feature` – Active development
- `release` – Preparing and merging features to complete sprints
- `hotfix` – Emergency fixes

## Setup and Installation

### Requirements

Install the following before running the application:

- [Git](https://git-scm.com/downloads)
- [Python 3.12 or newer](https://www.python.org/downloads/)

No API keys are required. Prices come from Google Books and any stores enabled in `book-aid/scraper/stores.json`; eBay is added if `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET` are set.

**Windows users:** Use `python` instead of `python3` in the commands below.

### 1. Clone the Repository

Open a terminal and run:

```bash
git clone https://github.com/marshall-barnett/cs3203fall2026.git
cd cs3203fall2026
git checkout feature
```

### 2. Install Application Dependencies

Navigate to the application folder and install the required dependencies:

```bash
cd book-aid
pip install -r requirements.txt
```

To install development and testing tools:

```bash
pip install -r requirements-dev.txt
```

### 3. Run the Website

From inside the `book-aid/` directory:

```bash
python3 app.py
```

Open the following addresses in your browser:

- Search page: http://localhost:5000/
- Book prices page: http://localhost:5000/book/9780547928227
- API search: http://localhost:5000/api/search?q=dune
- API prices: http://localhost:5000/api/prices/9780547928227
- Health check: http://localhost:5000/health

### 4. Run Application Checks

From inside the `book-aid/` directory:

```bash
ruff check .
pytest -v
```

Optional Docker commands:

```bash
docker build -t book-aid .
docker run -p 8000:8000 book-aid
```

### 5. How Prices Are Found (Scraper and PriceSort components)

Search for a book on the site, pick an edition, and the book page shows its current price at every store in the registry, cheapest first. Prices are stored in a SQLite database (`data/books.db`) and re-checked automatically when they get old. The same works from the command line, inside `book-aid/`:

```bash
python -m scraper find "calculus stewart"     # matching editions and their ISBNs
python -m scraper prices 9780547928227        # check every store now for one ISBN
python -m scraper refresh                     # re-check popular books with old prices
```

See [docs/SCRAPER_AND_PRICESORT.md](book-aid/docs/SCRAPER_AND_PRICESORT.md) for the store registry, adding stores, eBay keys and deployment notes, and [docs/SECURITY_CONSTANTS.md](book-aid/docs/SECURITY_CONSTANTS.md) for how both components handle CWE-547.

## Running Unit Tests

Unit tests are located in the repository's `unit-tests/` directory. CI runs them on every push together with `book-aid/tests/` (see `testpaths` in `book-aid/pyproject.toml`), so every member's tests count toward the build passing. To run everything the way CI does: `cd book-aid && pytest -v`.

### 1. Navigate to the Unit Tests Folder

From the repository root:

```bash
cd unit-tests
```

### 2. Test Data

`unit-tests/books.csv` is included, so tests that read the book listings CSV work without copying anything.

### 3. Run All Unit Tests

```bash
PYTHONPATH=../book-aid python3 -m unittest discover -v
```

This command discovers and executes the unit tests in the `unit-tests/` directory.

### 4. Run an Individual Unit Test

To execute the Book Keyword Filter unit tests specifically:

```bash
PYTHONPATH=../book-aid python3 -m unittest test_book_keyword_filter -v
```

The test suite checks valid searches, searches with no matching results, empty inputs, duplicate results, extra spaces, capitalization, and single-book inputs.

A successful execution displays the test results followed by:

```text
Ran 8 tests

OK
```

### Unit Test Repository Links

Each student must provide a direct GitHub URL to their individual unit test file or test suite.

**Book Keyword Filter – Individual Unit Test:**

https://github.com/marshall-barnett/cs3203fall2026/blob/feature/unit-tests/test_book_keyword_filter.py

**PriceSort – Individual Unit Test (Marshall Barnett):**

https://github.com/marshall-barnett/cs3203fall2026/blob/feature/unit-tests/test_price_sort.py

Students should provide their direct test-file URLs in the appropriate Code Review Form or activity submission.

## Ticket 5: Sprint 1 Code Review 1-2

**Objective:** Conduct a peer code review focusing on unit tests and the corresponding code functionality.

### Developer Preparation

1. Ensure the project repository includes a README with clear setup instructions.
2. The README must explain how to:
   - Clone the repository.
   - Install the required platforms and dependencies.
   - Run the application, where applicable.
   - Execute the unit tests.
3. Each student must provide a direct URL link to their individual unit test file or test suite in the repository.
4. Provide the test-file URL in the designated activity spreadsheet by inserting a hyperlink into the appropriate cell.

### Peer Code Review

The reviewer should:

1. Access the developer's unit test repository.
2. Execute the unit tests.
3. Review the test results and corresponding code functionality.
4. Document the Pass/Fail results and provide feedback using the Code Review Form.

## Development Workflow

The project follows a five-sprint release plan (September 11 – November 19, 2026). Tasks and ownership are defined in the Scrum plan.

Current components and owners:

- PriceSort and the web scraper – Marshall Barnett
- BookFilter (search bar and results) – Mohammad Mian
- BookRecommender (best sellers and recommendations page) – Daouda Tandian
- Book page "You might also like" recommender – Ford Youngdahl
- Amount Sold – added by `ViaTaylorM`

## Sprint Summary

### Sprint 1 – Price Aggregation and Search
- Book search engine
- Retailer scraping
- API integration
- Price normalization

### Sprint 2 – Comparison and Insights
- Best-price algorithm
- Price history
- Retailer metadata

### Sprint 3 – UI/UX
- Search UI
- Comparison table
- Book details page

### Sprint 4 – Infrastructure
- Database schema
- Caching layer
- CI/CD pipeline

### Sprint 5 – Security and Compliance
- Rate limiting
- Data compliance

## Contributing

1. Create a feature branch:

```bash
git checkout -b feature/<your-feature>
```

2. Commit your changes:

```bash
git add <file>
git commit -m "Describe your changes"
```

3. Push your branch:

```bash
git push origin <your-branch>
```

4. Open a pull request for review.
