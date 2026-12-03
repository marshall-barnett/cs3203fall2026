"""Unit tests for the polite, size-limited downloader (scraper/fetcher.py)."""

from dataclasses import replace

import pytest
import requests
from fakes import FakeResponse, FakeSession

from scraper.fetcher import (
    BlockedByRobotsError,
    FetchError,
    HttpStatusError,
    PoliteFetcher,
    ResponseTooLargeError,
    UnsafeUrlError,
)

PAGE = "https://books.example/search?q=dune"
ROBOTS = "https://books.example/robots.txt"


class FakeClock:
    def __init__(self):
        self.now = 0.0
        self.slept = []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def make_fetcher(policy, routes, clock=None):
    clock = clock or FakeClock()
    session = FakeSession(routes)
    return PoliteFetcher(policy, session=session, clock=clock, sleep=clock.sleep), session


def test_downloads_page_text(policy):
    fetcher, _ = make_fetcher(policy, {ROBOTS: FakeResponse(""), PAGE: FakeResponse("hello")})
    assert fetcher.get_text(PAGE) == "hello"


def test_uses_timeout_from_policy(policy):
    fetcher, session = make_fetcher(policy, {PAGE: FakeResponse("ok")})
    fetcher.get_text(PAGE)
    assert {call["timeout"] for call in session.calls} == {policy.request_timeout_seconds}


@pytest.mark.parametrize("url", ["file:///etc/passwd", "ftp://books.example/x", "https://", "not a url"])
def test_refuses_unsafe_urls(policy, url):
    fetcher, session = make_fetcher(policy, {})
    with pytest.raises(UnsafeUrlError):
        fetcher.get_text(url)
    assert session.calls == []


def test_refuses_http_when_policy_is_https_only(policy):
    fetcher, _ = make_fetcher(replace(policy, allowed_url_schemes=("https",)), {})
    with pytest.raises(UnsafeUrlError):
        fetcher.get_text("http://books.example/")


def test_obeys_robots_txt(policy):
    fetcher, session = make_fetcher(policy, {ROBOTS: FakeResponse("User-agent: *\nDisallow: /search")})
    with pytest.raises(BlockedByRobotsError):
        fetcher.get_text(PAGE)
    assert [call["url"] for call in session.calls] == [ROBOTS]


def test_missing_robots_txt_means_allowed(policy):
    fetcher, _ = make_fetcher(policy, {ROBOTS: FakeResponse(status=404), PAGE: FakeResponse("ok")})
    assert fetcher.get_text(PAGE) == "ok"


def test_forbidden_robots_txt_means_stay_out(policy):
    fetcher, _ = make_fetcher(policy, {ROBOTS: FakeResponse(status=403), PAGE: FakeResponse("ok")})
    with pytest.raises(BlockedByRobotsError):
        fetcher.get_text(PAGE)


def test_unreachable_robots_txt_means_stay_out(policy):
    fetcher, _ = make_fetcher(policy, {ROBOTS: requests.ConnectionError("down"), PAGE: FakeResponse("ok")})
    with pytest.raises(BlockedByRobotsError):
        fetcher.get_text(PAGE)


def test_robots_txt_is_read_once_per_site(policy):
    fetcher, session = make_fetcher(policy, {ROBOTS: FakeResponse(""), PAGE: FakeResponse("ok")})
    fetcher.get_text(PAGE)
    fetcher.get_text(PAGE)
    assert [call["url"] for call in session.calls].count(ROBOTS) == 1


def test_official_api_calls_skip_robots_txt(policy):
    fetcher, session = make_fetcher(
        policy, {ROBOTS: FakeResponse("User-agent: *\nDisallow: /"), PAGE: FakeResponse("ok")}
    )
    assert fetcher.get_text(PAGE, is_official_api=True) == "ok"
    assert [call["url"] for call in session.calls] == [PAGE]


def test_robots_check_can_be_turned_off(policy):
    fetcher, session = make_fetcher(replace(policy, respect_robots_txt=False), {PAGE: FakeResponse("ok")})
    fetcher.get_text(PAGE)
    assert [call["url"] for call in session.calls] == [PAGE]


def test_waits_between_requests_to_the_same_site(policy):
    clock = FakeClock()
    fetcher, _ = make_fetcher(policy, {ROBOTS: FakeResponse(""), PAGE: FakeResponse("ok")}, clock)
    fetcher.get_text(PAGE)
    assert clock.slept == [policy.min_seconds_between_requests]


def test_no_wait_when_enough_time_has_passed(policy):
    clock = FakeClock()
    fetcher, _ = make_fetcher(replace(policy, respect_robots_txt=False), {PAGE: FakeResponse("ok")}, clock)
    fetcher.get_text(PAGE)
    clock.now += policy.min_seconds_between_requests
    fetcher.get_text(PAGE)
    assert clock.slept == []


def test_changing_the_policy_changes_the_wait(policy):
    """CWE-547: the delay comes from the policy, not a number in the fetcher."""
    clock = FakeClock()
    slower = replace(policy, min_seconds_between_requests=policy.min_seconds_between_requests * 2)
    fetcher, _ = make_fetcher(slower, {ROBOTS: FakeResponse(""), PAGE: FakeResponse("ok")}, clock)
    fetcher.get_text(PAGE)
    assert clock.slept == [slower.min_seconds_between_requests]


def test_refuses_response_larger_than_policy_allows(policy):
    small = replace(policy, respect_robots_txt=False, max_response_bytes=10)
    fetcher, _ = make_fetcher(small, {PAGE: FakeResponse("x" * 11)})
    with pytest.raises(ResponseTooLargeError):
        fetcher.get_text(PAGE)


def test_response_exactly_at_the_limit_is_allowed(policy):
    small = replace(policy, respect_robots_txt=False, max_response_bytes=10)
    fetcher, _ = make_fetcher(small, {PAGE: FakeResponse("x" * 10)})
    assert fetcher.get_text(PAGE) == "x" * 10


def test_error_status_raises_http_status_error(policy):
    fetcher, _ = make_fetcher(replace(policy, respect_robots_txt=False), {PAGE: FakeResponse(status=503)})
    with pytest.raises(HttpStatusError) as caught:
        fetcher.get_text(PAGE)
    assert caught.value.status == 503


def test_network_errors_become_fetch_errors(policy):
    fetcher, _ = make_fetcher(replace(policy, respect_robots_txt=False), {PAGE: requests.Timeout("slow")})
    with pytest.raises(FetchError):
        fetcher.get_text(PAGE)


def test_default_session_uses_policy_user_agent_and_redirect_limit(policy):
    session = PoliteFetcher(policy)._session
    assert session.headers["User-Agent"] == policy.user_agent
    assert session.max_redirects == policy.max_redirects
