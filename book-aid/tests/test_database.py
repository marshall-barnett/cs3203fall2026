"""Unit tests for the SQLite listing storage (database.py)."""

from dataclasses import replace

import pytest

from database import ListingRepository


@pytest.fixture
def repository(tmp_path):
    return ListingRepository(tmp_path / "books.db")


def test_new_database_is_empty(repository):
    assert repository.all_listings() == []


def test_saved_listings_come_back_cheapest_first(repository, sample_listings):
    assert repository.save(sample_listings) == len(sample_listings)
    assert [listing.price for listing in repository.all_listings()] == [12.25, 45.00, 65.50, 89.99]


def test_listing_fields_survive_a_round_trip(repository, sample_listings):
    repository.save(sample_listings[:1])
    assert repository.all_listings() == sample_listings[:1]


def test_scraping_the_same_copy_again_updates_its_price(repository, sample_listings):
    original = sample_listings[0]
    repository.save([original])
    repository.save([replace(original, price=50.0)])
    assert [listing.price for listing in repository.all_listings()] == [50.0]


def test_two_sellers_of_one_book_share_the_book_row(repository, sample_listings):
    original = sample_listings[0]
    repository.save([original, replace(original, seller="OtherStore", price=70.0)])
    assert len(repository.all_listings()) == 2


def test_text_that_looks_like_sql_is_stored_as_plain_text(repository, sample_listings):
    sneaky = replace(sample_listings[0], title="Robert'); DROP TABLE listings;--")
    repository.save([sneaky])
    assert repository.all_listings()[0].title == sneaky.title


def test_database_path_can_come_from_environment(tmp_path, monkeypatch):
    path = tmp_path / "from_env.db"
    monkeypatch.setenv("BOOKAID_DB_PATH", str(path))
    ListingRepository()
    assert path.exists()
