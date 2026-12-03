"""Central security policy for Best Price Book Aid (fixes CWE-547).

CWE-547 is "Use of Hard-coded, Security-relevant Constants": security values
such as timeouts or input limits written as bare numbers in many places. If one
copy is changed and another is missed, the app's security behaviour becomes
inconsistent.

The fix used here:
  * Every security value has one name and lives in one place: SecurityPolicy.
  * The values come from config/<environment>.json, picked with BOOKAID_ENV.
  * Any value can be overridden with an environment variable, e.g.
    BOOKAID_REQUEST_TIMEOUT_SECONDS=5.
  * Hard limits in LIMITS are enforced in code, so a bad config file or
    environment variable can never weaken security below a safe floor.

See docs/SECURITY_CONSTANTS.md for the full write-up.
"""

import json
import os
from dataclasses import dataclass, fields
from functools import lru_cache
from pathlib import Path

CONFIG_DIR = Path(__file__).resolve().parent / "config"
ENVIRONMENT_VARIABLE = "BOOKAID_ENV"
DEFAULT_ENVIRONMENT = "dev"
OVERRIDE_PREFIX = "BOOKAID_"
LIST_SEPARATOR = ","
TRUE_WORDS = {"1", "true", "yes", "on"}
SAFE_URL_SCHEMES = {"https", "http"}


@dataclass(frozen=True)
class Limit:
    """Smallest and largest value a setting is allowed to have."""

    low: float
    high: float

    def contains(self, value: float) -> bool:
        return self.low <= value <= self.high


# The only place the safe range of each numeric setting is written down.
LIMITS = {
    "request_timeout_seconds": Limit(1, 30),
    "min_seconds_between_requests": Limit(1, 60),
    "max_response_bytes": Limit(10_000, 5_000_000),
    "max_redirects": Limit(0, 5),
    "max_results_per_source": Limit(1, 40),
    "max_keyword_length": Limit(1, 255),
    "max_editions_per_search": Limit(1, 20),
    "max_parallel_requests": Limit(1, 16),
    "search_time_budget_seconds": Limit(3, 60),
    "refresh_after_minutes": Limit(15, 10_080),
    "refresh_batch_size": Limit(1, 200),
}


@dataclass(frozen=True)
class SecurityPolicy:
    """Every security-relevant setting used by the scraper and PriceSort."""

    request_timeout_seconds: float
    min_seconds_between_requests: float
    max_response_bytes: int
    max_redirects: int
    max_results_per_source: int
    max_keyword_length: int
    max_editions_per_search: int
    max_parallel_requests: int
    search_time_budget_seconds: float
    refresh_after_minutes: int
    refresh_batch_size: int
    respect_robots_txt: bool
    allowed_url_schemes: tuple[str, ...]
    user_agent: str


class InvalidPolicyError(ValueError):
    """Raised when a config value is missing, the wrong type or out of range."""


def load_policy(environment: str | None = None, overrides: dict | None = None) -> SecurityPolicy:
    """Build a validated policy from a config file plus environment overrides."""
    environment = environment or os.environ.get(ENVIRONMENT_VARIABLE, DEFAULT_ENVIRONMENT)
    raw = _read_config_file(environment)
    raw.update(_overrides_from(os.environ if overrides is None else overrides))
    policy = _build_policy(raw)
    _validate(policy)
    return policy


@lru_cache(maxsize=1)
def get_policy() -> SecurityPolicy:
    """The policy for the current environment, loaded once per process."""
    return load_policy()


def _read_config_file(environment: str) -> dict:
    path = CONFIG_DIR / f"{environment}.json"
    if not path.is_file():
        raise InvalidPolicyError(f"No security config for environment '{environment}' ({path})")
    return json.loads(path.read_text(encoding="utf-8"))


def _overrides_from(variables: dict) -> dict:
    """Pick out BOOKAID_<SETTING> variables that name a real setting."""
    names = {field.name for field in fields(SecurityPolicy)}
    found = {}
    for key, value in variables.items():
        name = key.removeprefix(OVERRIDE_PREFIX).lower()
        if key.startswith(OVERRIDE_PREFIX) and name in names:
            found[name] = value
    return found


def _build_policy(raw: dict) -> SecurityPolicy:
    values = {}
    for field in fields(SecurityPolicy):
        if field.name not in raw:
            raise InvalidPolicyError(f"Missing security setting '{field.name}'")
        values[field.name] = _convert(raw[field.name], field.type)
    return SecurityPolicy(**values)


def _convert(value, target_type):
    """Turn a JSON or environment-variable value into the field's type."""
    converter = CONVERTERS.get(target_type, target_type)
    try:
        return converter(value)
    except (TypeError, ValueError) as error:
        raise InvalidPolicyError(f"Bad value {value!r}: {error}") from error


def _to_bool(value) -> bool:
    return value if isinstance(value, bool) else str(value).strip().lower() in TRUE_WORDS


def _to_words(value) -> tuple[str, ...]:
    items = value.split(LIST_SEPARATOR) if isinstance(value, str) else value
    return tuple(str(item).strip().lower() for item in items)


CONVERTERS = {bool: _to_bool, tuple[str, ...]: _to_words}


def _validate(policy: SecurityPolicy) -> None:
    _check_limits(policy)
    _check_url_schemes(policy)
    _check_user_agent(policy)


def _check_limits(policy: SecurityPolicy) -> None:
    for name, limit in LIMITS.items():
        value = getattr(policy, name)
        if not limit.contains(value):
            raise InvalidPolicyError(f"{name}={value} is outside the safe range {limit.low}-{limit.high}")


def _check_url_schemes(policy: SecurityPolicy) -> None:
    schemes = set(policy.allowed_url_schemes)
    if not schemes or not schemes <= SAFE_URL_SCHEMES:
        raise InvalidPolicyError(f"allowed_url_schemes must be a subset of {sorted(SAFE_URL_SCHEMES)}")


def _check_user_agent(policy: SecurityPolicy) -> None:
    if not policy.user_agent.strip():
        raise InvalidPolicyError("user_agent must not be empty")
