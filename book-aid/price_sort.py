"""PriceSort component: sort books by price and subject.

Design (Canvas M5-S1 "Units Implementation", Group G, Marshall Barnett):
  Feature name: PriceSort       Class: PriceSorting
  Methods:      fetchPrice(price), fetchTitleKeyword(keyword)
  Variables:    priceAmt, keyword

The method and variable names keep the camelCase spelling from that design
document so the code matches what was submitted.

Behaviour follows the M5-S4 test-driven development plan: a value of the wrong
type raises TypeError, and an out-of-range value raises ValueError. The keyword
length limit comes from the SecurityPolicy (CWE-547), not a number written here.
"""

from database import ListingRepository
from listing import Listing, sort_by_price
from security_settings import SecurityPolicy, get_policy
from validation import validate_keyword, validate_price


class PriceSorting:
    """Find the cheapest listings by price limit or by title keyword."""

    def __init__(self, listings, policy: SecurityPolicy | None = None):
        self._listings = list(listings)
        self._policy = policy or get_policy()

    def fetchPrice(self, price) -> list[Listing]:
        """Listings that cost at most `price`, cheapest first."""
        priceAmt = validate_price(price)
        matches = [listing for listing in self._listings if listing.price <= priceAmt]
        return sort_by_price(matches)

    def fetchTitleKeyword(self, keyword) -> list[Listing]:
        """Listings whose title contains `keyword` (any case), cheapest first."""
        keyword = validate_keyword(keyword, self._policy)
        matches = [listing for listing in self._listings if keyword in listing.title.lower()]
        return sort_by_price(matches)


def from_database(repository: ListingRepository | None = None) -> PriceSorting:
    """A PriceSorting over everything the scraper has stored."""
    repository = repository or ListingRepository()
    return PriceSorting(repository.all_listings())
