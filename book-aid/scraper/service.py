"""Finds books and keeps their prices up to date across every store.

How a visit works:
  1. find_books("calculus stewart") asks the catalog which editions match.
  2. prices_for(isbn) returns the stored prices for one edition. If they are
     older than the policy's refresh_after_minutes (or there are none yet), it
     first checks every store at the same time, within the policy's time budget.
  3. refresh_due() re-checks the most-viewed books whose prices are getting
     old; run it on a schedule so popular books are fresh before anyone asks.

One failing store never stops a check: its error is logged, its old prices are
kept, and the other stores' new prices are saved. This is the reliability
behaviour from the scraping component's SLA (99% monthly availability).
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as BudgetExceeded
from datetime import timedelta

from database import ListingRepository, now_utc
from isbn import normalize_isbn
from listing import AMOUNT_SOLD_NOT_FOUND, BookRef, Listing
from price_sort import PriceSorting
from scraper.fetcher import FetchError
from security_settings import SecurityPolicy
from validation import validate_keyword

log = logging.getLogger(__name__)

# How many of a book's cheapest listings get their seller page checked for a sales count.
AMOUNT_SOLD_LOOKUPS_PER_BOOK = 5

# Errors a store may raise when it is down, blocks us or sends bad data.
SOURCE_ERRORS = (FetchError, ValueError, KeyError, TypeError)


class PriceService:
    def __init__(self, catalog, sources, repository: ListingRepository, policy: SecurityPolicy, amount_reader=None):
        self._catalog = catalog
        self._sources = list(sources)
        self._repository = repository
        self._policy = policy
        self._amount_reader = amount_reader

    @property
    def source_names(self) -> list[str]:
        return [source.name for source in self._sources]

    def find_books(self, query: str) -> list[BookRef]:
        """Editions matching what the user typed, remembered for later."""
        books = self._catalog.find(validate_keyword(query, self._policy))
        for book in books:
            self._repository.save_book(book)
        return books

    def book(self, isbn: str) -> BookRef:
        """The stored edition, or a bare one with just the ISBN."""
        isbn = _checked_isbn(isbn)
        return self._repository.book(isbn) or BookRef(isbn)

    def prices_for(self, isbn: str, force_refresh: bool = False, count_visit: bool = True) -> list[Listing]:
        """Current prices for one edition, cheapest first, checking stores if they are stale.

        count_visit=False is for previews (the search page filling in prices), so
        they don't make a book look popular to the scheduled refresh.
        """
        book = self.book(isbn)
        self._repository.save_book(book)
        if count_visit:
            self._repository.record_request(book.isbn)
        if force_refresh or self.is_stale(book.isbn):
            self.refresh(book)
        return self.stored_prices(book.isbn)

    def stored_prices(self, isbn: str) -> list[Listing]:
        """Prices already in the database, cheapest first (PriceSort), without checking any store."""
        return PriceSorting().sortListings(self._repository.listings_for(isbn))

    def last_checked_at(self, isbn: str):
        return self._repository.last_checked_at(isbn)

    def is_stale(self, isbn: str) -> bool:
        checked = self._repository.last_checked_at(isbn)
        return checked is None or now_utc() - checked > self._max_age()

    def refresh(self, book: BookRef) -> None:
        """Check every store for this edition and save what each one shows now."""
        results = self._check_all_sources(book)
        for source_name, listings in results.items():
            self._repository.replace_listings(book.isbn, source_name, listings)
        self._repository.save_book(_with_details(book, results))
        self._repository.mark_checked(book.isbn)

    def refresh_due(self) -> int:
        """Re-check the most-viewed books with old prices. Returns how many were checked."""
        books = self._repository.books_to_refresh(now_utc() - self._max_age(), self._policy.refresh_batch_size)
        for book in books:
            self.refresh(book)
            self.refresh_amounts_sold(book.isbn)
        return len(books)

    def refresh_amounts_sold(self, isbn: str) -> None:
        """Read the sales count off the seller pages of the cheapest listings. Skipped without a reader."""
        if self._amount_reader is None:
            return
        for listing in self.stored_prices(isbn)[:AMOUNT_SOLD_LOOKUPS_PER_BOOK]:
            amount = self._amount_reader.amount_sold(listing.url)
            if amount != AMOUNT_SOLD_NOT_FOUND:
                self._repository.save_amount_sold(isbn, listing.url, amount)

    def _max_age(self) -> timedelta:
        return timedelta(minutes=self._policy.refresh_after_minutes)

    def _check_all_sources(self, book: BookRef) -> dict[str, list[Listing]]:
        """{store name: listings} for every store that answered in time."""
        pool = ThreadPoolExecutor(max_workers=self._policy.max_parallel_requests)
        futures = {pool.submit(source.lookup, book): source for source in self._sources}
        try:
            return self._collect(futures)
        finally:
            pool.shutdown(wait=False, cancel_futures=True)  # don't let a slow store hold up the page

    def _collect(self, futures: dict) -> dict[str, list[Listing]]:
        results = {}
        try:
            for future in as_completed(futures, timeout=self._policy.search_time_budget_seconds):
                self._keep_result(results, futures[future], future)
        except BudgetExceeded:
            pending = [futures[future].name for future in futures if not future.done()]
            log.warning("Time budget reached; skipped stores still answering: %s", ", ".join(pending))
        return results

    def _keep_result(self, results: dict, source, future) -> None:
        listings = _result_or_none(future, source)
        if listings is not None:
            results[source.name] = listings[: self._policy.max_results_per_source]


def _result_or_none(future, source) -> list[Listing] | None:
    try:
        return future.result()
    except SOURCE_ERRORS as error:
        log.warning("Skipping %s: %s", source.name, error)
        return None


def _with_details(book: BookRef, results: dict[str, list[Listing]]) -> BookRef:
    """Fill in a missing title/author from the first store listing that has one."""
    named = None if book.title else _first_named(results)
    return BookRef(book.isbn, named.title, named.author) if named else book


def _first_named(results: dict[str, list[Listing]]) -> Listing | None:
    listings = (listing for found in results.values() for listing in found)
    return next((listing for listing in listings if listing.title), None)


def _checked_isbn(isbn: str) -> str:
    normalized = normalize_isbn(isbn)
    if normalized is None:
        raise ValueError(f"{isbn!r} is not a valid ISBN")
    return normalized
