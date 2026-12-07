"""Unit tests for the scraper command line (scraper/__main__.py)."""

import pytest
from fakes import HOBBIT

import scraper.__main__ as cli
from listing import Listing


class FakeService:
    source_names = ["Google Books", "Example Store"]

    def __init__(self):
        self.calls = []

    def find_books(self, query):
        self.calls.append(("find", query))
        return [HOBBIT]

    def prices_for(self, isbn, force_refresh=False):
        self.calls.append(("prices", isbn, force_refresh))
        return [
            Listing(HOBBIT.title, HOBBIT.author, HOBBIT.isbn, "Example Store", 7.25, "used", "https://x.example", "S")
        ]

    def refresh_due(self):
        self.calls.append(("refresh",))
        return 2


@pytest.fixture
def service(monkeypatch):
    fake = FakeService()
    monkeypatch.setattr(cli, "build_price_service", lambda: fake)
    return fake


def test_find_prints_editions(service, capsys):
    cli.main(["find", "the hobbit"])
    assert service.calls == [("find", "the hobbit")]
    assert "9780547928227  The Hobbit" in capsys.readouterr().out


def test_prices_always_checks_stores_and_prints_them(service, capsys):
    cli.main(["prices", HOBBIT.isbn])
    output = capsys.readouterr().out
    assert service.calls == [("prices", HOBBIT.isbn, True)]
    assert "$    7.25  used" in output and "Google Books, Example Store" in output


def test_refresh_runs_one_pass(service):
    cli.main(["refresh"])
    assert service.calls == [("refresh",)]


def test_a_command_is_required(service):
    with pytest.raises(SystemExit):
        cli.main([])
