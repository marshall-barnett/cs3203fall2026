"""Unit tests for the Google Books source and helpers (scraper/google_books.py)."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from fakes import HOBBIT, FakeFetcher, fixture_text

from listing import NEW, BookRef
from scraper.fetcher import FetchError
from scraper.google_books import GoogleBooksSource, api_key_from_environment, search_volumes, volume_to_book


@pytest.fixture
def source(policy):
    return GoogleBooksSource(FakeFetcher({"any": fixture_text("google_hobbit.json")}), policy)


def test_lookup_keeps_only_the_requested_isbn(source):
    assert [(listing.isbn, listing.price) for listing in source.lookup(HOBBIT)] == [("9780547928227", 8.99)]


def test_lookup_fills_in_listing_fields(source):
    listing = source.lookup(HOBBIT)[0]
    assert (listing.title, listing.author, listing.condition, listing.source) == (
        "The Hobbit",
        "J.R.R. Tolkien",
        NEW,
        "Google Books",
    )
    assert listing.url.startswith("https://play.google.com/")


def test_lookup_searches_by_isbn_as_an_official_api(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    params = parse_qs(urlsplit(fetcher.urls[0]).query)
    assert params["q"] == ["isbn:9780547928227"]
    assert params["maxResults"] == [str(policy.max_results_per_source)]
    assert fetcher.calls[0]["official"] is True


def test_items_not_for_sale_or_not_in_dollars_are_skipped(policy):
    items = json.loads(fixture_text("google_books.json"))["items"]
    fetcher = FakeFetcher({"any": json.dumps({"items": items})})
    dune = BookRef("9780441172719", "Dune")
    assert [listing.price for listing in GoogleBooksSource(fetcher, policy).lookup(dune)] == [9.99]


def test_bad_json_raises_value_error(policy):
    with pytest.raises(ValueError):
        GoogleBooksSource(FakeFetcher({"any": "<html>not json</html>"}), policy).lookup(HOBBIT)


def test_download_errors_are_passed_on(policy):
    with pytest.raises(FetchError):
        GoogleBooksSource(FakeFetcher(error=FetchError("down")), policy).lookup(HOBBIT)


def test_search_volumes_returns_raw_items():
    fetcher = FakeFetcher({"any": fixture_text("google_books.json")})
    assert len(search_volumes(fetcher, "dune", 5)) == 3


def test_volume_to_book_prefers_first_valid_isbn_as_isbn13():
    item = {
        "volumeInfo": {"title": "Dune", "industryIdentifiers": [{"identifier": "bad"}, {"identifier": "0441172717"}]}
    }
    assert volume_to_book(item) == BookRef("9780441172719", "Dune", "")


def test_volume_without_isbn_gives_none():
    assert volume_to_book({"volumeInfo": {"title": "Pamphlet"}}) is None


def test_api_key_is_sent_when_set(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy, api_key="my-key").lookup(HOBBIT)
    assert parse_qs(urlsplit(fetcher.urls[0]).query)["key"] == ["my-key"]


def test_no_key_parameter_without_a_key(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    assert "key" not in parse_qs(urlsplit(fetcher.urls[0]).query)


def test_api_key_comes_from_environment_only():
    assert api_key_from_environment({"GOOGLE_BOOKS_API_KEY": " abc "}) == "abc"
    assert api_key_from_environment({"GOOGLE_BOOKS_API_KEY": ""}) is None
    assert api_key_from_environment({}) is None
