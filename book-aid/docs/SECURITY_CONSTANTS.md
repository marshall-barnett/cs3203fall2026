# CWE-547: Security Constants in the Scraper and PriceSort

**Author:** Marshall Barnett (Group G) · **Weakness:** [CWE-547: Use of Hard-coded, Security-relevant Constants](https://cwe.mitre.org/data/definitions/547.html)

## What CWE-547 is

CWE-547 happens when a security-relevant value, such as a timeout, a size limit or an input-length limit, is written into the code as a bare number instead of a named setting. It is an **indirect** weakness: the number by itself can't be exploited, but it makes later mistakes likely.

- **Inconsistency:** the same value is copied into several places. Someone changes one copy and misses another, so two parts of the app enforce different rules.
- **Opacity:** a reviewer sees `timeout=10` or `len(x) > 255` and can't tell whether it is policy, a guess or a typo, so it never gets audited.

It is different from **CWE-798** (hard-coded *secrets* such as passwords or API keys), which is a disclosure problem. CWE-547 is about *settings*, and the problem is maintainability and consistent enforcement.

## Where it would have appeared in these components

A web scraper and a search component are full of security-relevant numbers:

| Value | Why it matters for security | Where it is used |
|---|---|---|
| Request timeout | Stops a slow or malicious site from hanging the scraper (denial of service) | `scraper/fetcher.py` |
| Delay between requests to one site | Keeps us from overloading a store and getting blocked | `scraper/fetcher.py` |
| Maximum response size | Stops a huge page from exhausting memory | `scraper/fetcher.py` |
| Maximum redirects | Stops redirect loops | `scraper/fetcher.py` |
| Results kept per source | Bounds how much untrusted data enters the database | `scraper/service.py`, sources |
| Editions per search | Bounds how much each visitor's search can make us fetch | `scraper/catalog.py` |
| Parallel requests | Caps how many connections one page view can open at once | `scraper/service.py` |
| Time budget per check | Stops slow stores from tying up the web server (denial of service) | `scraper/service.py` |
| Refresh age and batch size | Limit how often we contact stores, so we aren't blocked or abusive | `scraper/service.py`, `database.py` |
| Maximum keyword length | Input validation; every place that accepts a search must apply the same rule | `validation.py` |
| Allowed URL schemes | Stops `file://` or other schemes being fetched | `scraper/fetcher.py` |
| Obey robots.txt | Respects each site's rules for bots | `scraper/fetcher.py` |

The keyword limit shows the danger well. If one part of the app checked `len(keyword) > 255` and another checked `> 200`, a keyword could pass one check and fail the other. Here, every check calls the same `validate_keyword()`, which reads one setting. PriceSort's price checks likewise go through the shared `validate_price()`.

## How the code follows CWE-547

1. **One named source of truth.** Every value above is a field of `SecurityPolicy` in `security_settings.py`. No other file contains these numbers.
2. **Values live in config, per environment.** `config/dev.json`, `config/staging.json` and `config/production.json` hold the values. `BOOKAID_ENV` picks the file (default `dev`). Production allows only `https`.
3. **Environment overrides without code changes.** Any setting can be changed at deploy time, e.g. `BOOKAID_REQUEST_TIMEOUT_SECONDS=5`.
4. **Hard limits enforced in code.** `LIMITS` in `security_settings.py` sets a safe floor and ceiling for each number. A config file or variable outside the range stops the app at startup with `InvalidPolicyError`, so security can never be weakened by accident (this also guards against CWE-1188, insecure defaults).
5. **Automated check in CI.** `tests/test_cwe547_no_magic_numbers.py` parses every scraper, PriceSort and website file and fails the build if it finds a number other than 0 or 1 that isn't a named `UPPER_CASE` constant. It runs on every push with the rest of `pytest`. (It caught a bare `404` in `app.py` during development, which is now the named `NOT_FOUND`.)
6. **Tests prove the settings are really used.** For example, `test_changing_the_policy_changes_the_wait` doubles the delay setting and checks that the fetcher waits twice as long, and the keyword-length tests read `policy.max_keyword_length` instead of repeating 255.

## Settings reference

| Setting | dev | staging | production | Safe range |
|---|---|---|---|---|
| `request_timeout_seconds` | 10 | 10 | 8 | 1–30 |
| `min_seconds_between_requests` | 2 | 2 | 3 | 1–60 |
| `max_response_bytes` | 2,000,000 | 2,000,000 | 2,000,000 | 10,000–5,000,000 |
| `max_redirects` | 3 | 3 | 3 | 0–5 |
| `max_results_per_source` | 20 | 20 | 20 | 1–40 |
| `max_keyword_length` | 255 | 255 | 255 | 1–255 |
| `max_editions_per_search` | 10 | 10 | 10 | 1–20 |
| `max_parallel_requests` | 8 | 8 | 8 | 1–16 |
| `search_time_budget_seconds` | 12 | 12 | 12 | 3–60 |
| `refresh_after_minutes` | 180 | 180 | 360 | 15–10,080 |
| `refresh_batch_size` | 25 | 25 | 25 | 1–200 |
| `respect_robots_txt` | true | true | true | — |
| `allowed_url_schemes` | https, http | https | https | subset of https, http |
| `user_agent` | identifies the bot and links to the repo | same | same | must not be empty |

## Changing a setting

1. Edit the value in the `config/*.json` file(s) and open a pull request into `feature`.
2. CI checks that every config file still loads and is inside the safe range, then runs all tests.
3. A teammate approves (branch protection requires one approval and passing checks).
4. To add a **new** setting: add a field to `SecurityPolicy`, add it to all three config files, add a range to `LIMITS` if it is a number, add a test, and add a row to the table above.
5. Roll back with `git revert`.

## Other security measures in these components

- **SQL injection (CWE-89):** every database query uses `?` placeholders. `test_text_that_looks_like_sql_is_stored_as_plain_text` proves scraped text can't change the SQL.
- **Cross-site scripting (CWE-79):** templates escape all store text, and `safe_link()` drops any store link that isn't `http(s)` (such as `javascript:`) before it is saved.
- **No secrets in the code (CWE-798):** the Google Books key and eBay keys are read only from the `GOOGLE_BOOKS_API_KEY`, `EBAY_CLIENT_ID` and `EBAY_CLIENT_SECRET` environment variables (Render or GitHub secrets), never from `config/*.json`. Settings and secrets are kept apart on purpose: settings are reviewed in pull requests, secrets never appear in the repo.
- **Polite scraping:** robots.txt is obeyed for every scraped page, requests are rate-limited per site, and the bot identifies itself in its User-Agent.
