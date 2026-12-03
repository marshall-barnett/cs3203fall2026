"""Unit tests for the Google Books source (scraper/google_books.py)."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from fakes import FakeFetcher, fixture_text

from listing import NEW
from scraper.fetcher import FetchError
from scraper.google_books import GoogleBooksSource


@pytest.fixture
def source(policy):
    return GoogleBooksSource(FakeFetcher({"any": fixture_text("google_books.json")}), policy)


def test_only_books_for_sale_in_dollars_are_kept(source):
    assert [listing.title for listing in source.search("dune")] == ["Dune"]


def test_listing_fields_are_filled_in(source):
    listing = source.search("dune")[0]
    expected = ("Frank Herbert", "9780441172719", 9.99, NEW)
    assert (listing.author, listing.isbn, listing.price, listing.condition) == expected
    assert listing.url.startswith("https://play.google.com/")


def test_search_url_uses_query_and_policy_result_limit(policy):
    fetcher = FakeFetcher({"any": "{}"})
    GoogleBooksSource(fetcher, policy).search("calculus 2")
    params = parse_qs(urlsplit(fetcher.urls[0]).query)
    assert params["q"] == ["calculus 2"]
    assert params["maxResults"] == [str(policy.max_results_per_source)]


def test_google_books_is_called_as_an_official_api(policy):
    fetcher = FakeFetcher({"any": "{}"})
    GoogleBooksSource(fetcher, policy).search("dune")
    assert fetcher.official_api_calls == [True]


def test_no_results_gives_empty_list(policy):
    assert GoogleBooksSource(FakeFetcher({"any": "{}"}), policy).search("zzzxqv") == []


def test_isbn_10_is_used_when_there_is_no_isbn_13(policy):
    item = json.loads(fixture_text("google_books.json"))["items"][0]
    item["volumeInfo"]["industryIdentifiers"] = [{"type": "ISBN_10", "identifier": "0441172717"}]
    fetcher = FakeFetcher({"any": json.dumps({"items": [item]})})
    assert GoogleBooksSource(fetcher, policy).search("dune")[0].isbn == "0441172717"


def test_bad_json_raises_value_error(policy):
    with pytest.raises(ValueError):
        GoogleBooksSource(FakeFetcher({"any": "<html>not json</html>"}), policy).search("dune")


def test_download_errors_are_passed_on(policy):
    with pytest.raises(FetchError):
        GoogleBooksSource(FakeFetcher(error=FetchError("down")), policy).search("dune")
