"""Unit tests for the schema.org store reader (scraper/structured_data.py)."""

import json

import pytest
from fakes import HOBBIT, FakeFetcher, fixture_text

from listing import NEW, UNKNOWN, USED
from scraper.structured_data import StoreSource, listings_from_page

PAGE_URL = "https://bookstore.example/search?q=books"


def store_lookup(fixture, max_results=20):
    fetcher = FakeFetcher({"any": fixture_text(fixture)})
    return StoreSource("Example Store", "https://store.example/isbn/{isbn}", fetcher, max_results).lookup(HOBBIT)


def summary(listings):
    return sorted((listing.price, listing.condition) for listing in listings)


# Reading any page


@pytest.fixture
def listings():
    return listings_from_page(fixture_text("store_search.html"), PAGE_URL, "Example Bookstore")


def test_finds_every_priced_dollar_offer(listings):
    assert sorted((listing.title, listing.price) for listing in listings) == [
        ("Clean Code", 18.25),
        ("The Hobbit", 7.25),
        ("The Hobbit", 10.99),
    ]


def test_reads_condition_used_new_and_unknown(listings):
    assert summary(listings) == [(7.25, USED), (10.99, NEW), (18.25, UNKNOWN)]


def test_offer_seller_is_used_when_given_otherwise_the_store(listings):
    assert {listing.seller for listing in listings} == {"UsedShelf", "Example Bookstore"}


def test_author_isbn_and_absolute_url(listings):
    hobbit = next(listing for listing in listings if listing.title == "The Hobbit")
    assert (hobbit.author, hobbit.isbn, hobbit.url) == (
        "J.R.R. Tolkien",
        "9780547928227",
        "https://bookstore.example/books/hobbit",
    )


def test_author_list_and_gtin13_are_understood(listings):
    clean_code = next(listing for listing in listings if listing.title == "Clean Code")
    assert (clean_code.author, clean_code.isbn) == ("Robert C. Martin", "9780132350884")


def test_page_without_structured_data_gives_nothing():
    assert listings_from_page("<html><body>No data here</body></html>", PAGE_URL, "Store") == []


@pytest.mark.parametrize("price", ["-5", "NaN", "inf", None, "call us"])
def test_negative_or_non_numeric_prices_are_skipped(price):
    data = {"@type": "Book", "name": "Odd", "offers": {"price": price, "priceCurrency": "USD"}}
    html = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    assert listings_from_page(html, PAGE_URL, "Store") == []


# Looking up one ISBN on a store


def test_work_page_keeps_only_offers_for_the_requested_edition():
    assert summary(store_lookup("store_work_page.html")) == [(16.69, USED), (22.29, NEW)]


def test_out_of_stock_offers_are_skipped():
    assert 5.00 not in [listing.price for listing in store_lookup("store_work_page.html")]


def test_same_offer_in_two_blocks_counts_once():
    assert summary(store_lookup("store_aggregate.html")) == [(7.24, USED), (12.74, NEW)]


def test_rentals_and_digital_access_are_skipped_and_dollar_signs_are_read():
    assert summary(store_lookup("store_rentals.html")) == [(2.82, UNKNOWN), (13.67, USED), (18.97, NEW)]


def test_marketplace_offers_are_kept_with_unknown_condition():
    marketplace = [listing for listing in store_lookup("store_rentals.html") if listing.price == 2.82]
    assert [listing.condition for listing in marketplace] == [UNKNOWN]


def test_same_offer_with_a_different_page_title_counts_once():
    prices = [listing.price for listing in store_lookup("store_product_group.html")]
    assert prices.count(15.75) == 1


def test_isbn_in_sku_is_matched_and_other_formats_are_dropped():
    listings = store_lookup("store_product_group.html")
    assert [listing.price for listing in listings] == [15.75, 14.00]


def test_javascript_links_are_removed():
    urls = {listing.price: listing.url for listing in store_lookup("store_product_group.html")}
    assert urls == {15.75: "https://store.example/w/hobbit?ean=9780547928227", 14.00: ""}


def test_missing_title_and_author_come_from_the_book():
    listing = store_lookup("store_rentals.html")[0]
    assert (listing.isbn, listing.author) == (HOBBIT.isbn, HOBBIT.author)


def test_store_url_gets_the_isbn_and_results_are_capped():
    fetcher = FakeFetcher({"any": fixture_text("store_work_page.html")})
    source = StoreSource("Store", "https://store.example/isbn/{isbn}", fetcher, max_results=1)
    assert len(source.lookup(HOBBIT)) == 1
    assert fetcher.urls == ["https://store.example/isbn/9780547928227"]
    assert fetcher.calls[0]["official"] is False  # scraped pages always get the robots.txt check
