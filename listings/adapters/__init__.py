"""Adapter registry. An adapter takes a Source and a Context and returns Show rows.

Add an adapter only when a real source needs it.
"""

from dataclasses import dataclass
from datetime import date
from typing import Callable

from ..config import Config, Source
from ..schema import Show


@dataclass
class Context:
    today: date
    config: Config


Adapter = Callable[[Source, Context], tuple[list[Show], dict]]
"""Returns (rows, meta). meta is for debugging (counts, token usage, notes): `-v` prints it, and
its `warnings` list is always printed."""


def get(name: str) -> Adapter:
    if name == "squarespace":
        from .squarespace import fetch
    elif name == "citadel":
        from .citadel import fetch
    elif name == "events_calendar":
        from .events_calendar import fetch
    elif name == "red61":
        from .red61 import fetch
    elif name == "theatrecentre":
        from .theatrecentre import fetch
    elif name == "llm":
        from .llm import fetch
    else:
        raise KeyError(f"unknown adapter {name!r}")
    return fetch
