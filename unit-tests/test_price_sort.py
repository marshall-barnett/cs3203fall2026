"""Individual unit tests for the PriceSort component (Marshall Barnett, Group G).

Tests the real implementation in book-aid/price_sort.py. PriceSort puts results
in price order; it does not search or filter (that is BookFilter). The cases
match the test-driven development plan: a correct value, an incorrect value, a
boundary condition and an edge case for each method.

Run from the unit-tests/ folder:
    PYTHONPATH=../book-aid python3 -m unittest test_price_sort -v
"""

import sys
import unittest
from dataclasses import replace

from listing import Listing
from price_sort import HIGH_TO_LOW, PriceSorting

BOOKS = [
    Listing("Calculus: Early Transcendentals", "James Stewart", "9781285741550", "BookBarn", 89.99),
    Listing("Introduction to Algorithms", "Cormen", "9780262046305", "PageTurner", 65.50),
    Listing("Computer Organization and Design", "Patterson", "9780128201091", "UsedShelf", 45.00),
]


def edition(isbn, price):
    return {"isbn": isbn, "cheapest_price": price}


class TestPriceSort(unittest.TestCase):
    def setUp(self):
        self.sorter = PriceSorting()

    # Unit 1: sortListings(listings)
    def test_valid_listings_cheapest_first(self):
        prices = [book.price for book in self.sorter.sortListings(BOOKS)]
        self.assertEqual(prices, [45.00, 65.50, 89.99])

    def test_invalid_listings(self):
        with self.assertRaises(TypeError):
            self.sorter.sortListings("not a list")

    def test_boundary_free_and_largest_price(self):
        books = [replace(BOOKS[0], price=sys.float_info.max), replace(BOOKS[1], price=0.0)]
        prices = [book.price for book in self.sorter.sortListings(books)]
        self.assertEqual(prices, [0.0, sys.float_info.max])

    def test_edge_no_listings(self):
        self.assertEqual(self.sorter.sortListings([]), [])

    # Unit 2: sortEditions(editions)
    def test_valid_editions_cheapest_first(self):
        rows = [edition("a", 20.0), edition("b", 5.0)]
        self.assertEqual([row["isbn"] for row in self.sorter.sortEditions(rows)], ["b", "a"])

    def test_invalid_edition_price(self):
        with self.assertRaises(ValueError):
            self.sorter.sortEditions([edition("a", -1.0)])

    def test_boundary_free_edition_before_unpriced(self):
        rows = [edition("unpriced", None), edition("free", 0.0)]
        self.assertEqual([row["isbn"] for row in self.sorter.sortEditions(rows)], ["free", "unpriced"])

    def test_edge_unpriced_editions_keep_catalog_order(self):
        rows = [edition("a", None), edition("b", 3.0), edition("c", None)]
        self.assertEqual([row["isbn"] for row in self.sorter.sortEditions(rows)], ["b", "a", "c"])

    # Both methods: order="high" (most expensive first)
    def test_valid_high_to_low(self):
        prices = [book.price for book in self.sorter.sortListings(BOOKS, HIGH_TO_LOW)]
        self.assertEqual(prices, [89.99, 65.50, 45.00])

    def test_invalid_order(self):
        with self.assertRaises(ValueError):
            self.sorter.sortListings(BOOKS, "cheapest")

    def test_edge_high_to_low_keeps_unpriced_last(self):
        rows = [edition("a", None), edition("b", 3.0), edition("c", 9.0)]
        self.assertEqual([row["isbn"] for row in self.sorter.sortEditions(rows, HIGH_TO_LOW)], ["c", "b", "a"])


if __name__ == "__main__":
    unittest.main()
