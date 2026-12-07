"""Tests for saving the amount sold with each listing (database.py and scraper/service.py)."""

import sqlite3

import pytest
from fakes import HOBBIT

from database import ListingRepository
from listing import AMOUNT_SOLD_NOT_FOUND, Listing
from scraper.service import AMOUNT_SOLD_LOOKUPS_PER_BOOK, PriceService

STORE_URL = "https://store.example/hobbit"
OTHER_URL = "https://other.example/hobbit"


class StubCatalog:
    def find(self, query):
        return [HOBBIT]


class StubSource:
    name = "Store"

    def __init__(self, listings):
        self.listings = listings

    def lookup(self, book):
        return self.listings


class StubAmountReader:
    def __init__(self, amounts):
        self.amounts = amounts
        self.urls = []

    def amount_sold(self, url):
        self.urls.append(url)
        return self.amounts.get(url, AMOUNT_SOLD_NOT_FOUND)


def store_listing(price, url):
    return Listing(HOBBIT.title, HOBBIT.author, HOBBIT.isbn, "Store", price, "used", url, "Store")


@pytest.fixture
def repository(tmp_path):
    repository = ListingRepository(tmp_path / "books.db")
    repository.save_book(HOBBIT)
    return repository


def make_service(repository, policy, listings, reader):
    return PriceService(StubCatalog(), [StubSource(listings)], repository, policy, amount_reader=reader)


def make_due(repository):
    """Mark the book as viewed and never checked, so refresh_due() picks it up."""
    repository.record_request(HOBBIT.isbn)


def test_a_new_listing_says_amount_sold_not_found():
    assert store_listing(10.0, STORE_URL).amount_sold == AMOUNT_SOLD_NOT_FOUND


def test_amount_sold_is_saved_as_text_with_the_listing(repository):
    repository.replace_listings(HOBBIT.isbn, "Store", [store_listing(10.0, STORE_URL)])
    repository.save_amount_sold(HOBBIT.isbn, STORE_URL, "1234")
    assert repository.listings_for(HOBBIT.isbn)[0].amount_sold == "1234"


def test_saving_an_amount_only_changes_the_listing_with_that_url(repository):
    listings = [store_listing(10.0, STORE_URL), store_listing(12.0, OTHER_URL)]
    repository.replace_listings(HOBBIT.isbn, "Store", listings)
    repository.save_amount_sold(HOBBIT.isbn, STORE_URL, "7")
    assert [saved.amount_sold for saved in repository.listings_for(HOBBIT.isbn)] == ["7", AMOUNT_SOLD_NOT_FOUND]


def test_database_made_before_amount_sold_existed_is_upgraded_and_keeps_its_rows(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE books (isbn TEXT PRIMARY KEY, title TEXT NOT NULL DEFAULT '', author TEXT NOT NULL DEFAULT '',
                request_count INTEGER NOT NULL DEFAULT 0, last_requested_at TEXT, last_checked_at TEXT);
            CREATE TABLE listings (id INTEGER PRIMARY KEY, isbn TEXT NOT NULL, seller TEXT NOT NULL,
                price REAL NOT NULL, condition TEXT NOT NULL, url TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL, scraped_at TEXT NOT NULL);
            INSERT INTO books (isbn, title) VALUES ('9780547928227', 'The Hobbit');
            INSERT INTO listings (isbn, seller, price, condition, url, source, scraped_at)
                VALUES ('9780547928227', 'Old Store', 9.5, 'used', 'https://old.example/x', 'Old', 'then');
            """
        )
    repository = ListingRepository(path)
    [saved] = repository.listings_for(HOBBIT.isbn)
    assert (saved.seller, saved.price, saved.amount_sold) == ("Old Store", 9.5, AMOUNT_SOLD_NOT_FOUND)
    ListingRepository(path)  # opening it a second time must not try to add the column again


def test_refresh_due_saves_the_amount_found_on_each_seller_page(repository, policy):
    reader = StubAmountReader({STORE_URL: "1234"})
    service = make_service(repository, policy, [store_listing(10.0, STORE_URL), store_listing(12.0, OTHER_URL)], reader)
    make_due(repository)
    service.refresh_due()
    amounts = {saved.url: saved.amount_sold for saved in repository.listings_for(HOBBIT.isbn)}
    assert amounts == {STORE_URL: "1234", OTHER_URL: AMOUNT_SOLD_NOT_FOUND}


def test_only_the_cheapest_listings_get_their_pages_checked(repository, policy):
    count = AMOUNT_SOLD_LOOKUPS_PER_BOOK + 2
    listings = [store_listing(10.0 + number, f"https://store.example/{number}") for number in range(count)]
    reader = StubAmountReader({})
    make_due(repository)
    make_service(repository, policy, listings, reader).refresh_due()
    assert reader.urls == [f"https://store.example/{number}" for number in range(AMOUNT_SOLD_LOOKUPS_PER_BOOK)]


def test_no_reader_means_no_page_checks(repository, policy):
    service = PriceService(StubCatalog(), [StubSource([store_listing(10.0, STORE_URL)])], repository, policy)
    make_due(repository)
    assert service.refresh_due() == 1
    assert repository.listings_for(HOBBIT.isbn)[0].amount_sold == AMOUNT_SOLD_NOT_FOUND


def test_a_fresh_check_resets_amounts_until_the_pages_are_read_again(repository, policy):
    repository.replace_listings(HOBBIT.isbn, "Store", [store_listing(10.0, STORE_URL)])
    repository.save_amount_sold(HOBBIT.isbn, STORE_URL, "99")
    service = make_service(repository, policy, [store_listing(10.0, STORE_URL)], StubAmountReader({}))
    service.refresh(HOBBIT)
    assert repository.listings_for(HOBBIT.isbn)[0].amount_sold == AMOUNT_SOLD_NOT_FOUND
