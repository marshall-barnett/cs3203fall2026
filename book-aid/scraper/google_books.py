"""Book source: the free Google Books API (no key needed).

Gives new copies sold through Google Play Books, with prices in US dollars.
Using an official API, where one exists, is preferred over scraping HTML.
"""

import json
from urllib.parse import urlencode

from listing import NEW, Listing
from scraper.fetcher import PoliteFetcher
from security_settings import SecurityPolicy

API_URL = "https://www.googleapis.com/books/v1/volumes"
SOURCE_NAME = "Google Books"
SELLER_NAME = "Google Play Books"
FOR_SALE = "FOR_SALE"
CURRENCY = "USD"
COUNTRY = "US"
ISBN_TYPES = ("ISBN_13", "ISBN_10")


class GoogleBooksSource:
    name = SOURCE_NAME

    def __init__(self, fetcher: PoliteFetcher, policy: SecurityPolicy):
        self._fetcher = fetcher
        self._policy = policy

    def search(self, query: str) -> list[Listing]:
        """Listings for books matching the query. Raises FetchError or ValueError on failure."""
        text = self._fetcher.get_text(self._search_url(query), is_official_api=True)
        items = json.loads(text).get("items", [])
        listings = (_to_listing(item) for item in items)
        return [listing for listing in listings if listing is not None]

    def _search_url(self, query: str) -> str:
        params = {"q": query, "maxResults": self._policy.max_results_per_source, "country": COUNTRY}
        return f"{API_URL}?{urlencode(params)}"


def _to_listing(item: dict) -> Listing | None:
    """Turn one API result into a Listing, or None if it isn't for sale in dollars."""
    sale = item.get("saleInfo", {})
    price = sale.get("retailPrice", {})
    if sale.get("saleability") != FOR_SALE or price.get("currencyCode") != CURRENCY:
        return None
    info = item.get("volumeInfo", {})
    return Listing(
        title=info.get("title", "").strip(),
        author=", ".join(info.get("authors", [])),
        isbn=_isbn(info.get("industryIdentifiers", [])),
        seller=SELLER_NAME,
        price=float(price["amount"]),
        condition=NEW,
        url=sale.get("buyLink", ""),
        source=SOURCE_NAME,
    )


def _isbn(identifiers: list[dict]) -> str:
    """The ISBN-13 if there is one, otherwise the ISBN-10, otherwise ''."""
    by_type = {entry.get("type"): entry.get("identifier", "") for entry in identifiers}
    return next((by_type[kind] for kind in ISBN_TYPES if kind in by_type), "")
