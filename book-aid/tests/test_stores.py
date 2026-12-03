"""Unit tests for building the source list from stores.json (scraper/stores.py)."""

import pytest
from fakes import FakeFetcher, write_json

from scraper.google_books import GoogleBooksSource
from scraper.stores import STORES_FILE, build_sources, load_stores
from scraper.structured_data import StructuredDataSource


def test_shipped_stores_file_loads():
    assert isinstance(load_stores(STORES_FILE), list)


def test_only_enabled_stores_are_used(tmp_path):
    path = write_json(
        tmp_path / "stores.json",
        [
            {"name": "On", "search_url": "https://a.example/?q={query}", "enabled": True},
            {"name": "Off", "search_url": "https://b.example/?q={query}", "enabled": False},
            {"name": "Unset", "search_url": "https://c.example/?q={query}"},
        ],
    )
    assert [store["name"] for store in load_stores(path)] == ["On"]


def test_store_without_query_placeholder_is_refused(tmp_path):
    path = write_json(tmp_path / "stores.json", [{"name": "Bad", "search_url": "https://a.example/", "enabled": True}])
    with pytest.raises(ValueError):
        load_stores(path)


def test_sources_are_google_books_plus_enabled_stores(tmp_path, policy):
    store = {"name": "On", "search_url": "https://a.example/?q={query}", "enabled": True}
    path = write_json(tmp_path / "stores.json", [store])
    sources = build_sources(FakeFetcher(), policy, path)
    assert [type(source) for source in sources] == [GoogleBooksSource, StructuredDataSource]
