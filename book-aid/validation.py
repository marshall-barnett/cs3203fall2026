"""Input checks shared by the scraper and PriceSort.

The length limit comes from the SecurityPolicy (CWE-547), so the scraper and
PriceSort can never disagree about what a valid keyword is.
"""

import math

from security_settings import SecurityPolicy


def validate_keyword(keyword, policy: SecurityPolicy) -> str:
    """Return the keyword trimmed and lower-cased, or raise if it is unusable."""
    if not isinstance(keyword, str):
        raise TypeError(f"keyword must be a string, not {type(keyword).__name__}")
    cleaned = keyword.strip().lower()
    if not cleaned:
        raise ValueError("keyword must not be empty")
    if len(cleaned) > policy.max_keyword_length:
        raise ValueError(f"keyword is longer than {policy.max_keyword_length} characters")
    return cleaned


def validate_price(price) -> float:
    """Return the price as a float, or raise if it is not a usable amount."""
    if isinstance(price, bool) or not isinstance(price, (int, float)):
        raise TypeError(f"price must be a number, not {type(price).__name__}")
    if math.isnan(price) or price < 0:
        raise ValueError("price must be zero or more")
    return float(price)
