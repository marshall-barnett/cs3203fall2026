"""Unit tests for the BookFilter component (book_filter.py).

Each function gets a correct value, an incorrect value, a boundary condition
and an edge case, following the team's test-driven development plan.
"""

import pytest
from fakes import HOBBIT
from werkzeug.datastructures import MultiDict

from book_filter import matching_editions, only_priced, search_results
from listing import BookRef, Listing

DELUXE = BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien")
SILMARILLION = BookRef("9780544338012", "The Silmarillion", "J.R.R. Tolkien")
DUNE = BookRef("9780441172719", "Dune", "Frank Herbert")


def price(isbn, amount):
    return Listing("", "", isbn, "Store", amount)


class FakeService:
    """Stands in for the scraper's PriceService."""

    def __init__(self, books, prices=None):
        self.books = books
        self.prices = prices or {}

    def find_books(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("keyword must not be empty")
        return self.books

    def stored_prices(self, isbn):
        return self.prices.get(isbn, [])


def book_url(isbn):
    return f"/book/{isbn}"


def prices_url(isbn):
    return f"/api/prices/{isbn}?preview=1"


# matching_editions


def test_keeps_only_editions_matching_every_word():
    found = matching_editions([HOBBIT, SILMARILLION, DUNE], "hobbit tolkien")
    assert found == [HOBBIT]


def test_keeps_the_catalogs_order():
    assert matching_editions([DELUXE, DUNE, HOBBIT], "hobbit") == [DELUXE, HOBBIT]


def test_matches_ignore_letter_case():
    assert matching_editions([HOBBIT, DUNE], "THE HOBBIT") == [HOBBIT]


def test_an_isbn_query_keeps_the_catalogs_list_even_written_differently():
    assert matching_editions([HOBBIT], "0-547-92822-X") == [HOBBIT]


def test_no_full_match_keeps_the_catalogs_best_guesses():
    assert matching_editions([HOBBIT, DUNE], "middle earth") == [HOBBIT, DUNE]


def test_no_editions_gives_no_editions():
    assert matching_editions([], "hobbit") == []


def test_query_that_is_not_text_is_rejected():
    with pytest.raises(TypeError):
        matching_editions([HOBBIT], 42)


# only_priced


def test_only_priced_is_on_for_a_first_visit():
    assert only_priced(MultiDict()) is True


def test_only_priced_can_be_unticked():
    assert only_priced(MultiDict([("only_priced", "0")])) is False


def test_ticked_box_wins_over_the_hidden_default():
    assert only_priced(MultiDict([("only_priced", "0"), ("only_priced", "1")])) is True


def test_unexpected_value_counts_as_unticked():
    assert only_priced(MultiDict([("only_priced", "yes please")])) is False


# search_results


def test_rows_carry_book_details_lowest_stored_price_and_links():
    service = FakeService([HOBBIT], {HOBBIT.isbn: [price(HOBBIT.isbn, 7.25), price(HOBBIT.isbn, 10.99)]})
    assert search_results(service, "hobbit", book_url, prices_url) == [
        {
            "isbn": HOBBIT.isbn,
            "title": "The Hobbit",
            "author": "J.R.R. Tolkien",
            "cheapest_price": 7.25,
            "url": f"/book/{HOBBIT.isbn}",
            "prices_url": f"/api/prices/{HOBBIT.isbn}?preview=1",
        }
    ]


def test_editions_without_stored_prices_have_no_price_yet():
    rows = search_results(FakeService([HOBBIT, DELUXE]), "hobbit", book_url, prices_url)
    assert [row["cheapest_price"] for row in rows] == [None, None]


def test_rows_are_only_for_matching_editions():
    rows = search_results(FakeService([HOBBIT, DUNE]), "hobbit", book_url, prices_url)
    assert [row["isbn"] for row in rows] == [HOBBIT.isbn]


def test_rows_are_left_in_catalog_order_for_price_sort():
    prices = {HOBBIT.isbn: [price(HOBBIT.isbn, 20.0)], DELUXE.isbn: [price(DELUXE.isbn, 3.0)]}
    rows = search_results(FakeService([HOBBIT, DELUXE], prices), "hobbit", book_url, prices_url)
    assert [row["isbn"] for row in rows] == [HOBBIT.isbn, DELUXE.isbn]


def test_blank_search_is_rejected():
    with pytest.raises(ValueError):
        search_results(FakeService([HOBBIT]), "   ", book_url, prices_url)
