"""Reads "how many copies sold" from a seller's product page.

Give it the URL of a stored listing and it returns the number of copies the
page says were sold as a string of digits ("1234"), or "Amount Sold Not Found"
when the page has no such number (or can't be downloaded).

Every download goes through PoliteFetcher, so robots.txt, the per-site rate
limit, the timeout, the size limit and the allowed URL schemes from the
SecurityPolicy all apply. This file holds no timeouts or limits of its own
(CWE-547).
"""

import re

from listing import AMOUNT_SOLD_NOT_FOUND as NOT_FOUND
from scraper.fetcher import FetchError

# Words that must NOT follow "<number> sold": "sold by Acme", "sold separately", "sold out".
NOT_A_COUNT = r"(?!\s+(?:by|separately|out|through|on|from|here)\b)"
# A number that stands alone: not part of a price ($12), a decimal (1.5) or a longer word.
NUMBER = r"(?<![\w$.,])(\d[\d,]*)"

# Most specific wording first, so "500 copies sold" is read as such before the loose "sold" rule.
SALES_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        rf"{NUMBER}\s+(?:copies|units)\s+sold\b",
        rf"{NUMBER}\s+people\s+(?:bought|purchased)\b",
        rf"{NUMBER}\s+(?:purchased|bought)\b",
        rf"{NUMBER}\s+sold\b{NOT_A_COUNT}",
    )
)


def parse_amount_sold(page_text: str) -> str:
    """The sales number written in the page text, as digits like "1234", or NOT_FOUND if there isn't one."""
    for pattern in SALES_PATTERNS:
        match = pattern.search(page_text)
        if match:
            return _digits_only(match.group(1))
    return NOT_FOUND


def _digits_only(number: str) -> str:
    return number.replace(",", "")


class AmountSoldReader:
    """Looks up the amount sold for a listing's URL, using the shared polite downloader."""

    def __init__(self, fetcher):
        self._fetcher = fetcher

    def amount_sold(self, url) -> str:
        """Copies sold according to the page at url, or NOT_FOUND if unknown. Never raises."""
        if not _is_text(url):
            return NOT_FOUND
        try:
            return parse_amount_sold(self._fetcher.get_text(url))
        except FetchError:
            return NOT_FOUND


def _is_text(url) -> bool:
    return isinstance(url, str) and bool(url.strip())
