"""Unit tests for reading the amount sold from a seller page (scraper/amount_sold.py)."""

import pytest
from fakes import FakeFetcher

from scraper.amount_sold import NOT_FOUND as AMOUNT_NOT_FOUND
from scraper.amount_sold import AmountSoldReader, parse_amount_sold
from scraper.fetcher import BlockedByRobotsError, FetchError, HttpStatusError

URL = "https://seller.example/book/9780547928227"
NOT_FOUND = HttpStatusError("seller.example", 404)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("<p>1,234 sold in the last month</p>", "1234"),
        ("500 copies sold", "500"),
        ("12 units sold", "12"),
        ("77 people bought this", "77"),
        ("3 purchased today", "3"),
        ("9 bought", "9"),
        ("5 SOLD", "5"),
        ("0 sold", "0"),
    ],
)
def test_reads_the_number_from_common_wordings(text, expected):
    assert parse_amount_sold(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "nothing about sales here",
        ",, sold out",  # a comma alone is not a number
        "Copyright 2019 sold by Acme Books",  # "sold by" names the seller
        "Price $12 sold separately",  # a price, and "sold separately"
        "Only 3 unsold copies left",  # "unsold" is not "sold"
        "Version 1.5 sold out",
    ],
)
def test_ignores_text_that_is_not_a_sales_count(text):
    assert parse_amount_sold(text) == AMOUNT_NOT_FOUND


def test_specific_wording_beats_a_loose_match_earlier_in_the_page():
    assert parse_amount_sold("2 sold by Acme. Popular: 500 copies sold") == "500"


def test_reader_returns_the_number_for_a_page():
    fetcher = FakeFetcher({URL: "<b>42 sold</b>"})
    assert AmountSoldReader(fetcher).amount_sold(URL) == "42"
    assert fetcher.urls == [URL]


@pytest.mark.parametrize("url", [None, "", "   ", 123, ["https://x.example"]])
def test_reader_skips_bad_urls_without_downloading(url):
    fetcher = FakeFetcher({"any": "42 sold"})
    assert AmountSoldReader(fetcher).amount_sold(url) == AMOUNT_NOT_FOUND
    assert fetcher.calls == []


@pytest.mark.parametrize("error", [NOT_FOUND, BlockedByRobotsError("no"), FetchError("timeout")])
def test_reader_returns_not_found_when_the_page_cannot_be_downloaded(error):
    assert AmountSoldReader(FakeFetcher(error=error)).amount_sold(URL) == AMOUNT_NOT_FOUND


def test_reader_returns_not_found_when_the_page_has_no_count():
    assert AmountSoldReader(FakeFetcher({URL: "<p>Great book</p>"})).amount_sold(URL) == AMOUNT_NOT_FOUND
