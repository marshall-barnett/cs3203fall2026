"""Unit tests for the shared listing helpers (listing.py)."""

import pytest

from listing import safe_link


@pytest.mark.parametrize("url", ["https://store.example/book", "http://store.example/book", "HTTPS://store.example/"])
def test_web_links_are_kept(url):
    assert safe_link(url) == url


@pytest.mark.parametrize("url", ["javascript:alert(1)", "JavaScript:alert(1)", "data:text/html,hi", "/relative", ""])
def test_unsafe_or_relative_links_are_dropped(url):
    assert safe_link(url) == ""

