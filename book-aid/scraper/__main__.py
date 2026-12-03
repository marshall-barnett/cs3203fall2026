"""Command line: search for a book and save the results to the database.

    python -m scraper "calculus early transcendentals"
    python -m scraper --url https://some-bookstore.example/book/123

Run from inside the book-aid/ folder.
"""

import argparse
import logging

from database import ListingRepository
from scraper.fetcher import PoliteFetcher
from scraper.service import BookScraper
from scraper.stores import build_sources
from scraper.structured_data import listings_from_page
from security_settings import get_policy


def main(argv=None) -> None:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    policy = get_policy()
    fetcher = PoliteFetcher(policy)
    repository = ListingRepository()
    if args.url:
        listings = listings_from_page(fetcher.get_text(args.url), args.url, args.url)
        repository.save(listings)
    else:
        listings = BookScraper(build_sources(fetcher, policy), repository, policy).search(args.query)
    _print_table(listings)


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Find book prices and store them in the database.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("query", nargs="?", help="title, author, ISBN or keyword to search for")
    group.add_argument("--url", help="read one product page from any store that publishes schema.org data")
    return parser.parse_args(argv)


def _print_table(listings) -> None:
    print(f"{len(listings)} listing(s) saved")
    for listing in listings:
        print(f"${listing.price:>8.2f}  {listing.condition:<7}  {listing.seller:<20.20}  {listing.title}")


if __name__ == "__main__":
    main()
