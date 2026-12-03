"""The one shape every book listing has, whichever site it came from."""

from dataclasses import dataclass

NEW = "new"
USED = "used"
UNKNOWN = "unknown"
CONDITIONS = (NEW, USED, UNKNOWN)


@dataclass(frozen=True)
class Listing:
    """One copy of a book offered by one seller at one price (in US dollars)."""

    title: str
    author: str
    isbn: str
    seller: str
    price: float
    condition: str = UNKNOWN
    url: str = ""
    source: str = ""


def sort_by_price(listings) -> list[Listing]:
    """Cheapest first; ties are broken by title so the order is predictable."""
    return sorted(listings, key=lambda listing: (listing.price, listing.title.lower()))
