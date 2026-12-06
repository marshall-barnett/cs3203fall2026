"""Scraper component: finds book listings on the web and stores them.

Start at service.py (PriceService). The rest of the package supports it:
catalog.py finds editions, fetcher.py makes polite requests, stores.py and
stores.json list the stores, structured_data.py / google_books.py / ebay.py
read prices, refresher.py re-checks popular books, and wiring.py puts it
together. Results are saved through database.py (ListingRepository) at the
top level of book-aid, next to isbn.py, which this component also owns.
"""
