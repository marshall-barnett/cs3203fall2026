"""End-to-end test: catalog -> stores -> SQLite -> website, with only the network faked."""

from dataclasses import replace

from fakes import FakeResponse, FakeSession, fixture_text

from app import create_app
from database import ListingRepository
from price_sort import PriceSorting
from scraper.catalog import BookCatalog
from scraper.fetcher import PoliteFetcher
from scraper.google_books import GoogleBooksSource
from scraper.service import PriceService
from scraper.structured_data import StoreSource

GOOGLE_SEARCH = "https://www.googleapis.com/books/v1/volumes?q=the+hobbit&maxResults=10&country=US&langRestrict=en"
GOOGLE_ISBN = "https://www.googleapis.com/books/v1/volumes?q=isbn%3A9780547928227&maxResults=20&country=US"
STORE_ROBOTS = "https://store.example/robots.txt"
STORE_PAGE = "https://store.example/isbn/9780547928227"


def build(tmp_path, policy):
    session = FakeSession(
        {
            GOOGLE_SEARCH: FakeResponse(fixture_text("google_hobbit.json")),
            GOOGLE_ISBN: FakeResponse(fixture_text("google_hobbit.json")),
            STORE_ROBOTS: FakeResponse("User-agent: *\nAllow: /"),
            STORE_PAGE: FakeResponse(fixture_text("store_work_page.html")),
        }
    )
    fetcher = PoliteFetcher(policy, session=session, sleep=lambda _: None)
    repository = ListingRepository(tmp_path / "books.db")
    sources = [
        GoogleBooksSource(fetcher, policy),
        StoreSource("Example Store", "https://store.example/isbn/{isbn}", fetcher, 20),
    ]
    return PriceService(BookCatalog(fetcher, policy), sources, repository, policy), repository, session


def test_search_then_book_page_shows_prices_from_every_store(tmp_path, policy):
    service, repository, session = build(tmp_path, replace(policy, max_editions_per_search=10))
    client = create_app(service).test_client()

    search_page = client.get("/?q=the hobbit").get_data(as_text=True)
    book_page = client.get("/book/9780547928227").get_data(as_text=True)

    assert "/book/9780547928227" in search_page
    for price in ("$8.99", "$16.69", "$22.29"):
        assert price in book_page
    assert book_page.index("$8.99") < book_page.index("$16.69")
    assert PriceSorting().sortListings(repository.listings_for("9780547928227"))[0].seller == "Google Play Books"
    assert STORE_ROBOTS in [call["url"] for call in session.calls]
