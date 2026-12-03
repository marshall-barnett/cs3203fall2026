"""Test doubles and helpers shared by the scraper and website tests."""

import json
from pathlib import Path

from listing import BookRef

FIXTURES = Path(__file__).parent / "fixtures"
HOBBIT = BookRef("9780547928227", "The Hobbit", "J.R.R. Tolkien")


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def write_json(path: Path, data) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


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

    def get(self, url, **options):
        return self._answer("GET", url, options)

    def post(self, url, **options):
        return self._answer("POST", url, options)

    def _answer(self, method, url, options):
        self.calls.append({"method": method, "url": url, **options})
        answer = self.routes.get(url, FakeResponse(status=404))
        if isinstance(answer, Exception):
            raise answer
        return answer


class FakeFetcher:
    """Returns canned text by URL prefix (or for any URL with key "any"), or raises a given error."""

    def __init__(self, pages=None, error=None):
        self.pages = pages or {}
        self.error = error
        self.calls = []

    @property
    def urls(self):
        return [call["url"] for call in self.calls]

    def get_text(self, url, is_official_api=False, headers=None):
        return self._answer({"method": "GET", "url": url, "official": is_official_api, "headers": headers})

    def post_form(self, url, data, headers=None):
        return self._answer({"method": "POST", "url": url, "data": data, "headers": headers})

    def _answer(self, call):
        self.calls.append(call)
        if self.error:
            raise self.error
        for prefix, text in self.pages.items():
            if prefix == "any" or call["url"].startswith(prefix):
                return text
        return "{}"
