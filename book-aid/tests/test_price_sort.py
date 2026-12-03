"""Unit tests for the PriceSort component (price_sort.py).

The cases follow the M5-S4 test-driven development plan for PriceSort:
correct input, incorrect input, boundary conditions and edge cases for
fetchPrice(price) and fetchTitleKeyword(keyword).
"""

import sys

import pytest

from database import ListingRepository
from listing import BookRef
from price_sort import PriceSorting, from_database


@pytest.fixture
def sorter(sample_listings, policy):
    return PriceSorting(sample_listings, policy)


def prices(listings):
    return [listing.price for listing in listings]


# fetchPrice(price)


def test_fetch_price_returns_books_at_or_under_price_cheapest_first(sorter):
    assert prices(sorter.fetchPrice(65.50)) == [12.25, 45.00, 65.50]


def test_fetch_price_accepts_whole_numbers(sorter):
    assert prices(sorter.fetchPrice(50)) == [12.25, 45.00]


@pytest.mark.parametrize("bad_price", ["twenty", None, True, [10.0]])
def test_fetch_price_rejects_non_numbers(sorter, bad_price):
    with pytest.raises(TypeError):
        sorter.fetchPrice(bad_price)


@pytest.mark.parametrize("bad_price", [-0.01, float("nan")])
def test_fetch_price_rejects_negative_or_nan(sorter, bad_price):
    with pytest.raises(ValueError):
        sorter.fetchPrice(bad_price)


def test_fetch_price_boundary_largest_float_returns_everything(sorter, sample_listings):
    assert len(sorter.fetchPrice(sys.float_info.max)) == len(sample_listings)


def test_fetch_price_edge_no_books_under_price(sorter):
    assert sorter.fetchPrice(0.0) == []


def test_fetch_price_with_no_listings_at_all(policy):
    assert PriceSorting([], policy).fetchPrice(100.0) == []


# fetchTitleKeyword(keyword)


def test_fetch_title_keyword_matches_any_case_cheapest_first(sorter):
    results = sorter.fetchTitleKeyword("CALCULUS")
    assert [listing.title for listing in results] == ["Calculus Made Easy", "Calculus: Early Transcendentals"]


def test_fetch_title_keyword_ignores_surrounding_spaces(sorter):
    assert len(sorter.fetchTitleKeyword("  algorithms  ")) == 1


@pytest.mark.parametrize("bad_keyword", [123, None, ["calculus"]])
def test_fetch_title_keyword_rejects_non_strings(sorter, bad_keyword):
    with pytest.raises(TypeError):
        sorter.fetchTitleKeyword(bad_keyword)


@pytest.mark.parametrize("bad_keyword", ["", "   "])
def test_fetch_title_keyword_rejects_empty(sorter, bad_keyword):
    with pytest.raises(ValueError):
        sorter.fetchTitleKeyword(bad_keyword)


def test_fetch_title_keyword_boundary_max_length_is_allowed(sorter, policy):
    assert sorter.fetchTitleKeyword("a" * policy.max_keyword_length) == []


def test_fetch_title_keyword_boundary_one_over_max_length_is_rejected(sorter, policy):
    with pytest.raises(ValueError):
        sorter.fetchTitleKeyword("a" * (policy.max_keyword_length + 1))


def test_fetch_title_keyword_edge_no_matching_titles(sorter):
    assert sorter.fetchTitleKeyword("zzzxqv") == []


# Reading from the scraper's database


def test_from_database_sorts_what_the_scraper_stored(tmp_path, sample_listings):
    repository = ListingRepository(tmp_path / "books.db")
    for listing in sample_listings:
        repository.save_book(BookRef(listing.isbn, listing.title, listing.author))
        repository.replace_listings(listing.isbn, "Store", [listing])
    assert prices(from_database(repository).fetchPrice(50.0)) == [12.25, 45.00]
