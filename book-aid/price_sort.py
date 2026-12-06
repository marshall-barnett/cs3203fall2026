"""PriceSort component: puts search results in price order.

Design (Group G, Marshall Barnett):
  Feature name: PriceSort       Class: PriceSorting
  Methods:      sortListings(listings, order), sortEditions(editions, order)

PriceSort only decides the ORDER results are shown in. It does not decide which
books match a search; that is the BookFilter component (book_search.py).

  sortListings  one edition's prices across every store
                (the book page and the price preview on the search page)
  sortEditions  the search results, by each edition's lowest price; editions
                with no price yet always go last, in the order the catalog
                returned them

order is "low" (cheapest first, the default) or "high" (most expensive first);
the "Sort by" dropdown on the results and book pages chooses it.

The method names use camelCase to match the team's design documents.

Behaviour follows the test-driven development plan: a value of the wrong type
raises TypeError, and an unusable price (negative or NaN) or an unknown order
raises ValueError.
"""

from listing import Listing
from validation import validate_price

LOW_TO_HIGH = "low"
HIGH_TO_LOW = "high"
# "Sort by" dropdown choices, in the order the dropdown shows them: value -> label.
SORT_ORDERS = {LOW_TO_HIGH: "Price: low to high", HIGH_TO_LOW: "Price: high to low"}
PRICE_KEY = "cheapest_price"
SEQUENCE_TYPES = (list, tuple)


class PriceSorting:
    """Sorts listings and search results by price, in either direction."""

    def sortListings(self, listings, order=LOW_TO_HIGH) -> list[Listing]:
        """Listings in price order; equal prices are ordered by seller name."""
        _check_sequence(listings, "listings")
        direction = _direction(order)
        for listing in listings:
            validate_price(listing.price)
        return sorted(listings, key=lambda listing: (direction * listing.price, listing.seller.lower()))

    def sortEditions(self, editions, order=LOW_TO_HIGH) -> list[dict]:
        """Search results in order of each edition's "cheapest_price".

        An edition whose price is None (not checked yet, or no store has it)
        goes after every priced edition, whichever the order. Python's sort is
        stable, so editions with the same price, and all the unpriced ones,
        keep the catalog's order.
        """
        _check_sequence(editions, "editions")
        direction = _direction(order)
        for edition in editions:
            _check_edition_price(edition)
        return sorted(editions, key=lambda edition: _edition_order(edition, direction))


def chosen_order(value) -> str:
    """The dropdown's order, or low-to-high if the value isn't one of the choices."""
    return value if value in SORT_ORDERS else LOW_TO_HIGH


def _direction(order) -> int:
    """1 to sort cheapest first, -1 to sort most expensive first."""
    if order not in SORT_ORDERS:
        raise ValueError(f"order must be one of {', '.join(SORT_ORDERS)}, not {order!r}")
    return -1 if order == HIGH_TO_LOW else 1


def _check_sequence(value, name: str) -> None:
    if not isinstance(value, SEQUENCE_TYPES):
        raise TypeError(f"{name} must be a list, not {type(value).__name__}")


def _check_edition_price(edition) -> None:
    if not isinstance(edition, dict) or PRICE_KEY not in edition:
        raise TypeError(f'each edition must be a dict with a "{PRICE_KEY}" key')
    if edition[PRICE_KEY] is not None:
        validate_price(edition[PRICE_KEY])


def _edition_order(edition: dict, direction: int) -> tuple[bool, float]:
    price = edition[PRICE_KEY]
    return (price is None, direction * (price or 0.0))
