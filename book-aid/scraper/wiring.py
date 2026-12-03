"""Builds a ready-to-use PriceService from the current environment's settings."""

from database import ListingRepository
from scraper.catalog import BookCatalog
from scraper.fetcher import PoliteFetcher
from scraper.service import PriceService
from scraper.stores import build_sources
from security_settings import SecurityPolicy, get_policy


def build_price_service(policy: SecurityPolicy | None = None, repository: ListingRepository | None = None):
    policy = policy or get_policy()
    fetcher = PoliteFetcher(policy)
    return PriceService(
        catalog=BookCatalog(fetcher, policy),
        sources=build_sources(fetcher, policy),
        repository=repository or ListingRepository(),
        policy=policy,
    )
