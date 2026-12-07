"""Unit tests for the store registry (scraper/stores.py)."""

import pytest
from fakes import HOBBIT, FakeFetcher, write_json

from scraper.ebay import EbaySource
from scraper.google_books import GoogleBooksSource
from scraper.stores import STORES_FILE, build_sources, load_stores
from scraper.structured_data import StoreSource

ON = {"name": "On", "isbn_url": "https://a.example/isbn/{isbn}", "enabled": True}


def test_shipped_stores_file_loads_and_every_entry_has_an_isbn_url():
    import json

    entries = json.loads(STORES_FILE.read_text(encoding="utf-8"))
    assert entries and all("{isbn}" in entry["isbn_url"] for entry in entries)
    assert isinstance(load_stores(STORES_FILE), list)


def test_thriftbooks_stays_disabled_because_its_terms_forbid_scraping():
    names = [store["name"] for store in load_stores(STORES_FILE)]
    assert "ThriftBooks" not in names


def test_the_reviewed_stores_that_allow_the_scraper_are_enabled():
    names = {store["name"] for store in load_stores(STORES_FILE)}
    assert names == {"AbeBooks", "eCampus", "Barnes & Noble"}  # Bookshop.org blocks the scraper (HTTP 403)


def test_only_enabled_stores_are_used(tmp_path):
    off = {**ON, "name": "Off", "enabled": False}
    unset = {key: value for key, value in ON.items() if key != "enabled"}
    path = write_json(tmp_path / "stores.json", [ON, off, unset])
    assert [store["name"] for store in load_stores(path)] == ["On"]


def test_store_without_isbn_placeholder_is_refused(tmp_path):
    path = write_json(tmp_path / "stores.json", [{**ON, "isbn_url": "https://a.example/"}])
    with pytest.raises(ValueError):
        load_stores(path)


def test_sources_without_ebay_keys(tmp_path, policy):
    path = write_json(tmp_path / "stores.json", [ON])
    sources = build_sources(FakeFetcher(), policy, path, env={})
    assert [type(source) for source in sources] == [GoogleBooksSource, StoreSource]


def test_ebay_is_added_when_its_keys_are_set(tmp_path, policy):
    path = write_json(tmp_path / "stores.json", [])
    env = {"EBAY_CLIENT_ID": "id", "EBAY_CLIENT_SECRET": "secret"}
    assert [type(source) for source in build_sources(FakeFetcher(), policy, path, env=env)] == [
        GoogleBooksSource,
        EbaySource,
    ]


def test_google_books_gets_the_api_key_from_environment(tmp_path, policy):
    fetcher = FakeFetcher()
    path = write_json(tmp_path / "stores.json", [])
    google = build_sources(fetcher, policy, path, env={"GOOGLE_BOOKS_API_KEY": "my-key"})[0]
    google.lookup(HOBBIT)
    assert "key=my-key" in fetcher.urls[0]
