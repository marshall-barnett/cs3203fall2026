"""Book source: the official eBay Browse API (used and new copies from many sellers).

Needs a free eBay developer account. The keys are secrets, so they are read
from the EBAY_CLIENT_ID and EBAY_CLIENT_SECRET environment variables (or GitHub
/ Render secrets) and never written in the code or config files (CWE-798).
Without them this source is simply left out.
"""

import base64
import json
import os
from urllib.parse import urlencode

from listing import NEW, UNKNOWN, USED, BookRef, Listing, safe_link
from scraper.fetcher import PoliteFetcher
from security_settings import SecurityPolicy

SOURCE_NAME = "eBay"
TOKEN_URL = "https://api.ebay.com/identity/v1/oauth2/token"
SEARCH_URL = "https://api.ebay.com/buy/browse/v1/item_summary/search"
PUBLIC_DATA_SCOPE = "https://api.ebay.com/oauth/api_scope"
MARKETPLACE_HEADER = "X-EBAY-C-MARKETPLACE-ID"
US_MARKETPLACE = "EBAY_US"
BOOKS_CATEGORY_ID = "267"
FIXED_PRICE_ONLY = "buyingOptions:{FIXED_PRICE}"  # skip auctions: their price isn't final
CURRENCY = "USD"
CLIENT_ID_VARIABLE = "EBAY_CLIENT_ID"
CLIENT_SECRET_VARIABLE = "EBAY_CLIENT_SECRET"
LIKE_NEW = "like new"
NEW_WORD = "new"


def credentials_from_environment(variables=os.environ) -> tuple[str, str] | None:
    """(client id, client secret) if both are set, otherwise None."""
    client_id, secret = variables.get(CLIENT_ID_VARIABLE), variables.get(CLIENT_SECRET_VARIABLE)
    return (client_id, secret) if client_id and secret else None


class EbaySource:
    name = SOURCE_NAME

    def __init__(self, fetcher: PoliteFetcher, policy: SecurityPolicy, credentials: tuple[str, str]):
        self._fetcher = fetcher
        self._policy = policy
        self._credentials = credentials

    def lookup(self, book: BookRef) -> list[Listing]:
        """Fixed-price eBay listings for this ISBN. Raises FetchError or ValueError on failure."""
        headers = {"Authorization": f"Bearer {self._access_token()}", MARKETPLACE_HEADER: US_MARKETPLACE}
        text = self._fetcher.get_text(self._search_url(book), is_official_api=True, headers=headers)
        items = json.loads(text).get("itemSummaries", [])
        listings = (_to_listing(item, book) for item in items)
        return [listing for listing in listings if listing is not None]

    def _access_token(self) -> str:
        # A new token per lookup keeps this simple and avoids storing a secret token in memory for long.
        client_id, secret = self._credentials
        basic = base64.b64encode(f"{client_id}:{secret}".encode()).decode()
        reply = self._fetcher.post_form(
            TOKEN_URL,
            data={"grant_type": "client_credentials", "scope": PUBLIC_DATA_SCOPE},
            headers={"Authorization": f"Basic {basic}"},
        )
        return json.loads(reply)["access_token"]

    def _search_url(self, book: BookRef) -> str:
        params = {
            "q": book.isbn,
            "category_ids": BOOKS_CATEGORY_ID,
            "filter": FIXED_PRICE_ONLY,
            "limit": self._policy.max_results_per_source,
        }
        return f"{SEARCH_URL}?{urlencode(params)}"


def _to_listing(item: dict, book: BookRef) -> Listing | None:
    price = item.get("price", {})
    if price.get("currency") != CURRENCY:
        return None
    return Listing(
        title=item.get("title", "").strip() or book.title,
        author=book.author,
        isbn=book.isbn,
        seller=f"{SOURCE_NAME}: {item.get('seller', {}).get('username', 'seller')}",
        price=float(price["value"]),
        condition=_condition(item.get("condition", "")),
        url=safe_link(item.get("itemWebUrl", "")),
        source=SOURCE_NAME,
    )


def _condition(text: str) -> str:
    """eBay uses words like 'Brand New', 'Like New', 'Very Good', 'Acceptable'."""
    text = text.lower()
    if not text:
        return UNKNOWN
    return NEW if NEW_WORD in text and LIKE_NEW not in text else USED
