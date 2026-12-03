"""Best Price Book Aid - web app.

Pages
  /                  search for a book; lists matching editions
  /book/<isbn>       prices for one edition across every store (checked live if stale)

JSON API
  /api/search?q=...  matching editions
  /api/prices/<isbn> prices for one edition (?preview=1: don't count as a visit;
                     the search page uses this to fill in each edition's price)
  /health            health check for Render / CI

The condition and max-price filters are part of the search itself: they are
sent with every search, applied to the lowest price shown for each edition,
and carried along to the edition's price page.
"""

import os
from dataclasses import asdict

from flask import Flask, abort, current_app, jsonify, redirect, render_template, request, url_for

from listing import CONDITIONS
from price_sort import PriceSorting
from validation import validate_price

SERVICE_KEY = "price_service"
DEFAULT_PORT = 5000
BAD_REQUEST = 400
NOT_FOUND = 404
FILTER_NAMES = ("condition", "max_price")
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
    page = {
        "q": query,
        "editions": [],
        "error": None,
        "form_action": url_for("index"),
        "only_priced": only_priced(request.args),
    }
    if query:
        try:
            page["editions"] = _editions(query, request.args)
        except (TypeError, ValueError) as error:
            page["error"] = str(error)
    return render_template("index.html", **page, **_filter_context())


def book_page(isbn):
    if request.args.get("q", "").strip():  # a new search typed on a book page
        return redirect(url_for("index", **request.args.to_dict()))
    try:
        view = _prices_view(isbn, request.args)
    except ValueError:
        abort(NOT_FOUND)
    action = url_for("book_page", isbn=view["book"].isbn)
    return render_template("book.html", **view, q="", form_action=action, **_filter_context())


# JSON API


def api_search():
    try:
        return jsonify(_editions(request.args.get("q", ""), request.args))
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
            "unfiltered_count": view["unfiltered_count"],
        }
    )


def health():
    return {"status": "ok"}


# Shared logic


def _editions(query: str, args) -> list[dict]:
    """Matching editions, each with its lowest stored price that fits the filters (no live check here)."""
    service = _service()
    return [_edition_row(book, service.stored_prices(book.isbn), args) for book in service.find_books(query)]


def _edition_row(book, stored: list, args) -> dict:
    matching = filter_listings(stored, args)
    return {
        **asdict(book),
        "cheapest_price": matching[0].price if matching else None,
        "has_prices": bool(stored),
        "url": url_for("book_page", isbn=book.isbn, **_active_filters(args)),
        "prices_url": url_for("api_prices", isbn=book.isbn, **{PREVIEW_FLAG: 1}, **_active_filters(args)),
    }


def only_priced(args) -> bool:
    """The "Only show books with prices" box: on unless the visitor unticked it.

    The form sends a hidden "0" before the checkbox's "1", so the last value
    is the box's state; a first visit with neither means the default, on.
    """
    values = args.getlist(ONLY_PRICED)
    return values[-1] == CHECKED if values else True


def _active_filters(args) -> dict:
    return {name: args[name] for name in FILTER_NAMES if args.get(name)}


def _filter_context() -> dict:
    return {"conditions": CONDITIONS, "filters": _active_filters(request.args)}


def _prices_view(isbn: str, args) -> dict:
    service = _service()
    book = service.book(isbn)
    listings = service.prices_for(book.isbn, count_visit=not args.get(PREVIEW_FLAG))
    return {
        "book": book,
        "title": book.title or (listings[0].title if listings else book.isbn),
        "listings": filter_listings(listings, args),
        "unfiltered_count": len(listings),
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
