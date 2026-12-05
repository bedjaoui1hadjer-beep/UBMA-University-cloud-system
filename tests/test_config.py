"""Configuration validation (no database needed)."""

import pytest

from backend.config import ConfigError, DEFAULT_DATABASE, load_settings

GOOD = {"MONGODB_URI": "mongodb+srv://user:s3cret@cluster0.example.mongodb.net/?retryWrites=true"}


def test_minimal_valid_environment_uses_documented_defaults():
    s = load_settings(GOOD)
    assert s.database_name == DEFAULT_DATABASE == "university_db"
    assert (s.host, s.port) == ("127.0.0.1", 8000)
    assert "http://localhost:5501" in s.cors_origins


def test_missing_uri_names_the_variable():
    with pytest.raises(ConfigError, match="MONGODB_URI"):
        load_settings({})


@pytest.mark.parametrize("bad", ["not-a-uri", "http://x", "your_mongodb_atlas_connection_string_here",
                                 "mongodb+srv://<user>:<password>@cluster.mongodb.net"])
def test_invalid_or_placeholder_uri_rejected(bad):
    with pytest.raises(ConfigError):
        load_settings({"MONGODB_URI": bad})


def test_errors_never_contain_the_secret():
    env = {"MONGODB_URI": "mongodb://user:TOPSECRET@h/", "PORT": "abc"}
    with pytest.raises(ConfigError) as err:
        load_settings(env)
    assert "TOPSECRET" not in str(err.value)


def test_repr_hides_uri():
    assert "s3cret" not in repr(load_settings(GOOD))


@pytest.mark.parametrize("env", [{"PORT": "0"}, {"PORT": "70000"}, {"PORT": "x"},
                                 {"MONGODB_DATABASE": "bad name!"}, {"LOG_LEVEL": "LOUD"}])
def test_invalid_values_rejected(env):
    with pytest.raises(ConfigError):
        load_settings({**GOOD, **env})


def test_legacy_api_host_port_names_still_work():
    s = load_settings({**GOOD, "API_HOST": "0.0.0.0", "API_PORT": "9001"})
    assert (s.host, s.port) == ("0.0.0.0", 9001)


def test_cors_origins_override_is_parsed():
    s = load_settings({**GOOD, "CORS_ORIGINS": "http://a.test/, http://b.test"})
    assert s.cors_origins == ("http://a.test", "http://b.test")
