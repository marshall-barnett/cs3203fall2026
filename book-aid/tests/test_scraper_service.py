"""Unit tests for running a search across all sources (scraper/service.py)."""

import pytest

from database import ListingRepository
from listing import Listing
from scraper.fetcher import FetchError
from scraper.service import BookScraper


class StubSource:
    def __init__(self, name, listings=(), error=None):
        self.name = name
        self.listings = list(listings)
        self.error = error
        self.queries = []

    def search(self, query):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.listings


def book(price, seller="Store"):
    return Listing("Dune", "Frank Herbert", "9780441172719", seller, price)


@pytest.fixture
def repository(tmp_path):
    return ListingRepository(tmp_path / "books.db")


def test_results_from_all_sources_are_merged_cheapest_first(repository, policy):
    sources = [StubSource("A", [book(12.5, "A")]), StubSource("B", [book(9.99, "B")])]
    assert [listing.price for listing in BookScraper(sources, repository, policy).search("dune")] == [9.99, 12.5]


def test_results_are_saved_to_the_database(repository, policy):
    BookScraper([StubSource("A", [book(12.5)])], repository, policy).search("dune")
    assert [listing.price for listing in repository.all_listings()] == [12.5]


@pytest.mark.parametrize("error", [FetchError("down"), ValueError("bad json"), KeyError("price")])
def test_a_failing_source_is_skipped_and_the_rest_still_work(repository, policy, error):
    sources = [StubSource("Broken", error=error), StubSource("Working", [book(9.99)])]
    assert [listing.price for listing in BookScraper(sources, repository, policy).search("dune")] == [9.99]


def test_all_sources_failing_gives_empty_list_not_a_crash(repository, policy):
    sources = [StubSource("A", error=FetchError("down")), StubSource("B", error=FetchError("down"))]
    assert BookScraper(sources, repository, policy).search("dune") == []


def test_each_source_is_capped_by_the_policy(repository, policy):
    many = [book(float(price)) for price in range(policy.max_results_per_source + 5)]
    results = BookScraper([StubSource("A", many)], repository, policy).search("dune")
    assert len(results) == policy.max_results_per_source


def test_query_is_cleaned_before_sources_see_it(repository, policy):
    source = StubSource("A")
    BookScraper([source], repository, policy).search("  DUNE  ")
    assert source.queries == ["dune"]


@pytest.mark.parametrize("query, error", [("", ValueError), (42, TypeError)])
def test_bad_queries_are_rejected_before_any_site_is_contacted(repository, policy, query, error):
    source = StubSource("A")
    with pytest.raises(error):
        BookScraper([source], repository, policy).search(query)
    assert source.queries == []
