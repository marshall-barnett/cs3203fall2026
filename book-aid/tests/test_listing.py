"""Unit tests for the shared listing helpers (listing.py)."""

import pytest

from listing import Listing, safe_link, sort_by_price


@pytest.mark.parametrize("url", ["https://store.example/book", "http://store.example/book", "HTTPS://store.example/"])
def test_web_links_are_kept(url):
    assert safe_link(url) == url


@pytest.mark.parametrize("url", ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,hi", "/relative", ""])
def test_unsafe_or_relative_links_are_dropped(url):
    assert safe_link(url) == ""


def test_sort_by_price_breaks_ties_by_title():
    books = [Listing("b", "", "", "s", 5.0), Listing("A", "", "", "s", 5.0), Listing("c", "", "", "s", 1.0)]
    assert [book.title for book in sort_by_price(books)] == ["c", "A", "b"]
