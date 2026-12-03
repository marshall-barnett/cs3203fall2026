"""Google Books API.

Used two ways:
  * BookCatalog asks it which editions match what the user typed.
  * GoogleBooksSource asks it for the Google Play Books price of one ISBN.

Requests without a key share one small quota with everyone else on the
internet and often get HTTP 429 (too many requests). A free personal key from
Google Cloud gives the app its own quota. It is read from the
GOOGLE_BOOKS_API_KEY environment variable, never from code or config (CWE-798).

Using an official API, where one exists, is preferred over scraping HTML.
"""

import json
import os
from urllib.parse import urlencode

from isbn import normalize_isbn
from listing import NEW, BookRef, Listing, safe_link
from scraper.fetcher import PoliteFetcher
from security_settings import SecurityPolicy

API_URL = "https://www.googleapis.com/books/v1/volumes"
SOURCE_NAME = "Google Books"
SELLER_NAME = "Google Play Books"
FOR_SALE = "FOR_SALE"
CURRENCY = "USD"
COUNTRY = "US"
ISBN_QUERY_PREFIX = "isbn:"
API_KEY_VARIABLE = "GOOGLE_BOOKS_API_KEY"


def api_key_from_environment(variables=os.environ) -> str | None:
    """The personal Google Books API key, if one is set."""
    return variables.get(API_KEY_VARIABLE, "").strip() or None


def search_volumes(
    fetcher: PoliteFetcher, query: str, max_results: int, api_key: str | None = None, language: str | None = None
) -> list[dict]:
    """Raw volume results for a query, optionally only books in one language (e.g. "en").

    Raises FetchError or ValueError on failure.
    """
    params = {"q": query, "maxResults": max_results, "country": COUNTRY}
    optional = {"key": api_key, "langRestrict": language}
    params.update({name: value for name, value in optional.items() if value})
    text = fetcher.get_text(f"{API_URL}?{urlencode(params)}", is_official_api=True)
    return json.loads(text).get("items", [])


def volume_to_book(item: dict) -> BookRef | None:
    """The edition a volume describes, or None if it has no valid ISBN."""
    info = item.get("volumeInfo", {})
    isbn = _volume_isbn(info.get("industryIdentifiers", []))
    if isbn is None:
        return None
    return BookRef(isbn=isbn, title=info.get("title", "").strip(), author=", ".join(info.get("authors", [])))


class GoogleBooksSource:
    name = SOURCE_NAME

    def __init__(self, fetcher: PoliteFetcher, policy: SecurityPolicy, api_key: str | None = None):
        self._fetcher = fetcher
        self._policy = policy
        self._api_key = api_key

    def lookup(self, book: BookRef) -> list[Listing]:
        """The Google Play Books price for this ISBN, if it is for sale in dollars."""
        query = ISBN_QUERY_PREFIX + book.isbn
        items = search_volumes(self._fetcher, query, self._policy.max_results_per_source, self._api_key)
        listings = (_to_listing(item, book) for item in items)
        return [listing for listing in listings if listing is not None]


def _to_listing(item: dict, book: BookRef) -> Listing | None:
    price = _dollar_price(item.get("saleInfo", {}))
    found = volume_to_book(item)
    if price is None or not _same_edition(found, book):
        return None
    return Listing(
        title=found.title or book.title,
        author=found.author or book.author,
        isbn=book.isbn,
        seller=SELLER_NAME,
        price=price,
        condition=NEW,
        url=safe_link(item.get("saleInfo", {}).get("buyLink", "")),
        source=SOURCE_NAME,
    )


def _dollar_price(sale: dict) -> float | None:
    """The retail price if the volume is for sale in US dollars."""
    price = sale.get("retailPrice", {})
    on_sale_in_dollars = sale.get("saleability") == FOR_SALE and price.get("currencyCode") == CURRENCY
    return float(price["amount"]) if on_sale_in_dollars else None


def _same_edition(found: BookRef | None, book: BookRef) -> bool:
    return found is not None and found.isbn == book.isbn


def _volume_isbn(identifiers: list[dict]) -> str | None:
    """The first identifier that is a valid ISBN, as ISBN-13."""
    candidates = (normalize_isbn(entry.get("identifier")) for entry in identifiers)
    return next((isbn for isbn in candidates if isbn), None)
