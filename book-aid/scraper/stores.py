"""The registry of stores the scraper checks, loaded from scraper/stores.json.

Each entry says how to open a store's page for one ISBN. An entry is used only
when "enabled" is true; the other fields record what was checked about the
store (robots.txt, page data, terms of use) so the team can review it.
"""

import json
import os
from pathlib import Path

from scraper.ebay import EbaySource, credentials_from_environment
from scraper.fetcher import PoliteFetcher
from scraper.google_books import GoogleBooksSource, api_key_from_environment
from scraper.structured_data import StoreSource
from security_settings import SecurityPolicy

STORES_FILE = Path(__file__).resolve().parent / "stores.json"
ISBN_PLACEHOLDER = "{isbn}"


def load_stores(path: Path = STORES_FILE) -> list[dict]:
    """The enabled stores. Each needs a name and an isbn_url containing {isbn}."""
    stores = json.loads(Path(path).read_text(encoding="utf-8"))
    enabled = [store for store in stores if store.get("enabled", False)]
    for store in enabled:
        if ISBN_PLACEHOLDER not in store.get("isbn_url", ""):
            raise ValueError(f"Store {store.get('name')!r} needs {ISBN_PLACEHOLDER} in its isbn_url")
    return enabled


def build_sources(fetcher: PoliteFetcher, policy: SecurityPolicy, path: Path = STORES_FILE, env=None) -> list:
    """Google Books (with its key if set), eBay (when its keys are set) and every enabled store."""
    env = os.environ if env is None else env
    sources = [GoogleBooksSource(fetcher, policy, api_key_from_environment(env))]
    credentials = credentials_from_environment(env)
    if credentials:
        sources.append(EbaySource(fetcher, policy, credentials))
    for store in load_stores(path):
        sources.append(StoreSource(store["name"], store["isbn_url"], fetcher, policy.max_results_per_source))
    return sources
