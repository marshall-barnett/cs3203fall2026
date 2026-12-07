"""Unit tests for the Google Books source and helpers (scraper/google_books.py)."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest
from fakes import HOBBIT, FakeFetcher, fixture_text

from listing import EBOOK, BookRef
from scraper.fetcher import FetchError
from scraper.google_books import GoogleBooksSource, api_key_from_environment, search_volumes, volume_to_book


@pytest.fixture
def source(policy):
    return GoogleBooksSource(FakeFetcher({"any": fixture_text("google_hobbit.json")}), policy)


def test_lookup_keeps_only_the_requested_isbn(source):
    assert [(listing.isbn, listing.price) for listing in source.lookup(HOBBIT)] == [("9780547928227", 8.99)]


def test_lookup_fills_in_listing_fields_and_labels_it_an_ebook(source):
    listing = source.lookup(HOBBIT)[0]
    assert (listing.title, listing.author, listing.condition, listing.source) == (
        "The Hobbit",
        "J.R.R. Tolkien",
        EBOOK,
        "Google Books",
    )
    assert listing.url.startswith("https://play.google.com/")


def test_lookup_searches_by_isbn_as_an_official_api(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    params = parse_qs(urlsplit(fetcher.urls[0]).query)
    assert params["q"] == ["isbn:9780547928227"]
    assert params["maxResults"] == [str(policy.max_results_per_source)]
    assert fetcher.calls[0]["official"] is True


def test_items_not_for_sale_or_not_in_dollars_are_skipped(policy):
    items = json.loads(fixture_text("google_books.json"))["items"]
    fetcher = FakeFetcher({"any": json.dumps({"items": items})})
    dune = BookRef("9780441172719", "Dune")
    assert [listing.price for listing in GoogleBooksSource(fetcher, policy).lookup(dune)] == [9.99]


def test_bad_json_raises_value_error(policy):
    with pytest.raises(ValueError):
        GoogleBooksSource(FakeFetcher({"any": "<html>not json</html>"}), policy).lookup(HOBBIT)


def test_download_errors_are_passed_on(policy):
    with pytest.raises(FetchError):
        GoogleBooksSource(FakeFetcher(error=FetchError("down")), policy).lookup(HOBBIT)


def test_search_volumes_returns_raw_items():
    fetcher = FakeFetcher({"any": fixture_text("google_books.json")})
    assert len(search_volumes(fetcher, "dune", 5)) == 3


def test_volume_to_book_prefers_first_valid_isbn_as_isbn13():
    item = {
        "volumeInfo": {"title": "Dune", "industryIdentifiers": [{"identifier": "bad"}, {"identifier": "0441172717"}]}
    }
    assert volume_to_book(item) == BookRef("9780441172719", "Dune", "")


def test_volume_without_isbn_gives_none():
    assert volume_to_book({"volumeInfo": {"title": "Pamphlet"}}) is None


def test_api_key_is_sent_when_set(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy, api_key="my-key").lookup(HOBBIT)
    assert parse_qs(urlsplit(fetcher.urls[0]).query)["key"] == ["my-key"]


def test_no_key_parameter_without_a_key(policy):
    fetcher = FakeFetcher()
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    assert "key" not in parse_qs(urlsplit(fetcher.urls[0]).query)


def test_api_key_comes_from_environment_only():
    assert api_key_from_environment({"GOOGLE_BOOKS_API_KEY": " abc "}) == "abc"
    assert api_key_from_environment({"GOOGLE_BOOKS_API_KEY": ""}) is None
    assert api_key_from_environment({}) is None


# The eBook of the same book, when the printed edition's ISBN isn't sold on Google Play

ISBN_SEARCH = "https://www.googleapis.com/books/v1/volumes?q=isbn"
EBOOK_SEARCH = "https://www.googleapis.com/books/v1/volumes?q=intitle"
PRINT_ONLY = {"volumeInfo": {"title": "The Hobbit"}, "saleInfo": {"saleability": "NOT_FOR_SALE"}}
NOT_FOR_SALE = json.dumps({"items": [PRINT_ONLY]})


def ebook(title, authors, amount=6.99, currency="USD"):
    return {
        "volumeInfo": {"title": title, "authors": authors, "industryIdentifiers": [{"identifier": "9780547951973"}]},
        "saleInfo": {
            "saleability": "FOR_SALE",
            "retailPrice": {"amount": amount, "currencyCode": currency},
            "buyLink": "https://play.google.com/store/books/details?id=hobbit-ebook",
        },
    }


def ebook_fetcher(*items):
    return FakeFetcher({ISBN_SEARCH: NOT_FOR_SALE, EBOOK_SEARCH: json.dumps({"items": list(items)})})


def test_ebook_of_the_same_book_is_shown_on_the_printed_editions_page(policy):
    found = GoogleBooksSource(ebook_fetcher(ebook("The Hobbit", ["J. R. R. Tolkien"])), policy).lookup(HOBBIT)
    assert [(item.isbn, item.price, item.condition, item.seller) for item in found] == [
        (HOBBIT.isbn, 6.99, EBOOK, "Google Play Books")
    ]
    assert found[0].url == "https://play.google.com/store/books/details?id=hobbit-ebook"


def test_ebook_search_asks_for_paid_ebooks_by_title_and_author(policy):
    fetcher = ebook_fetcher()
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    params = parse_qs(urlsplit(fetcher.urls[1]).query)
    assert params["q"] == ['intitle:"the hobbit" inauthor:"tolkien"']
    assert params["filter"] == ["paid-ebooks"] and fetcher.calls[1]["official"] is True


def test_subtitles_case_and_punctuation_do_not_stop_a_match(policy):
    item = ebook("THE HOBBIT: Or There and Back Again", ["Tolkien, J.R.R."])
    hobbit = BookRef(HOBBIT.isbn, "The Hobbit!", "J.R.R. Tolkien")
    assert len(GoogleBooksSource(ebook_fetcher(item), policy).lookup(hobbit)) == 1


@pytest.mark.parametrize(
    "item",
    [
        ebook("The Hobbit Companion", ["J. R. R. Tolkien"]),
        ebook("The Hobbit", ["Someone Else"]),
        ebook("The Hobbit", ["J. R. R. Tolkien"], currency="GBP"),
    ],
)
def test_a_different_book_author_or_currency_is_not_shown(policy, item):
    assert GoogleBooksSource(ebook_fetcher(item), policy).lookup(HOBBIT) == []


def test_only_the_first_matching_ebook_is_shown(policy):
    items = (ebook("The Hobbit", ["Tolkien"], 6.99), ebook("The Hobbit", ["Tolkien"], 5.99))
    assert [item.price for item in GoogleBooksSource(ebook_fetcher(*items), policy).lookup(HOBBIT)] == [6.99]


def test_no_ebook_search_when_the_exact_isbn_is_for_sale(policy):
    fetcher = FakeFetcher({"any": fixture_text("google_hobbit.json")})
    GoogleBooksSource(fetcher, policy).lookup(HOBBIT)
    assert len(fetcher.calls) == 1


def test_no_ebook_search_for_a_book_without_a_title(policy):
    fetcher = ebook_fetcher(ebook("The Hobbit", ["Tolkien"]))
    assert GoogleBooksSource(fetcher, policy).lookup(BookRef(HOBBIT.isbn)) == []
    assert len(fetcher.calls) == 1


def test_author_is_left_out_of_the_search_when_unknown(policy):
    fetcher = ebook_fetcher()
    GoogleBooksSource(fetcher, policy).lookup(BookRef(HOBBIT.isbn, "The Hobbit"))
    assert parse_qs(urlsplit(fetcher.urls[1]).query)["q"] == ['intitle:"the hobbit"']


def test_initials_alone_do_not_count_as_the_same_author(policy):
    rowling = BookRef(HOBBIT.isbn, "The Hobbit", "J. K. Rowling")
    item = ebook("The Hobbit", ["J. R. R. Tolkien"])
    assert GoogleBooksSource(ebook_fetcher(item), policy).lookup(rowling) == []
