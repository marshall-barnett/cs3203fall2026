"""Unit tests for the SQLite storage (database.py)."""

from dataclasses import replace
from datetime import timedelta

import pytest
from fakes import HOBBIT

from database import ListingRepository, now_utc
from listing import BookRef, Listing


@pytest.fixture
def repository(tmp_path):
    repository = ListingRepository(tmp_path / "books.db")
    repository.save_book(HOBBIT)
    return repository


def listing(price, seller="Store", condition="used"):
    return Listing("", "", HOBBIT.isbn, seller, price, condition, "https://store.example/x", "Store")


def test_new_database_has_no_listings(tmp_path):
    assert ListingRepository(tmp_path / "empty.db").all_listings() == []


def test_book_round_trip(repository):
    assert repository.book(HOBBIT.isbn) == HOBBIT
    assert repository.book("9780000000002") is None


def test_saving_a_book_again_keeps_known_title_when_new_one_is_blank(repository):
    repository.save_book(BookRef(HOBBIT.isbn))
    assert repository.book(HOBBIT.isbn) == HOBBIT


def test_saving_a_book_again_updates_title_when_given(repository):
    repository.save_book(BookRef(HOBBIT.isbn, "The Hobbit, or There and Back Again", ""))
    assert repository.book(HOBBIT.isbn).title == "The Hobbit, or There and Back Again"


def test_listings_come_back_in_saved_order_with_book_details(repository):
    """Sorting is PriceSort's job, so the database keeps the order prices were saved in."""
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(12.0), listing(7.5, "Other")])
    found = repository.listings_for(HOBBIT.isbn)
    assert [item.price for item in found] == [12.0, 7.5]
    assert found[0].title == HOBBIT.title and found[0].source == "Store"


def test_replacing_a_stores_listings_removes_its_old_prices(repository):
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(12.0), listing(9.0)])
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(10.0)])
    assert [item.price for item in repository.listings_for(HOBBIT.isbn)] == [10.0]


def test_replacing_one_store_leaves_other_stores_alone(repository):
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(12.0)])
    repository.replace_listings(HOBBIT.isbn, "Other", [replace(listing(8.0), source="Other")])
    repository.replace_listings(HOBBIT.isbn, "Store", [])
    assert [item.source for item in repository.listings_for(HOBBIT.isbn)] == ["Other"]


def test_last_checked_is_recorded(repository):
    assert repository.last_checked_at(HOBBIT.isbn) is None
    repository.mark_checked(HOBBIT.isbn)
    assert now_utc() - repository.last_checked_at(HOBBIT.isbn) < timedelta(minutes=1)


def test_books_to_refresh_are_viewed_books_with_old_prices_most_popular_first(repository):
    dune = BookRef("9780441172719", "Dune")
    never_viewed = BookRef("9780132350884", "Clean Code")
    for book in (dune, never_viewed):
        repository.save_book(book)
    repository.record_request(HOBBIT.isbn)
    repository.record_request(dune.isbn)
    repository.record_request(dune.isbn)
    due = repository.books_to_refresh(now_utc() + timedelta(minutes=1), limit=10)
    assert [book.isbn for book in due] == [dune.isbn, HOBBIT.isbn]


def test_recently_checked_books_are_not_due(repository):
    repository.record_request(HOBBIT.isbn)
    repository.mark_checked(HOBBIT.isbn)
    assert repository.books_to_refresh(now_utc() - timedelta(minutes=5), limit=10) == []


def test_books_to_refresh_respects_the_limit(repository):
    repository.save_book(BookRef("9780441172719", "Dune"))
    repository.record_request(HOBBIT.isbn)
    repository.record_request("9780441172719")
    assert len(repository.books_to_refresh(now_utc() + timedelta(minutes=1), limit=1)) == 1


def test_text_that_looks_like_sql_is_stored_as_plain_text(repository):
    sneaky = "Robert'); DROP TABLE listings;--"
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(5.0, seller=sneaky)])
    assert repository.listings_for(HOBBIT.isbn)[0].seller == sneaky


def test_all_listings_covers_every_book(repository):
    repository.save_book(BookRef("9780441172719", "Dune"))
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(5.0)])
    repository.replace_listings("9780441172719", "Store", [replace(listing(3.0), isbn="9780441172719")])
    assert [item.title for item in repository.all_listings()] == ["The Hobbit", "Dune"]


def test_load_books_returns_rows_shaped_like_books_csv(repository):
    repository.replace_listings(HOBBIT.isbn, "Store", [listing(7.5, "BookBarn")])
    assert repository.load_books() == [
        {"title": "The Hobbit", "author": "J.R.R. Tolkien", "isbn": HOBBIT.isbn, "seller": "BookBarn", "price": 7.5}
    ]


def test_load_books_works_with_code_written_for_the_csv(repository):
    from book_search import search_books

    repository.replace_listings(HOBBIT.isbn, "Store", [listing(12.0), listing(7.5, "Other")])
    found = search_books(repository.load_books(), "hobbit")
    assert [row["price"] for row in found] == [7.5, 12.0]


def test_load_books_is_empty_for_a_new_database(tmp_path):
    assert ListingRepository(tmp_path / "empty.db").load_books() == []


def test_popular_books_are_most_viewed_first_and_skip_unviewed(repository):
    dune = BookRef("9780441172719", "Dune")
    repository.save_book(dune)
    repository.save_book(BookRef("9780132350884", "Clean Code"))
    repository.record_request(HOBBIT.isbn)
    repository.record_request(dune.isbn)
    repository.record_request(dune.isbn)
    assert [book.title for book in repository.popular_books(10)] == ["Dune", "The Hobbit"]
    assert len(repository.popular_books(1)) == 1


def test_database_path_can_come_from_environment(tmp_path, monkeypatch):
    path = tmp_path / "from_env.db"
    monkeypatch.setenv("BOOKAID_DB_PATH", str(path))
    ListingRepository()
    assert path.exists()
