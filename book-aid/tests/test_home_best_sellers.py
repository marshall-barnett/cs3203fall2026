"""The home page shows the best selling books before the visitor uses the search bar."""

import pytest

from app import create_app

FIRST_BEST_SELLER = "To Kill a Mockingbird"


class FakeService:
    source_names = []

    def find_books(self, query):
        return []


@pytest.fixture
def client():
    app = create_app(FakeService())
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


def test_home_page_lists_best_sellers_with_no_search(client):
    html = client.get("/").data.decode()
    assert "Best selling books" in html
    assert FIRST_BEST_SELLER in html


def test_best_sellers_are_in_rank_order(client):
    html = client.get("/").data.decode()
    assert html.index("To Kill a Mockingbird") < html.index("1984") < html.index("The Hobbit")


def test_each_best_seller_links_to_the_price_search(client):
    assert "/?q=1984" in client.get("/").data.decode()


def test_best_sellers_hide_once_a_search_is_made(client):
    assert "Best selling books" not in client.get("/", query_string={"q": "zzz"}).data.decode()


def test_recommendations_page_shows_best_sellers_by_default(client):
    assert FIRST_BEST_SELLER in client.get("/recommendations").data.decode()


def test_recommendations_page_hides_books_already_read(client):
    html = client.get("/recommendations", query_string={"books": FIRST_BEST_SELLER}).data.decode()
    assert f"<td><a href=\"/?q=To+Kill+a+Mockingbird\">{FIRST_BEST_SELLER}</a></td>" not in html


def test_recommendations_page_genre_filter(client):
    html = client.get("/recommendations", query_string={"genre": "fantasy"}).data.decode()
    assert "The Hobbit" in html
    assert FIRST_BEST_SELLER not in html


def test_recommendations_page_unknown_genre_message(client):
    assert b"No books match" in client.get("/recommendations", query_string={"genre": "nonexistent"}).data


def test_api_returns_ranked_json(client):
    data = client.get("/api/recommendations").get_json()["recommendations"]
    assert [book["rank"] for book in data] == [1, 2, 3, 4, 5]
    assert data[0]["title"] == FIRST_BEST_SELLER


def test_api_rejects_too_many_books(client):
    many = ";".join(f"Book {number}" for number in range(60))
    assert client.get("/api/recommendations", query_string={"books": many}).status_code == 400
