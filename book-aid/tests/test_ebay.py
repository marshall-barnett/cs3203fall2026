"""Unit tests for the eBay Browse API source (scraper/ebay.py)."""

import base64
from urllib.parse import parse_qs, urlsplit

import pytest
from fakes import HOBBIT, FakeFetcher, fixture_text

from listing import NEW, USED
from scraper.ebay import SEARCH_URL, TOKEN_URL, EbaySource, credentials_from_environment
from scraper.fetcher import FetchError

CREDENTIALS = ("my-client-id", "my-secret")


@pytest.fixture
def fetcher():
    return FakeFetcher(
        {TOKEN_URL: '{"access_token": "token-123", "expires_in": 7200}', SEARCH_URL: fixture_text("ebay_search.json")}
    )


@pytest.fixture
def listings(fetcher, policy):
    return EbaySource(fetcher, policy, CREDENTIALS).lookup(HOBBIT)


def test_only_dollar_listings_are_kept(listings):
    assert sorted(listing.price for listing in listings) == [6.50, 9.00, 11.25]


def test_conditions_are_mapped_like_new_counts_as_used(listings):
    assert {listing.price: listing.condition for listing in listings} == {6.50: USED, 9.00: USED, 11.25: NEW}


def test_seller_and_isbn_are_filled_in(listings):
    first = min(listings, key=lambda listing: listing.price)
    assert (first.seller, first.isbn, first.url) == ("eBay: usedbooks4u", HOBBIT.isbn, "https://www.ebay.com/itm/1")


def test_token_request_uses_basic_auth_with_the_credentials(fetcher, policy):
    EbaySource(fetcher, policy, CREDENTIALS).lookup(HOBBIT)
    token_call = fetcher.calls[0]
    expected = base64.b64encode(b"my-client-id:my-secret").decode()
    assert token_call["method"] == "POST"
    assert token_call["headers"]["Authorization"] == f"Basic {expected}"
    assert token_call["data"]["grant_type"] == "client_credentials"


def test_search_uses_bearer_token_books_category_and_fixed_price(fetcher, policy):
    EbaySource(fetcher, policy, CREDENTIALS).lookup(HOBBIT)
    search_call = fetcher.calls[1]
    params = parse_qs(urlsplit(search_call["url"]).query)
    assert search_call["headers"]["Authorization"] == "Bearer token-123"
    assert search_call["official"] is True
    assert params["q"] == [HOBBIT.isbn]
    assert params["category_ids"] == ["267"]
    assert params["filter"] == ["buyingOptions:{FIXED_PRICE}"]
    assert params["limit"] == [str(policy.max_results_per_source)]


def test_errors_are_passed_on(policy):
    with pytest.raises(FetchError):
        EbaySource(FakeFetcher(error=FetchError("down")), policy, CREDENTIALS).lookup(HOBBIT)


def test_credentials_come_from_environment_only_when_both_are_set():
    assert credentials_from_environment({"EBAY_CLIENT_ID": "a", "EBAY_CLIENT_SECRET": "b"}) == ("a", "b")
    assert credentials_from_environment({"EBAY_CLIENT_ID": "a"}) is None
    assert credentials_from_environment({}) is None
