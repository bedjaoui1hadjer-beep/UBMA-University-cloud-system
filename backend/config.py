"""Configuration: loads environment variables (via python-dotenv) and exposes application settings.

Nothing is read at import time. Call :func:`load_settings` (or :func:`get_settings`)
explicitly. Error messages name the offending variable but never print secret values.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping, Optional, Tuple

#: Canonical database name, taken from docs/database_design.md.
DEFAULT_DATABASE = "university_db"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000
#: Origins of the static frontend during development (``npx serve -l 5501``, VS Code Live Server).
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5501",
    "http://127.0.0.1:5501",
    "http://localhost:5500",
    "http://127.0.0.1:5500",
)
DEFAULT_MAX_BODY_BYTES = 1_000_000  # 1 MB is far above any legitimate payload

_PLACEHOLDER_MARKERS = ("your_mongodb", "<password>", "<user>", "<cluster>")
_DB_NAME_RE = re.compile(r"^[A-Za-z0-9_\-]{1,63}$")
PROJECT_ROOT = Path(__file__).resolve().parent.parent


class ConfigError(RuntimeError):
    """Raised when the environment configuration is missing or invalid."""


@dataclass(frozen=True)
class Settings:
    """Validated application settings. The URI is hidden from ``repr`` on purpose."""

    mongodb_uri: str = field(repr=False)
    database_name: str = DEFAULT_DATABASE
    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT
    cors_origins: Tuple[str, ...] = DEFAULT_CORS_ORIGINS
    max_body_bytes: int = DEFAULT_MAX_BODY_BYTES
    server_selection_timeout_ms: int = 5000
    max_pool_size: int = 50
    log_level: str = "INFO"


def _int_var(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name)
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise ConfigError(f"Environment variable {name} must be an integer.") from None
    if not low <= value <= high:
        raise ConfigError(f"Environment variable {name} must be between {low} and {high}.")
    return value


def load_settings(
    environ: Optional[Mapping[str, str]] = None,
    *,
    load_env_file: bool = True,
    env_file: Optional[Path] = None,
) -> Settings:
    """Build and validate :class:`Settings`.

    ``environ`` lets tests inject a mapping; in that case the ``.env`` file is not read.
    Real process variables always win over the ``.env`` file.
    """
    if environ is None:
        if load_env_file:
            from dotenv import load_dotenv

            load_dotenv(env_file or PROJECT_ROOT / ".env", override=False)
        env: Mapping[str, str] = os.environ
    else:
        env = environ

    uri = (env.get("MONGODB_URI") or "").strip()
    if not uri:
        raise ConfigError("Missing required environment variable: MONGODB_URI.")
    if not uri.startswith(("mongodb://", "mongodb+srv://")):
        raise ConfigError("MONGODB_URI must start with 'mongodb://' or 'mongodb+srv://'.")
    if any(marker in uri.lower() for marker in _PLACEHOLDER_MARKERS):
        raise ConfigError("MONGODB_URI still contains placeholder text; set your real connection string.")

    database = (env.get("MONGODB_DATABASE") or DEFAULT_DATABASE).strip()
    if not _DB_NAME_RE.match(database):
        raise ConfigError("MONGODB_DATABASE may only contain letters, digits, '_' and '-' (max 63).")

    # HOST/PORT are canonical; API_HOST/API_PORT are accepted because an earlier .env used them.
    host = (env.get("HOST") or env.get("API_HOST") or DEFAULT_HOST).strip()
    port_source = {"PORT": env.get("PORT") or env.get("API_PORT")}
    port = _int_var(port_source, "PORT", DEFAULT_PORT, 1, 65535)

    raw_origins = env.get("CORS_ORIGINS")
    if raw_origins is None or not raw_origins.strip():
        origins = DEFAULT_CORS_ORIGINS
    else:
        origins = tuple(o.strip().rstrip("/") for o in raw_origins.split(",") if o.strip())

    level = (env.get("LOG_LEVEL") or "INFO").strip().upper()
    if level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
        raise ConfigError("LOG_LEVEL must be one of DEBUG, INFO, WARNING, ERROR, CRITICAL.")

    return Settings(
        mongodb_uri=uri,
        database_name=database,
        host=host,
        port=port,
        cors_origins=origins,
        max_body_bytes=_int_var(env, "MAX_BODY_BYTES", DEFAULT_MAX_BODY_BYTES, 1024, 50_000_000),
        server_selection_timeout_ms=_int_var(env, "MONGODB_TIMEOUT_MS", 5000, 100, 120_000),
        max_pool_size=_int_var(env, "MONGODB_MAX_POOL_SIZE", 50, 1, 500),
        log_level=level,
    )


_cached: Optional[Settings] = None


def get_settings() -> Settings:
    """Return process-wide settings, loading them on first use."""
    global _cached
    if _cached is None:
        _cached = load_settings()
    return _cached
