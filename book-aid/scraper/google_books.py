"""Google Books API.

Used two ways:
  * BookCatalog asks it which editions match what the user typed.
  * GoogleBooksSource asks it for the Google Play Books eBook price of a book.

Google Play sells eBooks, and an eBook usually has its own ISBN, different from
the printed edition's. So GoogleBooksSource first looks for the exact ISBN; if
that edition isn't for sale on Google Play, it looks for the eBook of the same
book (same main title, same author) and shows its price on the printed
edition's page, labelled "eBook".

Requests without a key share one small quota with everyone else on the
internet and often get HTTP 429 (too many requests). A free personal key from
Google Cloud gives the app its own quota. It is read from the
GOOGLE_BOOKS_API_KEY environment variable, never from code or config (CWE-798).

Using an official API, where one exists, is preferred over scraping HTML.
"""

import json
import os
import re
from urllib.parse import urlencode

from isbn import normalize_isbn
from listing import EBOOK, BookRef, Listing, safe_link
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
PAID_EBOOKS_FILTER = "paid-ebooks"
SUBTITLE_SEPARATOR = ":"
# Name words shorter than this are initials ("J. R. R."), too common to tell authors apart.
MIN_NAME_WORD_LENGTH = 2
NOT_WORD_CHARACTERS = re.compile(r"[^a-z0-9]+")


def api_key_from_environment(variables=os.environ) -> str | None:
    """The personal Google Books API key, if one is set."""
    return variables.get(API_KEY_VARIABLE, "").strip() or None


def search_volumes(
    fetcher: PoliteFetcher,
    query: str,
    max_results: int,
    api_key: str | None = None,
    language: str | None = None,
    ebooks_only: bool = False,
) -> list[dict]:
    """Raw volume results for a query, optionally only books in one language (e.g. "en")
    or only eBooks for sale.

    Raises FetchError or ValueError on failure.
    """
    params = {"q": query, "maxResults": max_results, "country": COUNTRY}
    optional = {"key": api_key, "langRestrict": language, "filter": PAID_EBOOKS_FILTER if ebooks_only else None}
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
        """The Google Play eBook price for this book, if one is for sale in dollars.

        The exact ISBN first; otherwise the eBook of the same book (which has
        its own ISBN), found by title and author.
        """
        exact = self._exact_edition(book)
        if exact or not book.title:
            return exact
        return self._ebook_of_same_book(book)

    def _exact_edition(self, book: BookRef) -> list[Listing]:
        query = ISBN_QUERY_PREFIX + book.isbn
        items = search_volumes(self._fetcher, query, self._policy.max_results_per_source, self._api_key)
        listings = (_to_listing(item, book) for item in items if _same_edition(volume_to_book(item), book))
        return [listing for listing in listings if listing is not None]

    def _ebook_of_same_book(self, book: BookRef) -> list[Listing]:
        limit = self._policy.max_results_per_source
        items = search_volumes(self._fetcher, _title_author_query(book), limit, self._api_key, ebooks_only=True)
        listings = (_to_listing(item, book) for item in items if _same_book(item, book))
        return next(([listing] for listing in listings if listing is not None), [])


def _to_listing(item: dict, book: BookRef) -> Listing | None:
    """A Google Play eBook price, stored against the edition the visitor is looking at."""
    price = _dollar_price(item.get("saleInfo", {}))
    if price is None:
        return None
    info = item.get("volumeInfo", {})
    return Listing(
        title=book.title or info.get("title", "").strip(),
        author=book.author or ", ".join(info.get("authors", [])),
        isbn=book.isbn,
        seller=SELLER_NAME,
        price=price,
        condition=EBOOK,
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


def _title_author_query(book: BookRef) -> str:
    """intitle:"the hobbit" inauthor:"tolkien" (the author part only when known)."""
    query = f'intitle:"{_main_title(book.title)}"'
    names = _name_words([book.author])
    return f'{query} inauthor:"{max(sorted(names), key=len)}"' if names else query


def _same_book(item: dict, book: BookRef) -> bool:
    """Same main title (ignoring subtitle, case and punctuation) and, when known, a shared author name.

    Names are compared word by word, so "J.R.R. Tolkien" matches "Tolkien, J. R. R.".
    """
    info = item.get("volumeInfo", {})
    same_title = _main_title(info.get("title", "")) == _main_title(book.title)
    wanted = _name_words([book.author])
    return same_title and (not wanted or bool(wanted & _name_words(info.get("authors", []))))


def _main_title(title: str) -> str:
    """'The Hobbit: Or There and Back Again' -> 'the hobbit'."""
    main = title.split(SUBTITLE_SEPARATOR)[0].lower()
    return NOT_WORD_CHARACTERS.sub(" ", main).strip()


def _name_words(names) -> set[str]:
    """{'tolkien'} for ['J.R.R. Tolkien'] or ['Tolkien, J. R. R.']: every name word except initials."""
    words = (word for name in names for word in NOT_WORD_CHARACTERS.sub(" ", str(name).lower()).split())
    return {word for word in words if len(word) >= MIN_NAME_WORD_LENGTH}


def _volume_isbn(identifiers: list[dict]) -> str | None:
    """The first identifier that is a valid ISBN, as ISBN-13."""
    candidates = (normalize_isbn(entry.get("identifier")) for entry in identifiers)
    return next((isbn for isbn in candidates if isbn), None)
