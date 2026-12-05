"""Request/route primitives shared by the server and the route modules."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from .responses import ApiResponse


@dataclass
class Request:
    method: str
    path: str
    params: Dict[str, str] = field(default_factory=dict)
    query: Dict[str, str] = field(default_factory=dict)
    body: Optional[Dict[str, Any]] = None
    headers: Dict[str, str] = field(default_factory=dict)
    settings: Any = None
    db: Any = None  # pymongo.database.Database


Handler = Callable[[Request], ApiResponse]


@dataclass
class Route:
    method: str
    pattern: "re.Pattern[str]"
    handler: Handler


def route(method: str, path: str, handler: Handler) -> Route:
    """``path`` may contain ``{name}`` placeholders matching one path segment."""
    regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", path)
    return Route(method.upper(), re.compile(f"^{regex}$"), handler)
