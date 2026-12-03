"""Unit tests for the central CWE-547 security policy."""

import pytest

from security_settings import CONFIG_DIR, LIMITS, InvalidPolicyError, load_policy

ENVIRONMENTS = sorted(path.stem for path in CONFIG_DIR.glob("*.json"))


@pytest.mark.parametrize("environment", ENVIRONMENTS)
def test_every_shipped_config_is_valid(environment):
    assert load_policy(environment, overrides={})


def test_production_only_allows_https():
    assert load_policy("production", overrides={}).allowed_url_schemes == ("https",)


def test_environment_variable_overrides_a_setting():
    policy = load_policy("dev", overrides={"BOOKAID_REQUEST_TIMEOUT_SECONDS": "5"})
    assert policy.request_timeout_seconds == 5.0


def test_unrelated_environment_variables_are_ignored():
    assert load_policy("dev", overrides={"BOOKAID_NOT_A_SETTING": "x", "PATH": "/bin"})


def test_boolean_and_list_overrides_are_parsed():
    overrides = {"BOOKAID_RESPECT_ROBOTS_TXT": "true", "BOOKAID_ALLOWED_URL_SCHEMES": "HTTPS"}
    policy = load_policy("dev", overrides=overrides)
    assert policy.respect_robots_txt is True
    assert policy.allowed_url_schemes == ("https",)


@pytest.mark.parametrize("name", sorted(LIMITS))
def test_value_above_hard_limit_is_refused(name):
    too_big = LIMITS[name].high + 1
    with pytest.raises(InvalidPolicyError):
        load_policy("dev", overrides={f"BOOKAID_{name.upper()}": str(too_big)})


@pytest.mark.parametrize("name", sorted(LIMITS))
def test_value_below_hard_limit_is_refused(name):
    too_small = LIMITS[name].low - 1
    with pytest.raises(InvalidPolicyError):
        load_policy("dev", overrides={f"BOOKAID_{name.upper()}": str(too_small)})


def test_unsafe_url_scheme_is_refused():
    with pytest.raises(InvalidPolicyError):
        load_policy("dev", overrides={"BOOKAID_ALLOWED_URL_SCHEMES": "https,file"})


def test_non_numeric_value_is_refused():
    with pytest.raises(InvalidPolicyError):
        load_policy("dev", overrides={"BOOKAID_MAX_REDIRECTS": "lots"})


def test_unknown_environment_is_refused():
    with pytest.raises(InvalidPolicyError):
        load_policy("nowhere", overrides={})


def test_missing_setting_is_refused(tmp_path, monkeypatch):
    (tmp_path / "broken.json").write_text("{}", encoding="utf-8")
    monkeypatch.setattr("security_settings.CONFIG_DIR", tmp_path)
    with pytest.raises(InvalidPolicyError):
        load_policy("broken", overrides={})
