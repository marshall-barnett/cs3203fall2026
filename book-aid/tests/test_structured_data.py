"""Unit tests for the schema.org store reader (scraper/structured_data.py)."""

import json

import pytest
from fakes import FakeFetcher, fixture_text

from listing import NEW, UNKNOWN, USED
from scraper.structured_data import StructuredDataSource, listings_from_page

PAGE_URL = "https://bookstore.example/search?q=books"


@pytest.fixture
def listings():
    return listings_from_page(fixture_text("store_search.html"), PAGE_URL, "Example Bookstore")


def test_finds_every_priced_dollar_offer(listings):
    assert sorted((listing.title, listing.price) for listing in listings) == [
        ("Clean Code", 18.25),
        ("The Hobbit", 7.25),
        ("The Hobbit", 10.99),
    ]


def test_reads_condition_used_and_new(listings):
    hobbit = {listing.price: listing.condition for listing in listings if listing.title == "The Hobbit"}
    assert hobbit == {7.25: USED, 10.99: NEW}


def test_missing_condition_is_unknown(listings):
    assert next(listing for listing in listings if listing.title == "Clean Code").condition == UNKNOWN


def test_offer_seller_is_used_when_given_otherwise_the_store(listings):
    assert {listing.seller for listing in listings} == {"UsedShelf", "Example Bookstore"}


def test_author_isbn_and_absolute_url(listings):
    hobbit = next(listing for listing in listings if listing.title == "The Hobbit")
    assert (hobbit.author, hobbit.isbn) == ("J.R.R. Tolkien", "9780547928227")
    assert hobbit.url == "https://bookstore.example/books/hobbit"


def test_author_list_and_gtin13_are_understood(listings):
    clean_code = next(listing for listing in listings if listing.title == "Clean Code")
    assert (clean_code.author, clean_code.isbn) == ("Robert C. Martin", "9780132350884")


def test_page_without_structured_data_gives_nothing():
    assert listings_from_page("<html><body>No data here</body></html>", PAGE_URL, "Store") == []


@pytest.mark.parametrize("price", ["-5", "NaN", "inf", None])
def test_negative_or_non_numeric_prices_are_skipped(price):
    data = {"@type": "Book", "name": "Odd", "offers": {"price": price, "priceCurrency": "USD"}}
    html = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    assert listings_from_page(html, PAGE_URL, "Store") == []


def test_source_puts_query_into_store_url_and_caps_results():
    fetcher = FakeFetcher({"any": fixture_text("store_search.html")})
    source = StructuredDataSource("Store", "https://bookstore.example/search?q={query}", fetcher, max_results=2)
    assert len(source.search("the hobbit")) == 2
    assert fetcher.urls == ["https://bookstore.example/search?q=the+hobbit"]
    assert fetcher.official_api_calls == [False]  # scraped pages always get the robots.txt check
