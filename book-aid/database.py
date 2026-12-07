"""SQLite storage for books and their prices across stores.

Two tables:
  books    - one row per edition (keyed by ISBN-13), plus when its prices were
             last checked and how often people look it up
  listings - one row per store offer for a book, replaced on every check

Every query uses "?" placeholders, never string formatting, so scraped text
can't change the SQL (prevents SQL injection, CWE-89).

The scraper is the only component that WRITES here (save_book, replace_listings,
mark_checked, record_request). Other components only READ, through:
  load_books()        every stored price as rows shaped like books.csv
                      (title, author, isbn, seller, price), so code written
                      for the CSV works unchanged
  popular_books(n)    the most-viewed editions (for the "Popular books" list)
  listings_for(isbn)  one edition's prices

This module returns prices in the order they were saved. Putting them in price
order is PriceSort's job (price_sort.py), so there is one sorting rule.
"""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from listing import AMOUNT_SOLD_NOT_FOUND, BookRef, Listing

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "books.db"
PATH_VARIABLE = "BOOKAID_DB_PATH"

SCHEMA = f"""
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
    scraped_at TEXT NOT NULL,
    amount_sold TEXT NOT NULL DEFAULT '{AMOUNT_SOLD_NOT_FOUND}'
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
SET_AMOUNT_SOLD = "UPDATE listings SET amount_sold = ? WHERE isbn = ? AND url = ?"
LISTING_COLUMN_NAMES = "PRAGMA table_info(listings)"
ADD_AMOUNT_SOLD = f"ALTER TABLE listings ADD COLUMN amount_sold TEXT NOT NULL DEFAULT '{AMOUNT_SOLD_NOT_FOUND}'"
MARK_CHECKED = "UPDATE books SET last_checked_at = ? WHERE isbn = ?"
LAST_CHECKED = "SELECT last_checked_at FROM books WHERE isbn = ?"
DELETE_SOURCE_LISTINGS = "DELETE FROM listings WHERE isbn = ? AND source = ?"
INSERT_LISTING = """
INSERT INTO listings (isbn, seller, price, condition, url, source, scraped_at, amount_sold)
VALUES (?, ?, ?, ?, ?, ?, ?, ?)
"""
LISTING_COLUMNS = "b.title, b.author, l.isbn, l.seller, l.price, l.condition, l.url, l.source, l.amount_sold"
LISTING_TABLES = "listings l JOIN books b ON b.isbn = l.isbn"
LISTINGS_FOR_BOOK = f"SELECT {LISTING_COLUMNS} FROM {LISTING_TABLES} WHERE l.isbn = ? ORDER BY l.id"
ALL_LISTINGS = f"SELECT {LISTING_COLUMNS} FROM {LISTING_TABLES} ORDER BY l.id"
POPULAR_BOOKS = """
SELECT isbn, title, author FROM books
WHERE request_count > 0
ORDER BY request_count DESC, last_requested_at DESC
LIMIT ?
"""
# The columns of books.csv, in the same order, for load_books().
CSV_COLUMNS = ("title", "author", "isbn", "seller", "price")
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
            _add_missing_columns(connection)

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

    def popular_books(self, limit: int) -> list[BookRef]:
        """The editions people have looked at most, most-viewed first."""
        with closing(self._connect()) as connection:
            rows = connection.execute(POPULAR_BOOKS, (limit,)).fetchall()
        return [BookRef(*row) for row in rows]

    # Prices

    def replace_listings(self, isbn: str, source: str, listings) -> None:
        """Swap one store's old prices for this book with what it shows now."""
        scraped_at = now_utc().isoformat()
        rows = [_listing_row(isbn, listing, source, scraped_at) for listing in listings]
        with self._transaction() as connection:
            connection.execute(DELETE_SOURCE_LISTINGS, (isbn, source))
            connection.executemany(INSERT_LISTING, rows)

    def save_amount_sold(self, isbn: str, url: str, amount_sold: str) -> None:
        """Remember how many copies the seller page at url says were sold (text, e.g. "1234")."""
        with self._transaction() as connection:
            connection.execute(SET_AMOUNT_SOLD, (amount_sold, isbn, url))

    def mark_checked(self, isbn: str) -> None:
        with self._transaction() as connection:
            connection.execute(MARK_CHECKED, (now_utc().isoformat(), isbn))

    def listings_for(self, isbn: str) -> list[Listing]:
        """Every stored price for this book, in the order they were saved."""
        return self._listings(LISTINGS_FOR_BOOK, (isbn,))

    def all_listings(self) -> list[Listing]:
        """Every stored price for every book, in the order they were saved."""
        return self._listings(ALL_LISTINGS, ())

    def load_books(self) -> list[dict]:
        """Every stored price as a books.csv-style row: title, author, isbn, seller, price.

        Same shape as book_search.load_books() returns for the CSV, so code
        written for books.csv can read the scraper's results instead.
        """
        return [{column: getattr(listing, column) for column in CSV_COLUMNS} for listing in self.all_listings()]

    # Helpers

    def _listings(self, query: str, params: tuple) -> list[Listing]:
        with closing(self._connect()) as connection:
            return [Listing(*row) for row in connection.execute(query, params)]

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


def _add_missing_columns(connection: sqlite3.Connection) -> None:
    """Databases made before amount_sold existed get the column once, keeping their rows."""
    names = {column[1] for column in connection.execute(LISTING_COLUMN_NAMES)}
    if "amount_sold" not in names:
        connection.execute(ADD_AMOUNT_SOLD)


def _listing_row(isbn: str, listing: Listing, source: str, scraped_at: str) -> tuple:
    return (
        isbn,
        listing.seller,
        listing.price,
        listing.condition,
        listing.url,
        source,
        scraped_at,
        listing.amount_sold,
    )
