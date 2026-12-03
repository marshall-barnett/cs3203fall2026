"""Shared pytest fixtures for the scraper and PriceSort tests."""

import pytest

from listing import NEW, USED, Listing
from security_settings import load_policy


@pytest.fixture
def policy():
    """The dev policy, ignoring any BOOKAID_* variables on the test machine."""
    return load_policy("dev", overrides={})


@pytest.fixture
def sample_listings():
    return [
        Listing("Calculus: Early Transcendentals", "James Stewart", "9781285741550", "BookBarn", 89.99, USED),
        Listing("Introduction to Algorithms", "Cormen", "9780262046305", "PageTurner", 65.50, NEW),
        Listing("Computer Organization and Design", "Patterson", "9780128201091", "UsedShelf", 45.00, USED),
        Listing("Calculus Made Easy", "Silvanus Thompson", "9780312185480", "BookBarn", 12.25, NEW),
    ]
