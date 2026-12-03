"""Book source: any store whose book pages publish schema.org product data.

Many online bookstores, new and used, embed a machine-readable description of
each book in their pages (a <script type="application/ld+json"> block using the
schema.org "Book" or "Product" type with "Offer" prices). This reader looks for
that block instead of each site's own HTML layout, so one class works for many
stores and doesn't break when a site changes its design.

A store is added by listing its ISBN page address in scraper/stores.json.
"""

import json
import math
from html.parser import HTMLParser
from urllib.parse import urljoin

from isbn import normalize_isbn
from listing import NEW, UNKNOWN, USED, BookRef, Listing, safe_link
from scraper.fetcher import PoliteFetcher

JSON_LD_TYPE = "application/ld+json"
BOOK_TYPES = {"Book", "Product"}
CURRENCY = "USD"
NEW_CONDITIONS = {"NewCondition"}
USED_CONDITIONS = {"UsedCondition", "RefurbishedCondition", "DamagedCondition"}
UNAVAILABLE = {"OutOfStock", "SoldOut", "Discontinued"}
# Offers that aren't buying a book outright: rentals and time-limited digital access.
NOT_A_PURCHASE = ("rental", "digital access", "access duration")
# Offers whose listed condition can't be trusted, e.g. "Marketplace" (many sellers, any condition).
MIXED_CONDITION = ("marketplace",)
# Offer fields are checked before product fields: a page about one book can
# list offers for several editions, each with its own ISBN.
OFFER_ISBN_KEYS = ("gtin13", "isbn", "gtin", "sku")
PRODUCT_ISBN_KEYS = ("isbn", "gtin13", "gtin", "sku")
URL_KEYS = ("url",)


class StoreSource:
    """Reads one store's page for an ISBN."""

    def __init__(self, name: str, isbn_url: str, fetcher: PoliteFetcher, max_results: int):
        self.name = name
        self._isbn_url = isbn_url
        self._fetcher = fetcher
        self._max_results = max_results

    def lookup(self, book: BookRef) -> list[Listing]:
        url = self._isbn_url.format(isbn=book.isbn)
        found = listings_from_page(self._fetcher.get_text(url), url, self.name)
        matching = [_for_book(listing, book) for listing in found if listing.isbn in ("", book.isbn)]
        return matching[: self._max_results]


def listings_from_page(html: str, page_url: str, store: str) -> list[Listing]:
    """Every distinct, in-stock, for-sale dollar offer described in the page's schema.org data."""
    listings = []
    for block in _json_ld_blocks(html):
        for product in _products(block):
            listings.extend(_offers_to_listings(product, page_url, store))
    return _unique_offers(listings)


def _unique_offers(listings: list[Listing]) -> list[Listing]:
    """Keep the first of any repeated offer, in page order."""
    seen = {}
    for listing in listings:
        seen.setdefault(_offer_key(listing), listing)
    return list(seen.values())


def _offer_key(listing: Listing) -> tuple:
    """Two offers are the same if seller, price, condition and link match, even if the page titles differ."""
    return (listing.seller, listing.price, listing.condition, listing.url)


def _for_book(listing: Listing, book: BookRef) -> Listing:
    """Fill in the ISBN, title and author the page left out."""
    return Listing(
        title=listing.title or book.title,
        author=listing.author or book.author,
        isbn=book.isbn,
        seller=listing.seller,
        price=listing.price,
        condition=listing.condition,
        url=listing.url,
        source=listing.source,
    )


class _JsonLdCollector(HTMLParser):
    """Collects the text of every <script type="application/ld+json"> tag."""

    def __init__(self):
        super().__init__()
        self.blocks: list[str] = []
        self._inside = False

    def handle_starttag(self, tag, attrs):
        self._inside = tag == "script" and dict(attrs).get("type") == JSON_LD_TYPE
        if self._inside:
            self.blocks.append("")

    def handle_endtag(self, tag):
        self._inside = False

    def handle_data(self, data):
        if self._inside:
            self.blocks[-1] += data


def _json_ld_blocks(html: str) -> list:
    collector = _JsonLdCollector()
    collector.feed(html)
    parsed = []
    for text in collector.blocks:
        try:
            parsed.append(json.loads(text))
        except json.JSONDecodeError:
            continue  # one broken block shouldn't hide the rest of the page
    return parsed


def _products(node):
    """Yield every Book/Product object, however deeply it is nested."""
    if isinstance(node, dict) and _types(node) & BOOK_TYPES:
        yield node
    for child in _children(node):
        yield from _products(child)


def _children(node) -> list:
    if isinstance(node, dict):
        return list(node.values())
    return node if isinstance(node, list) else []


def _types(node: dict) -> set[str]:
    kind = node.get("@type", [])
    return set(kind) if isinstance(kind, list) else {kind}


def _offers_to_listings(product: dict, page_url: str, store: str) -> list[Listing]:
    buyable = filter(_is_buyable, _as_list(product.get("offers", [])))
    listings = (_offer_to_listing(product, offer, page_url, store) for offer in buyable)
    return [listing for listing in listings if listing is not None]


def _as_list(value) -> list:
    return value if isinstance(value, list) else [value]


def _is_buyable(offer) -> bool:
    """In stock and a real purchase (rentals and digital access aren't a price for owning the book)."""
    if not isinstance(offer, dict):
        return False
    in_stock = _short_name(offer.get("availability", "")) not in UNAVAILABLE
    return in_stock and not _mentions(offer, NOT_A_PURCHASE)


def _mentions(offer: dict, phrases: tuple[str, ...]) -> bool:
    words = f"{offer.get('name', '')} {offer.get('description', '')}".lower()
    return any(phrase in words for phrase in phrases)


def _offer_to_listing(product: dict, offer: dict, page_url: str, store: str) -> Listing | None:
    price = _dollar_price(offer)
    if price is None:
        return None
    return Listing(
        title=_name(product.get("name")),
        author=_name(product.get("author")),
        isbn=_isbn(offer, OFFER_ISBN_KEYS) or _isbn(product, PRODUCT_ISBN_KEYS),
        seller=_name(offer.get("seller")) or store,
        price=price,
        condition=_offer_condition(offer),
        url=_offer_url(product, offer, page_url),
        source=store,
    )


def _dollar_price(offer: dict) -> float | None:
    """The offer's price if it is in US dollars (prices with no currency are assumed dollars)."""
    return _price(offer) if offer.get("priceCurrency", CURRENCY) == CURRENCY else None


def _offer_url(product: dict, offer: dict, page_url: str) -> str:
    link = _first_value(offer, URL_KEYS) or _first_value(product, URL_KEYS)
    return safe_link(urljoin(page_url, link))


def _isbn(node: dict, keys: tuple[str, ...]) -> str:
    """The first of `keys` holding a valid ISBN, as ISBN-13, or ''."""
    found = (normalize_isbn(node.get(key)) for key in keys if node.get(key))
    return next((isbn for isbn in found if isbn), "")


def _first_value(node: dict, keys: tuple[str, ...]) -> str:
    """The first of `keys` that has a value in `node`, as text."""
    return next((str(node[key]).strip() for key in keys if node.get(key)), "")


def _price(offer: dict) -> float | None:
    raw = offer.get("price", offer.get("lowPrice"))
    try:
        value = float(str(raw).replace("$", "").replace(",", ""))
    except ValueError:
        return None
    return value if math.isfinite(value) and value >= 0 else None


def _name(value) -> str:
    """Names may be plain text, {"name": ...}, or a list of either."""
    if isinstance(value, list):
        return ", ".join(filter(None, (_name(item) for item in value)))
    if isinstance(value, dict):
        return str(value.get("name", "")).strip()
    return str(value or "").strip()


def _offer_condition(offer: dict) -> str:
    return UNKNOWN if _mentions(offer, MIXED_CONDITION) else _condition(offer.get("itemCondition", ""))


def _condition(value: str) -> str:
    """'https://schema.org/UsedCondition' -> 'used'."""
    short = _short_name(value)
    if short in NEW_CONDITIONS:
        return NEW
    return USED if short in USED_CONDITIONS else UNKNOWN


def _short_name(value) -> str:
    """'https://schema.org/InStock' -> 'InStock'."""
    return str(value).rstrip("/").rsplit("/", 1)[-1]
