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

    def stored_prices(self, isbn):
        return self.listings if isbn == HOBBIT.isbn else []

    def book(self, isbn):
        if isbn not in (HOBBIT.isbn, "054792822X"):
            raise ValueError(f"{isbn!r} is not a valid ISBN")
        return HOBBIT

    def prices_for(self, isbn, force_refresh=False, count_visit=True):
        self.price_requests.append((isbn, count_visit))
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


def test_home_page_has_search_box_with_built_in_filters(client):
    page = client.get("/").get_data(as_text=True)
    assert 'name="q"' in page and 'name="condition"' in page and 'name="max_price"' in page
    assert page.count("data-auto-submit") >= 2  # filters apply on change, no extra button


def test_search_applies_filters_to_lowest_price(client):
    page = client.get("/?q=hobbit&condition=new").get_data(as_text=True)
    assert "$10.99" in page and "$7.25" not in page


def test_search_says_when_no_stored_price_fits_the_filters(client):
    page = client.get("/?q=hobbit&max_price=5").get_data(as_text=True)
    assert "none match filters" in page


def test_search_results_link_to_book_page_with_the_same_filters(client):
    page = client.get("/?q=hobbit&condition=used&max_price=9").get_data(as_text=True)
    assert "/book/9780547928227?condition=used&amp;max_price=9" in page


def test_filters_stay_selected_after_searching(client):
    page = client.get("/?q=hobbit&condition=used&max_price=9").get_data(as_text=True)
    assert '<option value="used" selected>' in page and 'value="9"' in page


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


def test_book_page_has_no_separate_filter_button(client):
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert ">Filter<" not in page and f'action="/book/{HOBBIT.isbn}"' in page


def test_new_search_typed_on_a_book_page_goes_to_search_results_keeping_filters(client):
    resp = client.get(f"/book/{HOBBIT.isbn}?q=dune&condition=new")
    assert resp.status_code == 302
    assert resp.headers["Location"].startswith("/?") and "q=dune" in resp.headers["Location"]
    assert "condition=new" in resp.headers["Location"]


def test_book_page_says_when_filters_hide_every_price(client):
    page = client.get(f"/book/{HOBBIT.isbn}?max_price=1").get_data(as_text=True)
    assert "No prices match these filters." in page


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
    assert data[0] == {
        **vars(HOBBIT),
        "cheapest_price": 7.25,
        "has_prices": True,
        "url": "/book/9780547928227",
        "prices_url": "/api/prices/9780547928227?preview=1",
    }
    assert data[1]["cheapest_price"] is None and data[1]["has_prices"] is False


def test_api_search_accepts_the_same_filters(client):
    data = client.get("/api/search?q=hobbit&condition=new").get_json()
    assert data[0]["cheapest_price"] == 10.99 and data[0]["url"] == "/book/9780547928227?condition=new"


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


def test_search_rows_carry_a_preview_prices_link_with_the_filters(client):
    page = client.get("/?q=hobbit&condition=used").get_data(as_text=True)
    assert 'data-prices-url="/api/prices/9780547928227?preview=1&amp;condition=used"' in page
    assert "PARALLEL_CHECKS" in page


def test_preview_price_checks_are_not_counted_as_visits(client, service):
    client.get(f"/api/prices/{HOBBIT.isbn}?preview=1")
    client.get(f"/book/{HOBBIT.isbn}")
    assert service.price_requests == [(HOBBIT.isbn, False), (HOBBIT.isbn, True)]


def test_api_prices_reports_how_many_prices_exist_before_filtering(client):
    data = client.get(f"/api/prices/{HOBBIT.isbn}?max_price=1").get_json()
    assert data["listings"] == [] and data["unfiltered_count"] == 2


def test_only_priced_box_is_ticked_by_default(client):
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert 'name="only_priced" value="1" checked' in page and "const ONLY_PRICED = true;" in page


def test_only_priced_box_can_be_unticked(client):
    page = client.get("/?q=hobbit&only_priced=0").get_data(as_text=True)
    assert 'name="only_priced" value="1" checked' not in page and "const ONLY_PRICED = false;" in page


def test_ticked_box_wins_over_the_hidden_default(client):
    page = client.get("/?q=hobbit&only_priced=0&only_priced=1").get_data(as_text=True)
    assert "const ONLY_PRICED = true;" in page


def test_only_priced_box_is_not_on_book_pages(client):
    assert b'name="only_priced"' not in client.get(f"/book/{HOBBIT.isbn}").data
