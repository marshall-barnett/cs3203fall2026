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
        self.listings = [listing(10.99, NEW, "Example Store"), listing(7.25, USED, "UsedShelf")]
        self.price_requests = []

    def find_books(self, query):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("keyword must not be empty")
        return [HOBBIT, BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien")]

    def stored_prices(self, isbn):
        """Like the real service: stored prices, cheapest first."""
        found = self.listings if isbn == HOBBIT.isbn else []
        return sorted(found, key=lambda item: item.price)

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


def test_home_page_has_search_box_without_condition_or_price_filters(client):
    page = client.get("/").get_data(as_text=True)
    assert 'name="q"' in page
    assert 'name="condition"' not in page and 'name="max_price"' not in page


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


def test_search_box_on_a_book_page_searches_from_the_home_page(client):
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert ">Filter<" not in page and 'action="/"' in page


def test_book_page_says_when_no_store_has_a_price(client, service):
    service.listings = []
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert "No prices found for this edition right now." in page


def test_old_filter_links_are_ignored(client):
    page = client.get(f"/book/{HOBBIT.isbn}?condition=new&max_price=1").get_data(as_text=True)
    assert "$7.25" in page and "$10.99" in page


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
        "url": "/book/9780547928227",
        "prices_url": "/api/prices/9780547928227?preview=1",
    }
    assert data[1]["cheapest_price"] is None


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


def test_search_rows_carry_a_preview_prices_link_and_sort_data(client):
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert 'data-prices-url="/api/prices/9780547928227?preview=1"' in page
    assert 'data-order="0"' in page and 'data-lowest="7.25"' in page
    assert "PARALLEL_CHECKS" in page and "sortRows()" in page


def test_preview_price_checks_are_not_counted_as_visits(client, service):
    client.get(f"/api/prices/{HOBBIT.isbn}?preview=1")
    client.get(f"/book/{HOBBIT.isbn}")
    assert service.price_requests == [(HOBBIT.isbn, False), (HOBBIT.isbn, True)]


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


def test_search_results_are_sorted_cheapest_first_by_price_sort(client, service):
    deluxe = listing(3.00, NEW, "PageTurner")
    service.stored_prices = lambda isbn: [deluxe] if isbn == "9780618260300" else service.listings
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert page.index("/book/9780618260300") < page.index("/book/9780547928227")


def test_search_results_put_editions_without_a_price_last(client, service):
    service.find_books = lambda query: [BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien"), HOBBIT]
    data = client.get("/api/search?q=hobbit").get_json()
    assert [row["isbn"] for row in data] == [HOBBIT.isbn, "9780618260300"]


def test_book_page_prices_are_sorted_by_price_sort(client, service):
    service.listings = [listing(10.99, NEW, "Example Store"), listing(7.25, USED, "UsedShelf")]
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert page.index("$7.25") < page.index("$10.99")


def test_results_page_has_a_sort_by_dropdown_defaulting_to_low_to_high(client):
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert 'name="sort"' in page and '<option value="low" selected>' in page
    assert "const MOST_EXPENSIVE_FIRST = false;" in page


def test_search_results_can_be_sorted_high_to_low(client, service):
    deluxe = listing(3.00, NEW, "PageTurner")
    service.stored_prices = lambda isbn: [deluxe] if isbn == "9780618260300" else service.listings
    page = client.get("/?q=hobbit&sort=high").get_data(as_text=True)
    assert page.index("/book/9780547928227") < page.index("/book/9780618260300")
    assert '<option value="high" selected>' in page and "const MOST_EXPENSIVE_FIRST = true;" in page


def test_sort_dropdown_keeps_the_search(client):
    page = client.get("/?q=hobbit").get_data(as_text=True)
    assert '<input type="hidden" name="q" value="hobbit">' in page


def test_high_to_low_carries_over_to_book_pages_and_new_searches(client):
    page = client.get("/?q=hobbit&sort=high").get_data(as_text=True)
    assert "/book/9780547928227?sort=high" in page
    assert '<input type="hidden" name="sort" value="high">' in page


def test_book_page_can_be_sorted_high_to_low_and_still_marks_the_cheapest(client):
    page = client.get(f"/book/{HOBBIT.isbn}?sort=high").get_data(as_text=True)
    assert page.index("$10.99") < page.index("$7.25") and "most expensive first" in page
    assert '<tr class="best">\n          <td class="price">$7.25' in page


def test_unknown_sort_value_falls_back_to_low_to_high(client):
    page = client.get(f"/book/{HOBBIT.isbn}?sort=sideways").get_data(as_text=True)
    assert page.index("$7.25") < page.index("$10.99")


def test_api_search_accepts_sort(client):
    data = client.get("/api/search?q=hobbit&sort=high").get_json()
    assert data[0]["cheapest_price"] == 7.25 and data[0]["url"] == "/book/9780547928227?sort=high"


def test_price_preview_stays_cheapest_first_when_sorting_high_to_low(client):
    page = client.get("/?q=hobbit&sort=high").get_data(as_text=True)
    assert 'data-prices-url="/api/prices/9780547928227?preview=1"' in page


def test_home_page_hides_popular_books_until_that_component_fills_them(client):
    assert b"Popular books" not in client.get("/").data


def test_home_page_lists_popular_books_when_the_plug_in_returns_some(client, monkeypatch):
    import app

    monkeypatch.setattr(app, "_popular_books", lambda: [HOBBIT])
    page = client.get("/").get_data(as_text=True)
    assert "Popular books" in page and f"/book/{HOBBIT.isbn}" in page
    assert "Popular books" not in client.get("/?q=hobbit").get_data(as_text=True)


def test_book_page_hides_recommendations_when_catalog_has_no_other_matches(client, service):
    service.find_books = lambda query: [HOBBIT]
    assert b"You might also like" not in client.get(f"/book/{HOBBIT.isbn}").data


def test_book_page_recommends_other_author_and_title_matches_once(client, service):
    deluxe = BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien")
    other_edition = BookRef("9780007525492", "The Hobbit", "J.R.R. Tolkien")
    unpriced = BookRef("9780441172719", "Dune", "Frank Herbert")
    queries = []

    def find_books(query):
        queries.append(query)
        return [HOBBIT, other_edition, deluxe, unpriced, deluxe]

    service.find_books = find_books
    service.stored_prices = lambda isbn: [listing(10.0, NEW, "Example Store")] if isbn == deluxe.isbn else []
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert queries == ["J.R.R. Tolkien", "The Hobbit"]
    assert page.count("/book/9780618260300") == 1
    assert "/book/9780007525492" not in page
    assert "/book/9780441172719" not in page
    assert "You might also like" in page


def test_book_page_lists_recommendations_when_the_plug_in_returns_some(client, monkeypatch):
    import app

    deluxe = BookRef("9780618260300", "The Hobbit (Deluxe)", "J.R.R. Tolkien")
    monkeypatch.setattr(app, "_recommendations", lambda book: [deluxe])
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert "You might also like" in page and "/book/9780618260300" in page


def test_book_page_labels_ebook_prices(client, service):
    service.listings = [listing(6.99, "ebook", "Google Play Books"), listing(10.99, NEW, "Example Store")]
    page = client.get(f"/book/{HOBBIT.isbn}").get_data(as_text=True)
    assert "<td>eBook</td>" in page and "<td>New</td>" in page
