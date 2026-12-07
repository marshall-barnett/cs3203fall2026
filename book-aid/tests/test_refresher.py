"""Unit tests for the background price refresher (scraper/refresher.py)."""

import threading
from dataclasses import replace

from scraper.refresher import background_refresh_enabled, run_refresh_pass, start_background_refresh


class CountingService:
    def __init__(self, error=None):
        self.passes = 0
        self.error = error
        self.ran = threading.Event()

    def refresh_due(self):
        self.passes += 1
        self.ran.set()
        if self.error:
            raise self.error
        return 3


def test_a_pass_returns_how_many_books_were_refreshed():
    assert run_refresh_pass(CountingService()) == 3


def test_a_failing_pass_is_logged_not_raised():
    assert run_refresh_pass(CountingService(error=RuntimeError("database locked"))) == 0


def test_background_thread_runs_passes_until_stopped(policy, monkeypatch):
    monkeypatch.setattr("scraper.refresher.SECONDS_PER_MINUTE", 0.001)
    service = CountingService()
    thread, stop = start_background_refresh(service, replace(policy, refresh_after_minutes=15))
    assert service.ran.wait(timeout=2)
    stop.set()
    thread.join(timeout=2)
    assert not thread.is_alive() and thread.daemon


def test_background_refresh_is_off_unless_turned_on():
    assert background_refresh_enabled({}) is False
    assert background_refresh_enabled({"BOOKAID_BACKGROUND_REFRESH": "true"}) is True
    assert background_refresh_enabled({"BOOKAID_BACKGROUND_REFRESH": "no"}) is False
