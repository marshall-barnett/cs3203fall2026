"""CWE-79 guard: user text and book titles must be shown as plain text, never run as a script.

Mitigation under test: output encoding. Jinja escapes everything it prints, so < > & " ' arrive in
the browser as harmless text. These tests fail if someone turns escaping off (|safe, autoescape false)
or prints user input some other way.
"""

import re
from pathlib import Path

import pytest

import book_recommender
from app import create_app
from book_recommender import Book

SCRIPT = "<script>alert(1)</script>"
ATTRIBUTE_BREAKOUT = '"><img src=x onerror=alert(1)>'
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


class EmptyService:
    """A price service with no books, so the search page prints its 'No books found' message."""

    source_names = []

    def find_books(self, query):
        return []


@pytest.fixture
def client():
    app = create_app(EmptyService())
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


@pytest.fixture
def hostile_catalog(monkeypatch):
    """A catalog whose best seller has a malicious title, author and genre."""
    book = Book(SCRIPT, ATTRIBUTE_BREAKOUT, "<b>genre</b>", 1)
    monkeypatch.setattr(book_recommender, "CATALOG", [book])


def test_search_text_is_escaped_on_the_home_page(client):
    html = client.get("/", query_string={"q": SCRIPT}).data.decode()
    assert SCRIPT not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_search_text_cannot_break_out_of_the_search_box(client):
    html = client.get("/", query_string={"q": ATTRIBUTE_BREAKOUT}).data.decode()
    assert ATTRIBUTE_BREAKOUT not in html
    assert "&#34;&gt;&lt;img src=x onerror=alert(1)&gt;" in html


def test_best_seller_title_is_escaped_on_the_home_page(client, hostile_catalog):
    html = client.get("/").data.decode()
    assert SCRIPT not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "&lt;b&gt;genre&lt;/b&gt;" in html


def test_best_seller_link_is_url_encoded(client, hostile_catalog):
    html = client.get("/").data.decode()
    assert "href=\"/?q=%3Cscript%3E" in html


def test_books_you_read_text_is_escaped_on_the_recommendations_page(client):
    html = client.get("/recommendations", query_string={"books": SCRIPT}).data.decode()
    assert SCRIPT not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html


def test_books_you_read_cannot_break_out_of_the_text_box(client):
    html = client.get("/recommendations", query_string={"books": "</textarea><script>alert(1)</script>"}).data.decode()
    assert "</textarea><script>" not in html


def test_unknown_genre_is_not_printed_unescaped(client):
    html = client.get("/recommendations", query_string={"genre": SCRIPT}).data.decode()
    assert SCRIPT not in html


def test_api_answers_as_json_not_html(client, hostile_catalog):
    resp = client.get("/api/recommendations")
    assert resp.mimetype == "application/json"
    assert resp.get_json()["recommendations"][0]["title"] == SCRIPT


def test_api_error_is_json_not_html(client):
    many = ";".join(f"Book {number}" for number in range(60))
    resp = client.get("/api/recommendations", query_string={"books": many})
    assert resp.status_code == 400
    assert resp.mimetype == "application/json"


@pytest.mark.parametrize("template", sorted(TEMPLATES.glob("*.html")), ids=lambda path: path.name)
def test_templates_never_turn_escaping_off(template):
    text = template.read_text(encoding="utf-8")
    assert not re.search(r"\|\s*safe\b", text)
    assert "autoescape" not in text
    assert "Markup(" not in text
