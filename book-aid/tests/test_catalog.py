"""Unit tests for turning a search into editions (scraper/catalog.py)."""

import json

from fakes import FakeFetcher, fixture_text

from listing import BookRef
from scraper.catalog import BookCatalog
from scraper.fetcher import FetchError

GOOGLE = "https://www.googleapis.com/"
OPEN_LIBRARY = "https://openlibrary.org/"


def test_title_search_returns_editions_with_isbns(policy):
    catalog = BookCatalog(FakeFetcher({GOOGLE: fixture_text("google_books.json")}), policy)
    assert [book.isbn for book in catalog.find("dune")] == ["9780441172719", "9780340960196"]


def test_isbn_search_asks_google_for_that_isbn(policy):
    fetcher = FakeFetcher({GOOGLE: fixture_text("google_hobbit.json")})
    BookCatalog(fetcher, policy).find("0-547-92822-X")
    assert "q=isbn%3A9780547928227" in fetcher.urls[0]


def test_open_library_is_used_when_google_finds_nothing(policy):
    fetcher = FakeFetcher({GOOGLE: "{}", OPEN_LIBRARY: fixture_text("open_library.json")})
    assert BookCatalog(fetcher, policy).find("dune") == [BookRef("9780441172719", "Dune", "Frank Herbert")]


def test_open_library_is_used_when_google_fails(policy):
    class GoogleDown(FakeFetcher):
        def get_text(self, url, is_official_api=False, headers=None):
            if url.startswith(GOOGLE):
                raise FetchError("down")
            return super().get_text(url, is_official_api, headers)

    catalog = BookCatalog(GoogleDown({OPEN_LIBRARY: fixture_text("open_library.json")}), policy)
    assert [book.isbn for book in catalog.find("dune")] == ["9780441172719"]


def test_both_catalogs_failing_gives_empty_list(policy):
    assert BookCatalog(FakeFetcher(error=FetchError("down")), policy).find("dune") == []


def test_duplicate_isbns_appear_once_and_results_are_capped(policy):
    item = json.loads(fixture_text("google_hobbit.json"))["items"][0]
    many = {"items": [item] * 3 + json.loads(fixture_text("google_books.json"))["items"] * 10}
    catalog = BookCatalog(FakeFetcher({GOOGLE: json.dumps(many)}), policy)
    books = catalog.find("hobbit")
    assert len({book.isbn for book in books}) == len(books) <= policy.max_editions_per_search


def test_catalog_sends_google_api_key_when_set(policy):
    fetcher = FakeFetcher({GOOGLE: fixture_text("google_books.json")})
    BookCatalog(fetcher, policy, google_api_key="my-key").find("dune")
    assert "key=my-key" in fetcher.urls[0]
