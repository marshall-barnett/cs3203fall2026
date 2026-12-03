"""SQLite storage for scraped book listings.

Two tables:
  books    - one row per book (ISBN, title, author)
  listings - one row per seller's copy of a book, with its latest price

Every query uses "?" placeholders, never string formatting, so scraped text
can't change the SQL (prevents SQL injection, CWE-89).
"""

import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from listing import Listing

DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "books.db"
PATH_VARIABLE = "BOOKAID_DB_PATH"

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id     INTEGER PRIMARY KEY,
    isbn   TEXT NOT NULL DEFAULT '',
    title  TEXT NOT NULL,
    author TEXT NOT NULL DEFAULT '',
    UNIQUE (isbn, title, author)
);
CREATE TABLE IF NOT EXISTS listings (
    id         INTEGER PRIMARY KEY,
    book_id    INTEGER NOT NULL REFERENCES books(id),
    seller     TEXT NOT NULL,
    price      REAL NOT NULL,
    condition  TEXT NOT NULL,
    url        TEXT NOT NULL DEFAULT '',
    source     TEXT NOT NULL DEFAULT '',
    scraped_at TEXT NOT NULL,
    UNIQUE (book_id, seller, url)
);
"""

INSERT_BOOK = "INSERT OR IGNORE INTO books (isbn, title, author) VALUES (?, ?, ?)"
FIND_BOOK = "SELECT id FROM books WHERE isbn = ? AND title = ? AND author = ?"
UPSERT_LISTING = """
INSERT INTO listings (book_id, seller, price, condition, url, source, scraped_at)
VALUES (?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (book_id, seller, url)
DO UPDATE SET price = excluded.price, condition = excluded.condition, scraped_at = excluded.scraped_at
"""
SELECT_LISTINGS = """
SELECT b.title, b.author, b.isbn, l.seller, l.price, l.condition, l.url, l.source
FROM listings l JOIN books b ON b.id = l.book_id
ORDER BY l.price
"""


class ListingRepository:
    """Saves listings and reads them back. Repeat scrapes update the price."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path or os.environ.get(PATH_VARIABLE, DEFAULT_PATH))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            connection.executescript(SCHEMA)

    def save(self, listings) -> int:
        """Store the listings and return how many were written."""
        scraped_at = datetime.now(timezone.utc).isoformat()
        count = 0
        with closing(self._connect()) as connection, connection:
            for listing in listings:
                book_id = self._book_id(connection, listing)
                connection.execute(UPSERT_LISTING, _listing_row(book_id, listing, scraped_at))
                count += 1
        return count

    def all_listings(self) -> list[Listing]:
        """Every stored listing, cheapest first."""
        with closing(self._connect()) as connection:
            return [Listing(*row) for row in connection.execute(SELECT_LISTINGS)]

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    @staticmethod
    def _book_id(connection: sqlite3.Connection, listing: Listing) -> int:
        key = (listing.isbn, listing.title, listing.author)
        connection.execute(INSERT_BOOK, key)
        return connection.execute(FIND_BOOK, key).fetchone()[0]


def _listing_row(book_id: int, listing: Listing, scraped_at: str) -> tuple:
    return (book_id, listing.seller, listing.price, listing.condition, listing.url, listing.source, scraped_at)
