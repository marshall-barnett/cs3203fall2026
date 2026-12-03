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


def open_library_books(policy, fixture="open_library_mixed.json"):
    fetcher = FakeFetcher({GOOGLE: "{}", OPEN_LIBRARY: fixture_text(fixture)})
    return BookCatalog(fetcher, policy).find("the hobbit"), fetcher


def test_google_title_search_is_limited_to_english(policy):
    fetcher = FakeFetcher({GOOGLE: fixture_text("google_books.json")})
    BookCatalog(fetcher, policy).find("dune")
    assert "langRestrict=en" in fetcher.urls[0]


def test_google_isbn_search_is_not_language_limited(policy):
    fetcher = FakeFetcher({GOOGLE: fixture_text("google_hobbit.json")})
    BookCatalog(fetcher, policy).find("9780547928227")
    assert "langRestrict" not in fetcher.urls[0]


def test_open_library_is_asked_for_english_editions_first(policy):
    _, fetcher = open_library_books(policy)
    assert "lang=en" in fetcher.urls[1]


def test_open_library_picks_an_english_market_isbn_over_a_foreign_one(policy):
    books, _ = open_library_books(policy)
    assert books[0].isbn == "9780547928227"


def test_open_library_skips_works_only_in_other_languages(policy):
    books, _ = open_library_books(policy)
    assert "Der kleine Hobbit" not in [book.title for book in books]


def test_open_library_prefers_the_matched_english_edition(policy):
    books, _ = open_library_books(policy)
    assert books[1].isbn == "9780618260300"


def test_foreign_matched_edition_is_not_preferred_and_falls_back_to_any_valid_isbn(policy):
    books, _ = open_library_books(policy)
    assert [book.isbn for book in books] == ["9780547928227", "9780618260300", "9788445073803", "9783423202770"]


def test_non_english_market_editions_are_listed_last(policy):
    item = lambda isbn, title: {"volumeInfo": {"title": title, "industryIdentifiers": [{"identifier": isbn}]}}  # noqa: E731
    google = {"items": [item("9783423202770", "Der Hobbit"), item("9780547928227", "The Hobbit")]}
    books = BookCatalog(FakeFetcher({GOOGLE: json.dumps(google)}), policy).find("hobbit")
    assert [book.title for book in books] == ["The Hobbit", "Der Hobbit"]
