"""Individual unit tests for the PriceSort component (Marshall Barnett, Group G).

Tests the real implementation in book-aid/price_sort.py. The cases match the
M5-S4 test-driven development plan: a correct value, an incorrect value, a
boundary condition and an edge case for each method.

Run from the unit-tests/ folder:
    PYTHONPATH=../book-aid python3 -m unittest test_price_sort -v
"""

import sys
import unittest

from listing import Listing
from price_sort import PriceSorting
from security_settings import load_policy

POLICY = load_policy("dev", overrides={})
BOOKS = [
    Listing("Calculus: Early Transcendentals", "James Stewart", "9781285741550", "BookBarn", 89.99),
    Listing("Introduction to Algorithms", "Cormen", "9780262046305", "PageTurner", 65.50),
    Listing("Computer Organization and Design", "Patterson", "9780128201091", "UsedShelf", 45.00),
]


class TestPriceSort(unittest.TestCase):
    def setUp(self):
        self.sorter = PriceSorting(BOOKS, POLICY)

    # Unit 1: fetchPrice(price)
    def test_valid_price(self):
        titles = [book.title for book in self.sorter.fetchPrice(50.0)]
        self.assertEqual(titles, ["Computer Organization and Design"])

    def test_invalid_price(self):
        with self.assertRaises(TypeError):
            self.sorter.fetchPrice("twenty")

    def test_boundary_max_price(self):
        self.assertEqual(len(self.sorter.fetchPrice(sys.float_info.max)), len(BOOKS))

    def test_edge_no_books_below_price(self):
        self.assertEqual(self.sorter.fetchPrice(0.0), [])

    # Unit 2: fetchTitleKeyword(keyword)
    def test_valid_keyword(self):
        titles = [book.title for book in self.sorter.fetchTitleKeyword("Calculus")]
        self.assertEqual(titles, ["Calculus: Early Transcendentals"])

    def test_invalid_keyword(self):
        with self.assertRaises(TypeError):
            self.sorter.fetchTitleKeyword(123)

    def test_boundary_max_length_keyword(self):
        longest = "a" * POLICY.max_keyword_length
        self.assertEqual(self.sorter.fetchTitleKeyword(longest), [])
        with self.assertRaises(ValueError):
            self.sorter.fetchTitleKeyword(longest + "a")

    def test_edge_no_matching_titles(self):
        self.assertEqual(self.sorter.fetchTitleKeyword("zzzxqv"), [])


if __name__ == "__main__":
    unittest.main()
