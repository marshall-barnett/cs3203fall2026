"""Builds the list of book sources from scraper/stores.json."""

import json
from pathlib import Path

from scraper.fetcher import PoliteFetcher
from scraper.google_books import GoogleBooksSource
from scraper.structured_data import StructuredDataSource
from security_settings import SecurityPolicy

STORES_FILE = Path(__file__).resolve().parent / "stores.json"
QUERY_PLACEHOLDER = "{query}"


def load_stores(path: Path = STORES_FILE) -> list[dict]:
    """The enabled stores in the file. Each needs a name and a search_url containing {query}."""
    stores = json.loads(Path(path).read_text(encoding="utf-8"))
    enabled = [store for store in stores if store.get("enabled", False)]
    for store in enabled:
        if QUERY_PLACEHOLDER not in store.get("search_url", ""):
            raise ValueError(f"Store {store.get('name')!r} needs {QUERY_PLACEHOLDER} in its search_url")
    return enabled


def build_sources(fetcher: PoliteFetcher, policy: SecurityPolicy, path: Path = STORES_FILE) -> list:
    """Google Books plus every enabled store."""
    sources = [GoogleBooksSource(fetcher, policy)]
    for store in load_stores(path):
        sources.append(StructuredDataSource(store["name"], store["search_url"], fetcher, policy.max_results_per_source))
    return sources
