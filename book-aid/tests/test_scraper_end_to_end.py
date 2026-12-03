"""End-to-end test: search a store, save to SQLite, then sort with PriceSort.

Only the network is faked; every other piece is the real code.
"""

from dataclasses import replace

from fakes import FakeResponse, FakeSession, fixture_text

from database import ListingRepository
from price_sort import from_database
from scraper.fetcher import PoliteFetcher
from scraper.service import BookScraper
from scraper.structured_data import StructuredDataSource

SEARCH_URL = "https://bookstore.example/search?q={query}"


def test_scraped_listings_are_stored_and_sortable(tmp_path, policy):
    session = FakeSession(
        {
            "https://bookstore.example/robots.txt": FakeResponse("User-agent: *\nAllow: /"),
            "https://bookstore.example/search?q=books": FakeResponse(fixture_text("store_search.html")),
        }
    )
    fetcher = PoliteFetcher(replace(policy, min_seconds_between_requests=1), session=session, sleep=lambda _: None)
    repository = ListingRepository(tmp_path / "books.db")
    source = StructuredDataSource("Example Bookstore", SEARCH_URL, fetcher, policy.max_results_per_source)

    BookScraper([source], repository, policy).search("books")

    cheapest = from_database(repository).fetchPrice(15.0)
    assert [(listing.title, listing.price) for listing in cheapest] == [("The Hobbit", 7.25), ("The Hobbit", 10.99)]
