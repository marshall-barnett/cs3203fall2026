"""Integration tests for the website routes (app.py), with the price service faked."""

from datetime import datetime, timezone

import pytest
from fakes import HOBBIT

from app import create_app
from listing import NEW, USED, BookRef, Listing

CHECKED = datetime(2026, 12, 3, 15, 30, tzinfo=timezone.utc)


def listing(price, condition, seller, url="https://store.example/hobbit"):
    return Listing(HOBBIT.title, HOBBIT.author, HOBBIT.isbn, seller, price, condition, url, seller)


class FakeService:
    source_names = ["Google Books", "Example Store"]

    def __init__(self):
        self.listings = [listing(7.25, USED, "UsedShelf"), listing(10.99, NEW, "Example Store")]
        self.price_requests = []

    def find_books(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("keyword must not be empty")
        return [HOBBIT, BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien")]

    def cheapest_price(self, isbn):
        return 7.25 if isbn == HOBBIT.isbn else None

    def book(self, isbn):
        if isbn not in (HOBBIT.isbn, "054792822X"):
            raise ValueError(f"{isbn!r} is not a valid ISBN")
        return HOBBIT

    def prices_for(self, isbn, force_refresh=False):
        self.price_requests.append(isbn)
        return self.listings

    def last_checked_at(self, isbn):
        return CHECKED


@pytest.fixture
def service():
    return FakeService()


@pytest.fixture
def client(service):
    app = create_app(service)
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200 and resp.get_json() == {"status": "ok"}


def test_home_page_has_search_box(client):
    resp = client.get("/")
    assert resp.status_code == 200 and b'name="q"' in resp.data


def test_search_lists_editions_with_lowest_known_price(client):
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert "/book/9780547928227" in page and "$7.25" in page
    assert "The Hobbit (Deluxe)" in page and "check prices" in page


def test_blank_search_shows_the_form_only(client):
    assert b"No books found" not in client.get("/?q=%20%20").data


def test_book_page_shows_prices_cheapest_first_and_when_checked(client):
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert page.index("$7.25") < page.index("$10.99")
    assert "Dec 03, 2026 at 15:30 UTC" in page and "Google Books, Example Store" in page


def test_book_page_filters_by_condition(client):
    page = client.get(f"/book/{HOBBIT.isbn}?condition=new").get_data(as_text=True)
    assert "$10.99" in page and "$7.25" not in page


def test_book_page_max_price_filter_uses_price_sort(client):
    page = client.get(f"/book/{HOBBIT.isbn}?max_price=8").get_data(as_text=True)
    assert "$7.25" in page and "$10.99" not in page


@pytest.mark.parametrize("bad", ["abc", "-5", ""])
def test_bad_max_price_is_ignored(client, bad):
    assert "$10.99" in client.get(f"/book/{HOBBIT.isbn}?max_price={bad}").get_data(as_text=True)


def test_invalid_isbn_page_is_404(client):
    assert client.get("/book/not-an-isbn").status_code == 404


def test_page_text_from_stores_is_escaped(client, service):
    service.listings = [listing(5.0, USED, "<script>alert(1)</script>")]
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in page and "&lt;script&gt;" in page


def test_api_search_returns_editions(client):
    data = client.get("/api/search?q=hobbit").get_json()
    assert data[0] == {**vars(HOBBIT), "cheapest_price": 7.25, "url": "/book/9780547928227"}


def test_api_search_without_query_is_400(client):
    assert client.get("/api/search").status_code == 400


def test_api_prices_returns_book_listings_and_check_time(client):
    data = client.get(f"/api/prices/{HOBBIT.isbn}").get_json()
    assert data["book"]["title"] == "The Hobbit"
    assert [item["price"] for item in data["listings"]] == [7.25, 10.99]
    assert data["checked_at"] == CHECKED.isoformat()


def test_api_prices_invalid_isbn_is_400(client):
    assert client.get("/api/prices/nope").status_code == 400


def test_importing_the_app_does_not_build_the_real_service():
    import app

    assert app.app.extensions["price_service"] is None
