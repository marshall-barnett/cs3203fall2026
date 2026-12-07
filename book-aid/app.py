"""Best Price Book Aid - web app.

Pages
  /                  search for a book; lists matching editions
  /book/<isbn>       prices for one edition across every store (checked live if stale)

JSON API
  /api/search?q=...  matching editions
  /api/prices/<isbn> prices for one edition (?preview=1: don't count as a visit;
                     the search page uses this to fill in each edition's price)
  /health            health check for Render / CI

PriceSort (price_sort.py) puts the results in price order: the search results
by each edition's lowest price, and each book's prices. The "Sort by" dropdown
(?sort=low or ?sort=high) picks cheapest or most expensive first.

Plug-in points for teammates' components (each returns nothing until filled in):
  _popular_books()       home page "Popular books" list (ViaTaylorM)
  _recommendations(book) book page "You might also like" list (Daouda)
"""

import os
from dataclasses import asdict

from flask import Flask, abort, current_app, jsonify, render_template, request, url_for

from price_sort import LOW_TO_HIGH, SORT_ORDERS, PriceSorting, chosen_order

SERVICE_KEY = "price_service"
DEFAULT_PORT = 5000
BAD_REQUEST = 400
NOT_FOUND = 404
PREVIEW_FLAG = "preview"
ONLY_PRICED = "only_priced"
CHECKED = "1"


def create_app(service=None) -> Flask:
    """Build the app. Tests pass a fake service; otherwise a real one is built on first use."""
    app = Flask(__name__)
    app.extensions[SERVICE_KEY] = service
    _add_routes(app)
    return app


def _service():
    if current_app.extensions[SERVICE_KEY] is None:
        current_app.extensions[SERVICE_KEY] = _build_real_service()
    return current_app.extensions[SERVICE_KEY]


def _build_real_service():
    from scraper.refresher import background_refresh_enabled, start_background_refresh
    from scraper.wiring import build_price_service
    from security_settings import get_policy

    service = build_price_service()
    if background_refresh_enabled():
        start_background_refresh(service, get_policy())
    return service


def _add_routes(app: Flask) -> None:
    app.add_url_rule("/", view_func=index)
    app.add_url_rule("/book/<isbn>", view_func=book_page)
    app.add_url_rule("/api/search", view_func=api_search)
    app.add_url_rule("/api/prices/<isbn>", view_func=api_prices)
    app.add_url_rule("/health", view_func=health)


# Pages


def index():
    query = request.args.get("q", "").strip()
    order = chosen_order(request.args.get("sort"))
    page = {
        "q": query,
        "editions": [],
        "error": None,
        "only_priced": only_priced(request.args),
        "sort_order": order,
        "sort_orders": SORT_ORDERS,
        "popular": [] if query else _popular_books(),
    }
    if query:
        try:
            page["editions"] = _editions(query, order)
        except (TypeError, ValueError) as error:
            page["error"] = str(error)
    return render_template("index.html", **page)


def book_page(isbn):
    try:
        view = _prices_view(isbn, request.args)
    except ValueError:
        abort(NOT_FOUND)
    return render_template(
        "book.html", **view, q="", sort_orders=SORT_ORDERS, recommendations=_recommendations(view["book"])
    )


# JSON API


def api_search():
    try:
        return jsonify(_editions(request.args.get("q", ""), chosen_order(request.args.get("sort"))))
    except (TypeError, ValueError) as error:
        return jsonify({"error": str(error)}), BAD_REQUEST


def api_prices(isbn):
    try:
        view = _prices_view(isbn, request.args)
    except ValueError as error:
        return jsonify({"error": str(error)}), BAD_REQUEST
    return jsonify(
        {
            "book": asdict(view["book"]),
            "checked_at": view["checked_at"].isoformat() if view["checked_at"] else None,
            "listings": [asdict(listing) for listing in view["listings"]],
        }
    )


def health():
    return {"status": "ok"}


# Plug-in points for teammates' components


def _popular_books() -> list:
    """The home page's "Popular books" list: editions with .isbn and .title.

    ViaTaylorM's component fills this in. The data it needs is ready in
    ListingRepository.popular_books(n), which reads how often each edition
    has been looked up. Until then the list is empty and the section is hidden.
    """
    return []


def _recommendations(book) -> list:
    """The book page's "You might also like" list: editions with .isbn and .title.

    Daouda's Book Recommender fills this in. Until then the list is empty and
    the section is hidden.
    """
    return []


# Shared logic


def _editions(query: str, order: str = LOW_TO_HIGH) -> list[dict]:
    """Matching editions with their lowest stored price (no live check here), sorted by PriceSort."""
    service = _service()
    rows = [_edition_row(book, service.stored_prices(book.isbn), order) for book in service.find_books(query)]
    return PriceSorting().sortEditions(rows, order)


def _edition_row(book, stored: list, order: str) -> dict:
    listings = PriceSorting().sortListings(stored)  # always low to high: the first one is the cheapest
    return {
        **asdict(book),
        "cheapest_price": listings[0].price if listings else None,
        "url": url_for("book_page", isbn=book.isbn, **_sort_arg(order)),
        "prices_url": url_for("api_prices", isbn=book.isbn, **{PREVIEW_FLAG: 1}),
    }


def _sort_arg(order: str) -> dict:
    """?sort=... for links, left out when it is the default (low to high)."""
    return {} if order == LOW_TO_HIGH else {"sort": order}


def only_priced(args) -> bool:
    """The "Only show books with prices" box: on unless the visitor unticked it.

    The form sends a hidden "0" before the checkbox's "1", so the last value
    is the box's state; a first visit with neither means the default, on.
    """
    values = args.getlist(ONLY_PRICED)
    return values[-1] == CHECKED if values else True


def _prices_view(isbn: str, args) -> dict:
    service = _service()
    book = service.book(isbn)
    listings = service.prices_for(book.isbn, count_visit=not args.get(PREVIEW_FLAG))
    order = chosen_order(args.get("sort"))
    return {
        "book": book,
        "title": book.title or (listings[0].title if listings else book.isbn),
        "listings": PriceSorting().sortListings(listings, order),
        "sort_order": order,
        "checked_at": service.last_checked_at(book.isbn),
        "sources": service.source_names,
    }


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", DEFAULT_PORT)), debug=True)
