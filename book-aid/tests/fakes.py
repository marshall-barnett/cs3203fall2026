"""Test doubles and helpers shared by the scraper tests."""

import json
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeResponse:
    """Stands in for a requests.Response."""

    def __init__(self, text="", status=200, chunk_size=4):
        self._body = text.encode("utf-8")
        self.status_code = status
        self.ok = status < 400
        self.encoding = "utf-8"
        self._chunk_size = chunk_size

    def iter_content(self, chunk_size):
        for start in range(0, len(self._body), self._chunk_size):
            yield self._body[start : start + self._chunk_size]


class FakeSession:
    """Answers each URL from a dict of {url: FakeResponse or Exception} and records calls."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, timeout, stream):
        self.calls.append({"url": url, "timeout": timeout})
        answer = self.routes.get(url, FakeResponse(status=404))
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeFetcher:
    """Returns canned page text by URL, or raises a given error."""

    def __init__(self, pages=None, error=None):
        self.pages = pages or {}
        self.error = error
        self.urls = []
        self.official_api_calls = []

    def get_text(self, url, is_official_api=False):
        self.urls.append(url)
        self.official_api_calls.append(is_official_api)
        if self.error:
            raise self.error
        return self.pages.get(url, next(iter(self.pages.values()), ""))


def write_json(path: Path, data) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path
