"""Command line for the scraper. Run from inside the book-aid/ folder.

python -m scraper find "calculus stewart"     # which editions match
python -m scraper prices 9780547928227         # check every store for one ISBN
python -m scraper refresh                      # re-check popular books with old prices
"""

import argparse
import logging

from scraper.refresher import run_refresh_pass
from scraper.wiring import build_price_service


def main(argv=None) -> None:
    args = _parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    service = build_price_service()
    COMMANDS[args.command](service, args)


def _find(service, args) -> None:
    for book in service.find_books(args.query):
        print(f"{book.isbn}  {book.title}  ({book.author})")


def _prices(service, args) -> None:
    listings = service.prices_for(args.isbn, force_refresh=True)
    print(f"{len(listings)} price(s) from: {', '.join(service.source_names)}")
    for listing in listings:
        print(f"${listing.price:>8.2f}  {listing.condition:<7}  {listing.seller:<24.24}  {listing.url}")


def _refresh(service, args) -> None:
    run_refresh_pass(service)


COMMANDS = {"find": _find, "prices": _prices, "refresh": _refresh}


def _parse_args(argv):
    parser = argparse.ArgumentParser(description="Find books and keep their prices up to date.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("find", help="list editions matching a title, author, keyword or ISBN").add_argument("query")
    commands.add_parser("prices", help="check every store for one ISBN and save the prices").add_argument("isbn")
    commands.add_parser("refresh", help="re-check popular books whose prices are old")
    return parser.parse_args(argv)


if __name__ == "__main__":
    main()
