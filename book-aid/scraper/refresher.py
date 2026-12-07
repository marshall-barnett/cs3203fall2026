"""Keeps popular books' prices fresh in the background.

Two ways to run it:
  * python -m scraper refresh          (one pass; schedule it with cron)
  * BOOKAID_BACKGROUND_REFRESH=true    (the website runs a pass every
                                        refresh_after_minutes in a background thread)
"""

import logging
import os
import threading

from scraper.service import PriceService
from security_settings import TRUE_WORDS, SecurityPolicy

log = logging.getLogger(__name__)

ENABLE_VARIABLE = "BOOKAID_BACKGROUND_REFRESH"
SECONDS_PER_MINUTE = 60


def background_refresh_enabled(variables=os.environ) -> bool:
    return variables.get(ENABLE_VARIABLE, "").strip().lower() in TRUE_WORDS


def run_refresh_pass(service: PriceService) -> int:
    """Refresh the books that are due. Never raises, so a bad pass can't stop the loop."""
    try:
        count = service.refresh_due()
    except Exception:  # noqa: BLE001 - log everything; the next pass tries again
        log.exception("Background refresh pass failed")
        return 0
    log.info("Refreshed prices for %d book(s)", count)
    return count


def start_background_refresh(service: PriceService, policy: SecurityPolicy, stop: threading.Event | None = None):
    """Start a daemon thread that runs a refresh pass every refresh_after_minutes."""
    stop = stop or threading.Event()
    interval = policy.refresh_after_minutes * SECONDS_PER_MINUTE

    def loop():
        while not stop.wait(interval):
            run_refresh_pass(service)

    thread = threading.Thread(target=loop, name="price-refresher", daemon=True)
    thread.start()
    return thread, stop
