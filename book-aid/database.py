"""SQLite storage for books and their prices across stores.

Two tables:
  books    - one row per edition (keyed by ISBN-13), plus when its prices were
             last checked and how often people look it up
  listings - one row per store offer for a book, replaced on every check

Every query uses "?" placeholders, never string formatting, so scraped text
can't change the SQL (prevents SQL injection, CWE-89).
"""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from listing import BookRef, Listing, sort_by_price

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "books.db"
PATH_VARIABLE = "BOOKAID_DB_PATH"

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    isbn              TEXT PRIMARY KEY,
    title             TEXT NOT NULL DEFAULT '',
    author            TEXT NOT NULL DEFAULT '',
    request_count     INTEGER NOT NULL DEFAULT 0,
    last_requested_at TEXT,
    last_checked_at   TEXT
);
CREATE TABLE IF NOT EXISTS listings (
    id         INTEGER PRIMARY KEY,
    isbn       TEXT NOT NULL REFERENCES books(isbn),
    seller     TEXT NOT NULL,
    price      REAL NOT NULL,
    condition  TEXT NOT NULL,
    url        TEXT NOT NULL DEFAULT '',
    source     TEXT NOT NULL,
    scraped_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS listings_by_isbn ON listings (isbn, source);
"""

SAVE_BOOK = """
INSERT INTO books (isbn, title, author) VALUES (?, ?, ?)
ON CONFLICT (isbn) DO UPDATE SET
    title = CASE WHEN excluded.title != '' THEN excluded.title ELSE books.title END,
    author = CASE WHEN excluded.author != '' THEN excluded.author ELSE books.author END
"""
GET_BOOK = "SELECT isbn, title, author FROM books WHERE isbn = ?"
RECORD_REQUEST = "UPDATE books SET request_count = request_count + 1, last_requested_at = ? WHERE isbn = ?"
MARK_CHECKED = "UPDATE books SET last_checked_at = ? WHERE isbn = ?"
LAST_CHECKED = "SELECT last_checked_at FROM books WHERE isbn = ?"
DELETE_SOURCE_LISTINGS = "DELETE FROM listings WHERE isbn = ? AND source = ?"
INSERT_LISTING = """
INSERT INTO listings (isbn, seller, price, condition, url, source, scraped_at) VALUES (?, ?, ?, ?, ?, ?, ?)
"""
LISTING_COLUMNS = "b.title, b.author, l.isbn, l.seller, l.price, l.condition, l.url, l.source"
LISTINGS_FOR_BOOK = f"SELECT {LISTING_COLUMNS} FROM listings l JOIN books b ON b.isbn = l.isbn WHERE l.isbn = ?"
ALL_LISTINGS = f"SELECT {LISTING_COLUMNS} FROM listings l JOIN books b ON b.isbn = l.isbn"
CHEAPEST_PRICE = "SELECT MIN(price) FROM listings WHERE isbn = ?"
BOOKS_TO_REFRESH = """
SELECT isbn, title, author FROM books
WHERE request_count > 0 AND (last_checked_at IS NULL OR last_checked_at < ?)
ORDER BY request_count DESC, last_requested_at DESC
LIMIT ?
"""


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class ListingRepository:
    """Saves books and prices, and answers "how fresh are these prices?"."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.environ.get(PATH_VARIABLE, DEFAULT_PATH))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._transaction() as connection:
            connection.executescript(SCHEMA)

    # Books

    def save_book(self, book: BookRef) -> None:
        """Add the edition, or fill in a title/author it was missing."""
        with self._transaction() as connection:
            connection.execute(SAVE_BOOK, (book.isbn, book.title, book.author))

    def book(self, isbn: str) -> BookRef | None:
        row = self._fetch_one(GET_BOOK, (isbn,))
        return BookRef(*row) if row else None

    def record_request(self, isbn: str) -> None:
        """Count a visitor looking at this book (popular books get refreshed first)."""
        with self._transaction() as connection:
            connection.execute(RECORD_REQUEST, (now_utc().isoformat(), isbn))

    def last_checked_at(self, isbn: str) -> datetime | None:
        row = self._fetch_one(LAST_CHECKED, (isbn,))
        return datetime.fromisoformat(row[0]) if row and row[0] else None

    def books_to_refresh(self, checked_before: datetime, limit: int) -> list[BookRef]:
        """Books people have looked at whose prices were last checked before the cutoff."""
        with closing(self._connect()) as connection:
            rows = connection.execute(BOOKS_TO_REFRESH, (checked_before.isoformat(), limit)).fetchall()
        return [BookRef(*row) for row in rows]

    # Prices

    def replace_listings(self, isbn: str, source: str, listings) -> None:
        """Swap one store's old prices for this book with what it shows now."""
        scraped_at = now_utc().isoformat()
        rows = [_listing_row(isbn, listing, source, scraped_at) for listing in listings]
        with self._transaction() as connection:
            connection.execute(DELETE_SOURCE_LISTINGS, (isbn, source))
            connection.executemany(INSERT_LISTING, rows)

    def mark_checked(self, isbn: str) -> None:
        with self._transaction() as connection:
            connection.execute(MARK_CHECKED, (now_utc().isoformat(), isbn))

    def listings_for(self, isbn: str) -> list[Listing]:
        """Every stored price for this book, cheapest first."""
        return self._listings(LISTINGS_FOR_BOOK, (isbn,))

    def all_listings(self) -> list[Listing]:
        """Every stored price for every book, cheapest first."""
        return self._listings(ALL_LISTINGS, ())

    def cheapest_price(self, isbn: str) -> float | None:
        row = self._fetch_one(CHEAPEST_PRICE, (isbn,))
        return row[0] if row else None

    # Helpers

    def _listings(self, query: str, params: tuple) -> list[Listing]:
        with closing(self._connect()) as connection:
            return sort_by_price(Listing(*row) for row in connection.execute(query, params))

    def _fetch_one(self, query: str, params: tuple):
        with closing(self._connect()) as connection:
            return connection.execute(query, params).fetchone()

    def _transaction(self):
        return _Transaction(self._connect())

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)


class _Transaction:
    """Commits on success, rolls back on error, and always closes the connection."""

    def __init__(self, connection: sqlite3.Connection):
        self._connection = connection

    def __enter__(self) -> sqlite3.Connection:
        return self._connection.__enter__()

    def __exit__(self, *error):
        try:
            return self._connection.__exit__(*error)
        finally:
            self._connection.close()


def _listing_row(isbn: str, listing: Listing, source: str, scraped_at: str) -> tuple:
    return (isbn, listing.seller, listing.price, listing.condition, listing.url, source, scraped_at)
