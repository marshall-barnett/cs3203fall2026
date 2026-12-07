"""Best Price Book Aid - web app.

Pages
  /                  search for a book; lists matching editions
  /book/<isbn>       prices for one edition across every store (checked live if stale)

JSON API
  /api/search?q=...  matching editions
  /api/prices/<isbn> prices for one edition (?preview=1: don't count as a visit;
                     the search page uses this to fill in each edition's price)
  /health            health check for Render / CI

BookFilter (book_filter.py) owns the search bar and the search results: which
editions match, the results table, and the "Only show books with prices" box.

PriceSort (price_sort.py) puts the results in price order: the search results
by each edition's lowest price, and each book's prices. The "Sort by" dropdown
(?sort=low or ?sort=high) picks cheapest or most expensive first.

Plug-in point for the home page's "Popular books" list (ViaTaylorM):
  _popular_books()
"""

import os
from dataclasses import asdict

from flask import Flask, abort, current_app, jsonify, render_template, request, url_for

from book_filter import only_priced, search_results
from price_sort import LOW_TO_HIGH, SORT_ORDERS, PriceSorting, chosen_order

SERVICE_KEY = "price_service"
DEFAULT_PORT = 5000
BAD_REQUEST = 400
NOT_FOUND = 404
PREVIEW_FLAG = "preview"
RECOMMENDATION_LIMIT = 5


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

    Search the catalog for books by this author and books with a similar title.
    Editions without stored prices, the selected title and duplicate ISBNs are
    omitted.
    """
    service = _service()
    candidates = []
    if book.author.strip():
        candidates.extend(service.find_books(book.author))
    if book.title.strip():
        candidates.extend(service.find_books(book.title))
    return _unique_recommendations(candidates, book, service)[:RECOMMENDATION_LIMIT]


def _unique_recommendations(candidates: list, book, service) -> list:
    """Keep priced, unique ISBNs, excluding editions of the selected title."""
    seen = {book.isbn}
    title = book.title.casefold().strip()
    recommendations = []
    for candidate in candidates:
        if candidate.isbn in seen or candidate.title.casefold().strip() == title:
            continue
        seen.add(candidate.isbn)
        if service.stored_prices(candidate.isbn):
            recommendations.append(candidate)
    return recommendations


# Shared logic


def _editions(query: str, order: str = LOW_TO_HIGH) -> list[dict]:
    """BookFilter's matching editions with their lowest stored price, sorted by PriceSort."""
    rows = search_results(
        _service(),
        query,
        book_url=lambda isbn: url_for("book_page", isbn=isbn, **_sort_arg(order)),
        prices_url=lambda isbn: url_for("api_prices", isbn=isbn, **{PREVIEW_FLAG: 1}),
    )
    return PriceSorting().sortEditions(rows, order)


def _sort_arg(order: str) -> dict:
    """?sort=... for links, left out when it is the default (low to high)."""
    return {} if order == LOW_TO_HIGH else {"sort": order}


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
