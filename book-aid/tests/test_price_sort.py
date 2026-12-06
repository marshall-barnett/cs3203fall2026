"""Unit tests for the PriceSort component (price_sort.py).

PriceSort only orders results. The cases follow the test-driven development
plan: correct input, incorrect input, boundary conditions and edge cases for
sortListings(listings, order) and sortEditions(editions, order), in both orders.
"""

import sys
from dataclasses import replace

import pytest

from price_sort import HIGH_TO_LOW, LOW_TO_HIGH, PriceSorting, chosen_order


@pytest.fixture
def sorter():
    return PriceSorting()


def prices(listings):
    return [listing.price for listing in listings]


def edition(isbn, price):
    return {"isbn": isbn, "cheapest_price": price}


def isbns(editions):
    return [row["isbn"] for row in editions]


# sortListings(listings)


def test_sort_listings_puts_cheapest_first(sorter, sample_listings):
    assert prices(sorter.sortListings(sample_listings)) == [12.25, 45.00, 65.50, 89.99]


def test_sort_listings_breaks_price_ties_by_seller_name(sorter, sample_listings):
    tied = [replace(listing, price=10.0) for listing in sample_listings]
    sellers = [listing.seller for listing in sorter.sortListings(tied)]
    assert sellers == sorted(sellers, key=str.lower)


def test_sort_listings_does_not_change_the_input(sorter, sample_listings):
    before = list(sample_listings)
    sorter.sortListings(sample_listings)
    assert sample_listings == before


@pytest.mark.parametrize("bad", [None, "listings", 42])
def test_sort_listings_rejects_non_lists(sorter, bad):
    with pytest.raises(TypeError):
        sorter.sortListings(bad)


def test_sort_listings_rejects_a_price_that_is_not_a_number(sorter, sample_listings):
    with pytest.raises(TypeError):
        sorter.sortListings([replace(sample_listings[0], price="cheap")])


@pytest.mark.parametrize("bad_price", [-0.01, float("nan")])
def test_sort_listings_rejects_negative_or_nan_prices(sorter, sample_listings, bad_price):
    with pytest.raises(ValueError):
        sorter.sortListings([replace(sample_listings[0], price=bad_price)])


def test_sort_listings_boundary_free_and_largest_prices(sorter, sample_listings):
    extremes = [replace(sample_listings[0], price=sys.float_info.max), replace(sample_listings[1], price=0.0)]
    assert prices(sorter.sortListings(extremes)) == [0.0, sys.float_info.max]


def test_sort_listings_edge_empty_and_single(sorter, sample_listings):
    assert sorter.sortListings([]) == []
    assert sorter.sortListings(sample_listings[:1]) == sample_listings[:1]


# sortEditions(editions)


def test_sort_editions_puts_cheapest_edition_first(sorter):
    rows = [edition("a", 20.0), edition("b", 5.0), edition("c", 12.5)]
    assert isbns(sorter.sortEditions(rows)) == ["b", "c", "a"]


def test_sort_editions_puts_unpriced_editions_last_in_catalog_order(sorter):
    rows = [edition("a", None), edition("b", 9.0), edition("c", None), edition("d", 3.0)]
    assert isbns(sorter.sortEditions(rows)) == ["d", "b", "a", "c"]


def test_sort_editions_keeps_catalog_order_for_equal_prices(sorter):
    rows = [edition("a", 7.0), edition("b", 7.0)]
    assert isbns(sorter.sortEditions(rows)) == ["a", "b"]


@pytest.mark.parametrize("bad", [None, "editions", {"cheapest_price": 1.0}])
def test_sort_editions_rejects_non_lists(sorter, bad):
    with pytest.raises(TypeError):
        sorter.sortEditions(bad)


@pytest.mark.parametrize("bad_row", [{"isbn": "a"}, "a", edition("a", "five")])
def test_sort_editions_rejects_rows_without_a_numeric_price(sorter, bad_row):
    with pytest.raises(TypeError):
        sorter.sortEditions([bad_row])


def test_sort_editions_rejects_negative_prices(sorter):
    with pytest.raises(ValueError):
        sorter.sortEditions([edition("a", -1.0)])


def test_sort_editions_boundary_free_edition_comes_before_unpriced(sorter):
    rows = [edition("unpriced", None), edition("free", 0.0)]
    assert isbns(sorter.sortEditions(rows)) == ["free", "unpriced"]


def test_sort_editions_edge_empty_and_all_unpriced(sorter):
    assert sorter.sortEditions([]) == []
    rows = [edition("a", None), edition("b", None)]
    assert isbns(sorter.sortEditions(rows)) == ["a", "b"]


# order: "low" (cheapest first, the default) or "high" (most expensive first)


def test_sort_listings_high_to_low_puts_most_expensive_first(sorter, sample_listings):
    assert prices(sorter.sortListings(sample_listings, HIGH_TO_LOW)) == [89.99, 65.50, 45.00, 12.25]


def test_sort_listings_low_to_high_is_the_default(sorter, sample_listings):
    assert sorter.sortListings(sample_listings) == sorter.sortListings(sample_listings, LOW_TO_HIGH)


def test_sort_editions_high_to_low_still_puts_unpriced_editions_last(sorter):
    rows = [edition("a", None), edition("b", 9.0), edition("c", 30.0), edition("d", None)]
    assert isbns(sorter.sortEditions(rows, HIGH_TO_LOW)) == ["c", "b", "a", "d"]


@pytest.mark.parametrize("bad_order", ["cheapest", "", None])
def test_unknown_order_is_rejected(sorter, sample_listings, bad_order):
    with pytest.raises(ValueError):
        sorter.sortListings(sample_listings, bad_order)
    with pytest.raises(ValueError):
        sorter.sortEditions([], bad_order)


@pytest.mark.parametrize(
    ("value", "expected"), [("high", HIGH_TO_LOW), ("low", LOW_TO_HIGH), ("x", LOW_TO_HIGH), (None, LOW_TO_HIGH)]
)
def test_chosen_order_falls_back_to_low_to_high(value, expected):
    assert chosen_order(value) == expected
