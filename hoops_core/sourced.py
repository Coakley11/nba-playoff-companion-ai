"""Data together with where it came from and how old it is."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Sourced:
    data: Any
    fetched_at: float | None = None
    source: str = ""
    stale: bool = False
    error: str = ""
    recorded: bool = False  # replayed from a file for development: never present it as live
    loading: bool = False

    @property
    def ok(self) -> bool:
        return self.data is not None

    def age_seconds(self, now: float | None = None) -> float | None:
        return None if self.fetched_at is None else max(0.0, (now or time.time()) - self.fetched_at)


class NotPublished(Exception):
    """The supplier answered, but has no content for this yet."""
