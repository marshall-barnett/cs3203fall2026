"""Polite, size-limited web downloads for the scraper.

Every request made by any source goes through PoliteFetcher, which:
  * only allows the URL schemes in the SecurityPolicy (https in production),
  * obeys each site's robots.txt,
  * waits between requests to the same site (rate limiting),
  * gives up after the policy's timeout, and
  * refuses responses bigger than the policy's size limit.

All of those numbers come from the SecurityPolicy (CWE-547).
"""

import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import requests

from security_settings import SecurityPolicy

ROBOTS_PATH = "/robots.txt"
# robots.txt answers that mean "the whole site is off limits" (same rule as Python's RobotFileParser).
ROBOTS_DENY_ALL_STATUSES = {401, 403}
CHUNK_SIZE_BYTES = 8192


class FetchError(Exception):
    """A page could not be downloaded safely. Sources skip the site and move on."""


class UnsafeUrlError(FetchError):
    """The URL uses a scheme the policy does not allow, or has no host."""


class BlockedByRobotsError(FetchError):
    """The site's robots.txt asks bots not to visit this page."""


class HttpStatusError(FetchError):
    """The site answered with an error status such as 404 or 503."""

    def __init__(self, url: str, status: int):
        super().__init__(f"{url} answered with HTTP {status}")
        self.status = status


class ResponseTooLargeError(FetchError):
    """The page is bigger than the policy allows."""


class PoliteFetcher:
    """Downloads pages while respecting each site's rules and our policy."""

    def __init__(self, policy: SecurityPolicy, session=None, clock=time.monotonic, sleep=time.sleep):
        self._policy = policy
        self._session = session or _new_session(policy)
        self._clock = clock
        self._sleep = sleep
        self._last_request_at: dict[str, float] = {}
        self._robots: dict[str, RobotFileParser] = {}

    def get_text(self, url: str, is_official_api: bool = False) -> str:
        """Return the page's text, or raise FetchError.

        robots.txt is a rule for crawlers reading web pages, so it is checked for
        scraped pages. Official APIs are governed by their terms of use instead,
        so sources that call one pass is_official_api=True.
        """
        host = self._checked_host(url)
        if self._should_check_robots(is_official_api) and not self._robots_allow(url, host):
            raise BlockedByRobotsError(f"robots.txt disallows {url}")
        return self._download(url, host)

    def _should_check_robots(self, is_official_api: bool) -> bool:
        return self._policy.respect_robots_txt and not is_official_api

    def _robots_allow(self, url: str, host: str) -> bool:
        return self._robots_for(url, host).can_fetch(self._policy.user_agent, url)

    def _checked_host(self, url: str) -> str:
        parts = urlsplit(url)
        if parts.scheme not in self._policy.allowed_url_schemes or not parts.netloc:
            raise UnsafeUrlError(f"Refusing to fetch {url!r}")
        return parts.netloc.lower()

    def _robots_for(self, url: str, host: str) -> RobotFileParser:
        if host not in self._robots:
            self._robots[host] = self._load_robots(url, host)
        return self._robots[host]

    def _load_robots(self, url: str, host: str) -> RobotFileParser:
        parser = RobotFileParser()
        parts = urlsplit(url)
        robots_url = f"{parts.scheme}://{host}{ROBOTS_PATH}"
        try:
            parser.parse(self._download(robots_url, host).splitlines())
        except HttpStatusError as error:
            # No robots.txt (e.g. 404) means no rules; 401/403 means stay out.
            parser.disallow_all = error.status in ROBOTS_DENY_ALL_STATUSES
            parser.allow_all = not parser.disallow_all
        except FetchError:
            parser.disallow_all = True  # can't read the rules safely, so stay away
        return parser

    def _download(self, url: str, host: str) -> str:
        self._wait_for_turn(host)
        try:
            response = self._session.get(url, timeout=self._policy.request_timeout_seconds, stream=True)
        except requests.RequestException as error:
            raise FetchError(f"Could not download {url}: {error}") from error
        if not response.ok:
            raise HttpStatusError(url, response.status_code)
        return self._read_limited(response)

    def _wait_for_turn(self, host: str) -> None:
        last = self._last_request_at.get(host)
        if last is not None:
            remaining = self._policy.min_seconds_between_requests - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request_at[host] = self._clock()

    def _read_limited(self, response) -> str:
        body = bytearray()
        for chunk in response.iter_content(chunk_size=CHUNK_SIZE_BYTES):
            body.extend(chunk)
            if len(body) > self._policy.max_response_bytes:
                raise ResponseTooLargeError(f"Response over {self._policy.max_response_bytes} bytes")
        return body.decode(response.encoding or "utf-8", errors="replace")


def _new_session(policy: SecurityPolicy) -> requests.Session:
    session = requests.Session()
    session.headers["User-Agent"] = policy.user_agent
    session.max_redirects = policy.max_redirects
    return session
