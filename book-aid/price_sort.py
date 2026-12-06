"""PriceSort component: puts search results in price order.

Design (Group G, Marshall Barnett):
  Feature name: PriceSort       Class: PriceSorting
  Methods:      sortListings(listings), sortEditions(editions)

PriceSort only decides the ORDER results are shown in. It does not decide which
books match a search; that is the BookFilter component (book_search.py).

  sortListings  one edition's prices across every store, cheapest first
                (the book page and the price preview on the search page)
  sortEditions  the search results, cheapest edition first; editions with no
                price yet go last, in the order the catalog returned them

The method names use camelCase to match the team's design documents.

Behaviour follows the test-driven development plan: a value of the wrong type
raises TypeError, and an unusable price (negative or NaN) raises ValueError.
"""

from listing import Listing
from validation import validate_price

PRICE_KEY = "cheapest_price"
SEQUENCE_TYPES = (list, tuple)


class PriceSorting:
    """Sorts listings and search results so the best price comes first."""

    def sortListings(self, listings) -> list[Listing]:
        """Listings cheapest first; equal prices are ordered by seller name."""
        _check_sequence(listings, "listings")
        for listing in listings:
            validate_price(listing.price)
        return sorted(listings, key=lambda listing: (listing.price, listing.seller.lower()))

    def sortEditions(self, editions) -> list[dict]:
        """Search results cheapest first, using each edition's "cheapest_price".

        An edition whose price is None (not checked yet, or no store has it)
        goes after every priced edition. Python's sort is stable, so editions
        with the same price, and all the unpriced ones, keep the catalog's order.
        """
        _check_sequence(editions, "editions")
        for edition in editions:
            _check_edition_price(edition)
        return sorted(editions, key=_edition_order)


def _check_sequence(value, name: str) -> None:
    if not isinstance(value, SEQUENCE_TYPES):
        raise TypeError(f"{name} must be a list, not {type(value).__name__}")


def _check_edition_price(edition) -> None:
    if not isinstance(edition, dict) or PRICE_KEY not in edition:
        raise TypeError(f'each edition must be a dict with a "{PRICE_KEY}" key')
    if edition[PRICE_KEY] is not None:
        validate_price(edition[PRICE_KEY])


def _edition_order(edition: dict) -> tuple[bool, float]:
    price = edition[PRICE_KEY]
    return (price is None, price or 0.0)
