"""BookFilter component (Mohammad Mian, Group G): the search bar and its results.

BookFilter owns everything between "the visitor typed something" and "here is
the list of matching editions":
  * the search bar: templates/_search_bar.html, including the
    "Only show books with prices" box (only_priced)
  * which editions match the search: matching_editions, using the
    BookKeywordFilter class (book_keyword_filter.py)
  * the results table: search_results builds its rows and
    templates/_results.html shows them, filling in each edition's
    price from the scraper's /api/prices/<isbn> after the page loads

It uses two other components and does not change them:
  * the scraper finds candidate editions online (PriceService.find_books)
    and gives each one's stored prices, cheapest first (stored_prices)
  * PriceSort puts the finished rows in price order (app.py calls it)
"""

from dataclasses import asdict

from book_keyword_filter import BookKeywordFilter
from isbn import normalize_isbn

ONLY_PRICED = "only_priced"
CHECKED = "1"


def only_priced(args) -> bool:
    """The "Only show books with prices" box: on unless the visitor unticked it.

    The form sends a hidden "0" before the checkbox's "1", so the last value
    is the box's state; a first visit with neither means the default, on.
    """
    values = args.getlist(ONLY_PRICED)
    return values[-1] == CHECKED if values else True


def matching_editions(books: list, query: str) -> list:
    """The editions whose title, author or ISBN contain every word of the query.

    The online catalog returns loose matches (any word, or words only in a
    book's description), so this keeps the ones that really match, in the
    catalog's order. Two cases keep the catalog's list as it is:
      * the query is an ISBN: the catalog already matched it exactly, and
        it may be written differently (ISBN-10, dashes) from the stored one
      * no edition matches every word: showing the catalog's best guesses is
        more useful than an empty page
    """
    if normalize_isbn(query):
        return list(books)
    by_isbn = {book.isbn: book for book in books}
    rows = [asdict(book) for book in books]
    matches = BookKeywordFilter().filterBooksByCourseKeyword(rows, query)
    return [by_isbn[row["isbn"]] for row in matches] or list(books)


def search_results(service, query: str, book_url, prices_url) -> list[dict]:
    """One results-table row per matching edition, with its lowest stored price.

    book_url(isbn) and prices_url(isbn) give each row's links (app.py passes
    them in, so this module needs no web framework). No store is checked here:
    a row's price is what the scraper has already stored, or None, and the
    page fills in the rest. The rows are not sorted; PriceSort does that.
    """
    books = matching_editions(service.find_books(query), query)
    return [_row(book, service.stored_prices(book.isbn), book_url, prices_url) for book in books]


def _row(book, stored: list, book_url, prices_url) -> dict:
    return {
        **asdict(book),
        "cheapest_price": stored[0].price if stored else None,  # stored_prices is cheapest first
        "url": book_url(book.isbn),
        "prices_url": prices_url(book.isbn),
    }
