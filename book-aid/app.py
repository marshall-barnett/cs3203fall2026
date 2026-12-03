"""Best Price Book Aid - web app.

Pages
  /                  search for a book; lists matching editions
  /book/<isbn>       prices for one edition across every store (checked live if stale)

JSON API
  /api/search?q=...  matching editions
  /api/prices/<isbn> prices for one edition
  /health            health check for Render / CI
"""

import os
from dataclasses import asdict

from flask import Flask, abort, current_app, jsonify, render_template, request

from listing import CONDITIONS
from price_sort import PriceSorting
from validation import validate_price

SERVICE_KEY = "price_service"
DEFAULT_PORT = 5000
BAD_REQUEST = 400
NOT_FOUND = 404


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
    if not query:
        return render_template("index.html", q="", editions=[], error=None)
    try:
        editions = _editions(query)
    except (TypeError, ValueError) as error:
        return render_template("index.html", q=query, editions=[], error=str(error))
    return render_template("index.html", q=query, editions=editions, error=None)


def book_page(isbn):
    try:
        view = _prices_view(isbn, request.args)
    except ValueError:
        abort(NOT_FOUND)
    return render_template("book.html", **view, conditions=CONDITIONS, args=request.args)


# JSON API


def api_search():
    try:
        return jsonify(_editions(request.args.get("q", "")))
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


# Shared logic


def _editions(query: str) -> list[dict]:
    """Matching editions with the cheapest price already stored for each (no live check here)."""
    service = _service()
    return [
        {**asdict(book), "cheapest_price": service.cheapest_price(book.isbn), "url": f"/book/{book.isbn}"}
        for book in service.find_books(query)
    ]


def _prices_view(isbn: str, args) -> dict:
    service = _service()
    book = service.book(isbn)
    listings = service.prices_for(book.isbn)
    return {
        "book": book,
        "title": book.title or (listings[0].title if listings else book.isbn),
        "listings": filter_listings(listings, args),
        "checked_at": service.last_checked_at(book.isbn),
        "sources": service.source_names,
    }


def filter_listings(listings, args) -> list:
    """Optional ?condition=new|used and ?max_price=... filters (max price uses PriceSort)."""
    condition = args.get("condition", "")
    if condition in CONDITIONS:
        listings = [listing for listing in listings if listing.condition == condition]
    max_price = _price_or_none(args.get("max_price"))
    return PriceSorting(listings).fetchPrice(max_price) if max_price is not None else listings


def _price_or_none(value):
    try:
        return validate_price(float(value))
    except (TypeError, ValueError):
        return None


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", DEFAULT_PORT)), debug=True)
