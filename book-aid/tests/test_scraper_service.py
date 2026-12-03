"""Unit tests for finding books and keeping prices fresh (scraper/service.py)."""

import threading
import time
from dataclasses import replace

import pytest
from fakes import HOBBIT

from database import ListingRepository
from listing import BookRef, Listing
from scraper.fetcher import FetchError
from scraper.service import PriceService


class StubCatalog:
    def __init__(self, books=()):
        self.books = list(books)
        self.queries = []

    def find(self, query):
        self.queries.append(query)
        return self.books


class StubSource:
    def __init__(self, name, prices=(), error=None, delay=0.0):
        self.name = name
        self.prices = list(prices)
        self.error = error
        self.delay = delay
        self.lookups = []

    def lookup(self, book):
        self.lookups.append(book.isbn)
        if self.delay:
            time.sleep(self.delay)
        if self.error:
            raise self.error
        return [
            Listing(book.title, book.author, book.isbn, self.name, price, "used", "", self.name)
            for price in self.prices
        ]


@pytest.fixture
def repository(tmp_path):
    return ListingRepository(tmp_path / "books.db")


def make_service(repository, policy, sources, catalog=None):
    return PriceService(catalog or StubCatalog([HOBBIT]), sources, repository, policy)


def prices(listings):
    return [listing.price for listing in listings]


# Finding books


def test_find_books_cleans_the_query_and_remembers_the_editions(repository, policy):
    catalog = StubCatalog([HOBBIT])
    found = make_service(repository, policy, [], catalog).find_books("  The HOBBIT ")
    assert found == [HOBBIT]
    assert catalog.queries == ["the hobbit"]
    assert repository.book(HOBBIT.isbn) == HOBBIT


@pytest.mark.parametrize("query, error", [("", ValueError), (42, TypeError)])
def test_bad_queries_are_rejected_before_any_lookup(repository, policy, query, error):
    catalog = StubCatalog()
    with pytest.raises(error):
        make_service(repository, policy, [], catalog).find_books(query)
    assert catalog.queries == []


# Prices for one book


def test_first_visit_checks_every_store_and_merges_cheapest_first(repository, policy):
    sources = [StubSource("A", [12.5]), StubSource("B", [9.99, 15.0])]
    assert prices(make_service(repository, policy, sources).prices_for(HOBBIT.isbn)) == [9.99, 12.5, 15.0]


def test_isbn_10_and_dashes_are_accepted(repository, policy):
    source = StubSource("A", [5.0])
    make_service(repository, policy, [source]).prices_for("0-547-92822-X")
    assert source.lookups == [HOBBIT.isbn]


def test_invalid_isbn_is_rejected(repository, policy):
    with pytest.raises(ValueError):
        make_service(repository, policy, [StubSource("A")]).prices_for("not-an-isbn")


def test_fresh_prices_are_served_from_the_database(repository, policy):
    source = StubSource("A", [5.0])
    service = make_service(repository, policy, [source])
    service.prices_for(HOBBIT.isbn)
    service.prices_for(HOBBIT.isbn)
    assert source.lookups == [HOBBIT.isbn]


def test_stale_prices_are_checked_again(repository, policy):
    source = StubSource("A", [5.0])
    service = make_service(repository, replace(policy, refresh_after_minutes=0), [source])
    service.prices_for(HOBBIT.isbn)
    service.prices_for(HOBBIT.isbn)
    assert source.lookups == [HOBBIT.isbn, HOBBIT.isbn]


def test_force_refresh_checks_even_when_fresh(repository, policy):
    source = StubSource("A", [5.0])
    service = make_service(repository, policy, [source])
    service.prices_for(HOBBIT.isbn)
    service.prices_for(HOBBIT.isbn, force_refresh=True)
    assert len(source.lookups) == 2


def test_a_book_with_no_prices_anywhere_is_not_rechecked_on_every_visit(repository, policy):
    source = StubSource("A", [])
    service = make_service(repository, policy, [source])
    assert service.prices_for(HOBBIT.isbn) == []
    service.prices_for(HOBBIT.isbn)
    assert source.lookups == [HOBBIT.isbn]


@pytest.mark.parametrize("error", [FetchError("down"), ValueError("bad json"), KeyError("price")])
def test_a_failing_store_is_skipped_and_keeps_its_old_prices(repository, policy, error):
    flaky = StubSource("Flaky", [7.0])
    service = make_service(repository, policy, [flaky, StubSource("Working", [9.99])])
    service.prices_for(HOBBIT.isbn)
    flaky.error = error
    assert prices(service.prices_for(HOBBIT.isbn, force_refresh=True)) == [7.0, 9.99]


def test_all_stores_failing_gives_empty_list_not_a_crash(repository, policy):
    sources = [StubSource("A", error=FetchError("down")), StubSource("B", error=FetchError("down"))]
    assert make_service(repository, policy, sources).prices_for(HOBBIT.isbn) == []


def test_each_store_is_capped_by_the_policy(repository, policy):
    many = StubSource("A", [float(price) for price in range(policy.max_results_per_source + 5)])
    assert len(make_service(repository, policy, [many]).prices_for(HOBBIT.isbn)) == policy.max_results_per_source


def test_stores_are_checked_at_the_same_time(repository, policy):
    started = []
    barrier = threading.Barrier(3, timeout=2)

    class Waiting(StubSource):
        def lookup(self, book):
            started.append(self.name)
            barrier.wait()  # only passes if all three stores are running at once
            return super().lookup(book)

    sources = [Waiting("A", [1.0]), Waiting("B", [2.0]), Waiting("C", [3.0])]
    assert prices(make_service(repository, policy, sources).prices_for(HOBBIT.isbn)) == [1.0, 2.0, 3.0]


def test_a_store_slower_than_the_time_budget_is_skipped(repository, policy):
    quick_budget = replace(policy, search_time_budget_seconds=0.2)
    sources = [StubSource("Fast", [9.0]), StubSource("Slow", [1.0], delay=1.0)]
    started = time.monotonic()
    result = make_service(repository, quick_budget, sources).prices_for(HOBBIT.isbn)
    assert prices(result) == [9.0]
    assert time.monotonic() - started < 1.0


def test_visits_are_counted_for_the_scheduled_refresh(repository, policy):
    service = make_service(repository, replace(policy, refresh_after_minutes=0), [StubSource("A", [1.0])])
    service.prices_for(HOBBIT.isbn)
    assert repository.books_to_refresh(checked_before=_far_future(), limit=5) == [BookRef(HOBBIT.isbn)]


def test_missing_title_is_filled_in_from_store_listings(repository, policy):
    class Named(StubSource):
        def lookup(self, book):
            return [Listing("The Hobbit", "Tolkien", book.isbn, "A", 5.0, "used", "", "A")]

    service = make_service(repository, policy, [Named("A")])
    service.prices_for(HOBBIT.isbn)
    assert repository.book(HOBBIT.isbn) == BookRef(HOBBIT.isbn, "The Hobbit", "Tolkien")


def test_book_title_is_kept_for_direct_isbn_visits(repository, policy):
    service = make_service(repository, policy, [])
    service.find_books("hobbit")
    assert service.book(HOBBIT.isbn) == HOBBIT
    assert service.book("9780441172719") == BookRef("9780441172719")


# Scheduled refresh


def test_refresh_due_rechecks_viewed_books_with_old_prices(repository, policy):
    source = StubSource("A", [5.0])
    service = make_service(repository, replace(policy, refresh_after_minutes=0), [source])
    service.prices_for(HOBBIT.isbn)
    time.sleep(0.01)
    assert service.refresh_due() == 1
    assert source.lookups == [HOBBIT.isbn, HOBBIT.isbn]


def test_refresh_due_skips_fresh_books(repository, policy):
    source = StubSource("A", [5.0])
    service = make_service(repository, policy, [source])
    service.prices_for(HOBBIT.isbn)
    assert service.refresh_due() == 0


def test_source_names_and_stored_prices(repository, policy):
    sources = [StubSource("A", [4.0]), StubSource("B", [3.0])]
    service = make_service(repository, policy, sources)
    assert service.stored_prices(HOBBIT.isbn) == []
    service.prices_for(HOBBIT.isbn)
    assert service.source_names == ["A", "B"]
    assert prices(service.stored_prices(HOBBIT.isbn)) == [3.0, 4.0]
    assert sources[0].lookups == [HOBBIT.isbn]  # stored_prices itself never checks stores


def _far_future():
    from datetime import datetime, timezone

    return datetime(2100, 1, 1, tzinfo=timezone.utc)


def test_preview_checks_are_not_counted_for_the_scheduled_refresh(repository, policy):
    service = make_service(repository, replace(policy, refresh_after_minutes=0), [StubSource("A", [1.0])])
    service.prices_for(HOBBIT.isbn, count_visit=False)
    assert repository.books_to_refresh(checked_before=_far_future(), limit=5) == []
