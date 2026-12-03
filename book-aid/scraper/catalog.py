"""Turns what the user typed (title, author, keyword or ISBN) into book editions.

Each edition comes back with its ISBN-13, which is what the stores are checked
with. Google Books is asked first; Open Library is the backup if Google fails
or finds nothing. Both are free official APIs.

English editions are preferred, since the stores compared are US stores:
  * Google Books searches only English books (an exact ISBN search is left alone).
  * Open Library is asked to rank English editions first, works it marks as
    not English are skipped, and when a work lists many ISBNs, one registered
    in an English-speaking country (978-0 or 978-1) is picked over others.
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
OPEN_LIBRARY_FIELDS = "title,author_name,isbn,language,editions,editions.isbn,editions.language"
GOOGLE_LANGUAGE = "en"
OPEN_LIBRARY_LANGUAGE = "eng"
OPEN_LIBRARY_LANGUAGE_PARAM = "en"
# ISBN-13 prefixes for books registered in English-speaking countries.
ENGLISH_ISBN_PREFIXES = ("9780", "9781")
LOOKUP_ERRORS = (FetchError, ValueError, KeyError, TypeError)


class BookCatalog:
    def __init__(self, fetcher: PoliteFetcher, policy: SecurityPolicy, google_api_key: str | None = None):
        self._fetcher = fetcher
        self._policy = policy
        self._google_api_key = google_api_key

    def find(self, query: str) -> list[BookRef]:
        """Editions matching the query, best matches first, one per ISBN."""
        isbn = normalize_isbn(query)
        if isbn:
            books = self._from_google(ISBN_QUERY_PREFIX + isbn) or self._from_open_library(isbn)
        else:
            books = self._from_google(query, GOOGLE_LANGUAGE) or self._from_open_library(query)
        return _english_first(_unique(books))[: self._policy.max_editions_per_search]

    def _from_google(self, query: str, language: str | None = None) -> list[BookRef]:
        limit = self._policy.max_editions_per_search
        try:
            items = search_volumes(self._fetcher, query, limit, self._google_api_key, language)
        except LOOKUP_ERRORS as error:
            log.warning("Google Books lookup failed: %s", error)
            return []
        return [book for book in map(volume_to_book, items) if book is not None]

    def _from_open_library(self, query: str) -> list[BookRef]:
        params = {
            "q": query,
            "fields": OPEN_LIBRARY_FIELDS,
            "limit": self._policy.max_editions_per_search,
            "lang": OPEN_LIBRARY_LANGUAGE_PARAM,
        }
        try:
            text = self._fetcher.get_text(f"{OPEN_LIBRARY_URL}?{urlencode(params)}", is_official_api=True)
            docs = json.loads(text).get("docs", [])
        except LOOKUP_ERRORS as error:
            log.warning("Open Library lookup failed: %s", error)
            return []
        return [book for book in map(_open_library_book, docs) if book is not None]


def _open_library_book(doc: dict) -> BookRef | None:
    isbn = _english_isbn(doc) if _may_be_english(doc) else None
    if isbn is None:
        return None
    return BookRef(isbn=isbn, title=doc.get("title", "").strip(), author=", ".join(doc.get("author_name", [])))


def _may_be_english(doc: dict) -> bool:
    """False only when Open Library lists the work's languages and English isn't one."""
    languages = doc.get("language")
    return not languages or OPEN_LIBRARY_LANGUAGE in languages


def _english_isbn(doc: dict) -> str | None:
    """The best ISBN-13: the matched English edition's, then an English-market one, then any valid one."""
    candidates = [isbn for isbn in map(normalize_isbn, _edition_isbns(doc) + doc.get("isbn", [])) if isbn]
    english = [isbn for isbn in candidates if isbn.startswith(ENGLISH_ISBN_PREFIXES)]
    return next(iter(english + candidates), None)


def _edition_isbns(doc: dict) -> list:
    """ISBNs of the editions Open Library matched to the search, if they are in English."""
    editions = doc.get("editions", {}).get("docs", [])
    english = [edition for edition in editions if OPEN_LIBRARY_LANGUAGE in edition.get("language", [])]
    return [isbn for edition in english for isbn in edition.get("isbn", [])]


def _english_first(books: list[BookRef]) -> list[BookRef]:
    """English-market ISBNs first, otherwise keeping the catalog's own order (sorted() is stable)."""
    return sorted(books, key=lambda book: not book.isbn.startswith(ENGLISH_ISBN_PREFIXES))


def _unique(books: list[BookRef]) -> list[BookRef]:
    seen = {}
    for book in books:
        seen.setdefault(book.isbn, book)
    return list(seen.values())
