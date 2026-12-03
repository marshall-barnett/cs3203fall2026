"""Runs a search across every book source and stores the results.

One failing site never stops the search: its error is logged and the other
sources still return their listings. This is the reliability behaviour from
the scraping component's SLA (99% monthly availability).
"""

import logging

from database import ListingRepository
from listing import Listing, sort_by_price
from scraper.fetcher import FetchError
from security_settings import SecurityPolicy
from validation import validate_keyword

log = logging.getLogger(__name__)

# Errors a source may raise when a site is down, blocks us or sends bad data.
SOURCE_ERRORS = (FetchError, ValueError, KeyError, TypeError)


class BookScraper:
    """Searches all sources for a keyword and saves what it finds."""

    def __init__(self, sources, repository: ListingRepository, policy: SecurityPolicy):
        self._sources = list(sources)
        self._repository = repository
        self._policy = policy

    def search(self, query: str) -> list[Listing]:
        """Scrape every source, store the listings, and return them cheapest first."""
        query = validate_keyword(query, self._policy)
        listings = [listing for source in self._sources for listing in self._search_one(source, query)]
        self._repository.save(listings)
        return sort_by_price(listings)

    def _search_one(self, source, query: str) -> list[Listing]:
        try:
            found = source.search(query)
        except SOURCE_ERRORS as error:
            log.warning("Skipping %s: %s", source.name, error)
            return []
        return found[: self._policy.max_results_per_source]
