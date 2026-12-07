"""The one shape every book listing has, whichever site it came from."""

from dataclasses import dataclass
from urllib.parse import urlsplit

NEW = "new"
USED = "used"
UNKNOWN = "unknown"
EBOOK = "ebook"  # a digital copy to keep (rentals and time-limited access are never stored)
CONDITIONS = (NEW, USED, UNKNOWN, EBOOK)
LINK_SCHEMES = {"https", "http"}


@dataclass(frozen=True)
class BookRef:
    """One edition of a book, identified by its 13-digit ISBN."""

    isbn: str
    title: str = ""
    author: str = ""


@dataclass(frozen=True)
class Listing:
    """One copy of a book offered by one seller at one price (in US dollars)."""

    title: str
    author: str
    isbn: str
    seller: str
    price: float
    condition: str = UNKNOWN
    url: str = ""
    source: str = ""


def safe_link(url: str) -> str:
    """The URL if it is a normal web link, otherwise ''.

    Store data is untrusted, so a "javascript:" or "data:" link is dropped
    before it can reach a page someone clicks on (prevents XSS, CWE-79).
    """
    return url if urlsplit(url).scheme.lower() in LINK_SCHEMES else ""
