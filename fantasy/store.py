"""Saving leagues and drafts safely when several people act at once.

Same contract as Baseball Explorer's shared stores: every document has a revision, and a save only goes
through if nobody else saved first. ``update`` reloads and retries, so no change is silently lost.
"""

from __future__ import annotations

import copy
import json
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol


class Conflict(Exception):
    """Too many people changed this at once; nothing was saved."""


class Store(Protocol):
    def load(self, kind: str, key: str) -> dict | None: ...

    def save_if_revision(self, kind: str, key: str, doc: dict, expected: int | None) -> bool: ...

    def for_member(self, user: str) -> list[dict]:
        """Every league this user belongs to."""

    def by_code(self, code: str) -> dict | None:
        """The league with this invitation code."""


class _Scan:
    """Finding leagues by looking through them all: fine for tests and one machine."""

    def _leagues(self) -> list[dict]:
        return [d for d in (self.load("league", k) for k in self.keys("league")) if d]

    def for_member(self, user: str) -> list[dict]:
        return [d for d in self._leagues() if user in d["members"]]

    def by_code(self, code: str) -> dict | None:
        return next((d for d in self._leagues() if d["code"] == code), None)


class MemoryStore(_Scan):
    def __init__(self) -> None:
        self._docs: dict[tuple[str, str], dict] = {}
        self._lock = threading.Lock()

    def load(self, kind: str, key: str) -> dict | None:
        with self._lock:
            return copy.deepcopy(self._docs.get((kind, key)))

    def save_if_revision(self, kind: str, key: str, doc: dict, expected: int | None) -> bool:
        with self._lock:
            current = self._docs.get((kind, key))
            if (current["revision"] if current else None) != expected:
                return False
            self._docs[(kind, key)] = copy.deepcopy(doc)
            return True

    def keys(self, kind: str) -> list[str]:
        with self._lock:
            return sorted(k for d, k in self._docs if d == kind)


class FileStore(_Scan):
    """One JSON file per document. For one machine; a hosted, multi-server league needs the database store."""

    def __init__(self, folder: str | Path) -> None:
        self._folder = Path(folder)

    def _path(self, kind: str, key: str) -> Path:
        if not re.fullmatch(r"[a-z]+", kind) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", key):
            raise ValueError("bad document name")
        return self._folder / kind / f"{key}.json"

    def load(self, kind: str, key: str) -> dict | None:
        path = self._path(kind, key)
        for _ in range(20):  # Windows refuses a read in the instant a file is being replaced
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except FileNotFoundError:
                return None
            except PermissionError:
                time.sleep(0.01)
        return json.loads(path.read_text(encoding="utf-8"))

    def save_if_revision(self, kind: str, key: str, doc: dict, expected: int | None) -> bool:
        path = self._path(kind, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        lock = path.with_suffix(".lock")
        if not self._acquire(lock):
            return False
        try:
            current = self.load(kind, key)
            if (current["revision"] if current else None) != expected:
                return False
            temp = path.with_suffix(f".{os.getpid()}.{threading.get_ident()}.tmp")
            temp.write_text(json.dumps(doc), encoding="utf-8")
            for attempt in range(50):
                try:
                    temp.replace(path)
                    return True
                except PermissionError:  # a reader has the file open for a moment
                    time.sleep(0.01)
            temp.unlink(missing_ok=True)
            return False
        finally:
            lock.unlink(missing_ok=True)

    @staticmethod
    def _acquire(lock: Path, wait: float = 3.0, stale: float = 30.0) -> bool:
        end = time.monotonic() + wait
        while time.monotonic() < end:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
                return True
            except (FileExistsError, PermissionError):
                try:
                    if time.time() - lock.stat().st_mtime > stale:  # left behind by a crash
                        lock.unlink(missing_ok=True)
                except OSError:
                    pass
                time.sleep(0.01)
        return False

    def keys(self, kind: str) -> list[str]:
        return sorted(p.stem for p in (self._folder / kind).glob("*.json"))


def create(store: Store, kind: str, key: str, doc: dict) -> dict:
    fresh = {**doc, "revision": 1}
    if not store.save_if_revision(kind, key, fresh, None):
        raise Conflict("That already exists.")
    return fresh


def update(store: Store, kind: str, key: str, change: Callable[[dict], Any], attempts: int = 25) -> tuple[dict, Any]:
    """Load, apply ``change`` in place, save. If ``change`` raises, nothing is saved."""
    for attempt in range(attempts):
        doc = store.load(kind, key)
        if doc is None:
            raise KeyError(key)
        before = doc["revision"]
        result = change(doc)
        doc["revision"] = before + 1
        if store.save_if_revision(kind, key, doc, before):
            return doc, result
        time.sleep(min(0.05, 0.002 * (attempt + 1)))
    raise Conflict("Several people changed this at the same moment. Please try again.")


def leagues_for(store: Store, user: str) -> list[dict]:
    """Only the leagues this user belongs to, each filtered to what they may see."""
    from fantasy.league import view_for

    return [view_for(d, user) for d in store.for_member(user) if user in d["members"]]
