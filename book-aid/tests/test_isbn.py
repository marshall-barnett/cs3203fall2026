"""Unit tests for ISBN cleaning, validation and conversion (isbn.py)."""

import pytest

from isbn import normalize_isbn


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("9780547928227", "9780547928227"),
        ("978-0-547-92822-7", "9780547928227"),
        ("0441172717", "9780441172719"),
        ("0-441-17271-7", "9780441172719"),
        ("080442957X", "9780804429573"),
        ("080442957x", "9780804429573"),
        (" 9780441172719 ", "9780441172719"),
    ],
)
def test_valid_isbns_become_isbn13(raw, expected):
    assert normalize_isbn(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["9780547928228", "0441172718", "dune", "", None, "12345", "97805479282270", "X441172717", 9780547928227.5],
)
def test_invalid_isbns_give_none(raw):
    assert normalize_isbn(raw) is None


def test_whole_number_isbn_is_accepted():
    assert normalize_isbn(9780547928227) == "9780547928227"
