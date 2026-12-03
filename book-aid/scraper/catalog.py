"""Turns what the user typed (title, author, keyword or ISBN) into book editions.

Each edition comes back with its ISBN-13, which is what the stores are checked
with. Google Books is asked first; Open Library is the backup if Google fails
or finds nothing. Both are free official APIs.
"""

import json
import logging
from urllib.parse import urlencode

from isbn import normalize_isbn
from listing import BookRef
from scraper.fetcher import FetchError, PoliteFetcher
from scraper.google_books import ISBN_QUERY_PREFIX, search_volumes, volume_to_book
from security_settings import SecurityPolicy

log = logging.getLogger(__name__)

OPEN_LIBRARY_URL = "https://openlibrary.org/search.json"
OPEN_LIBRARY_FIELDS = "title,author_name,isbn"
LOOKUP_ERRORS = (FetchError, ValueError, KeyError, TypeError)


class BookCatalog:
    def __init__(self, fetcher: PoliteFetcher, policy: SecurityPolicy, google_api_key: str | None = None):
        self._fetcher = fetcher
        self._policy = policy
        self._google_api_key = google_api_key

    def find(self, query: str) -> list[BookRef]:
        """Editions matching the query, best matches first, one per ISBN."""
        isbn = normalize_isbn(query)
        api_query = ISBN_QUERY_PREFIX + isbn if isbn else query
        books = self._from_google(api_query) or self._from_open_library(isbn or query)
        return _unique(books)[: self._policy.max_editions_per_search]

    def _from_google(self, query: str) -> list[BookRef]:
        try:
            items = search_volumes(self._fetcher, query, self._policy.max_editions_per_search, self._google_api_key)
        except LOOKUP_ERRORS as error:
            log.warning("Google Books lookup failed: %s", error)
            return []
        return [book for book in map(volume_to_book, items) if book is not None]

    def _from_open_library(self, query: str) -> list[BookRef]:
        params = {"q": query, "fields": OPEN_LIBRARY_FIELDS, "limit": self._policy.max_editions_per_search}
        try:
            text = self._fetcher.get_text(f"{OPEN_LIBRARY_URL}?{urlencode(params)}", is_official_api=True)
            docs = json.loads(text).get("docs", [])
        except LOOKUP_ERRORS as error:
            log.warning("Open Library lookup failed: %s", error)
            return []
        return [book for book in map(_open_library_book, docs) if book is not None]


def _open_library_book(doc: dict) -> BookRef | None:
    isbn = next((found for found in map(normalize_isbn, doc.get("isbn", [])) if found), None)
    if isbn is None:
        return None
    return BookRef(isbn=isbn, title=doc.get("title", "").strip(), author=", ".join(doc.get("author_name", [])))


def _unique(books: list[BookRef]) -> list[BookRef]:
    seen = {}
    for book in books:
        seen.setdefault(book.isbn, book)
    return list(seen.values())
