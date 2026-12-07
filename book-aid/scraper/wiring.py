"""Builds a ready-to-use PriceService from the current environment's settings."""

from database import ListingRepository
from scraper.catalog import BookCatalog
from scraper.amount_sold import AmountSoldReader
from scraper.fetcher import PoliteFetcher
from scraper.google_books import api_key_from_environment
from scraper.service import PriceService
from scraper.stores import build_sources
from security_settings import SecurityPolicy, get_policy



def build_price_service(policy: SecurityPolicy | None = None, repository: ListingRepository | None = None):
    policy = policy or get_policy()
    fetcher = PoliteFetcher(policy)
    return PriceService(
        catalog=BookCatalog(fetcher, policy, api_key_from_environment()),
        sources=build_sources(fetcher, policy),
        repository=repository or ListingRepository(),
        policy=policy,
        amount_reader=AmountSoldReader(fetcher),
    )
