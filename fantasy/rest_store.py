"""Leagues and drafts in Postgres, through the same REST interface the Suite uses (Supabase / PostgREST).

Tables: db/basketball_2027.sql. The server's service key is required; it is never logged or shown.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

_TABLES = {"league": "basketball_leagues", "draft": "basketball_drafts", "pool": "basketball_pools",
           "seen": "basketball_presence", "account": "basketball_accounts"}


class RestStore:
    def __init__(self, url: str, key: str) -> None:
        import requests

        self._base = url.rstrip("/")
        self._http = requests.Session()
        self._http.headers.update({"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})

    def _send(self, method: str, kind: str, *, params: dict | None = None, body: Any = None) -> tuple[int, Any]:
        response = self._http.request(method, f"{self._base}/{_TABLES[kind]}", params=params, json=body, timeout=10,
                                      headers={"Prefer": "return=representation"})
        if response.status_code == 409:  # the row already exists
            return 409, None
        if response.status_code >= 400:
            raise ConnectionError(f"The league database answered {response.status_code}.")
        return response.status_code, response.json() if response.content else None

    def _one(self, kind: str, params: dict) -> dict | None:
        _, rows = self._send("GET", kind, params={"select": "doc", "limit": "1", **params})
        return rows[0]["doc"] if rows else None

    def load(self, kind: str, key: str) -> dict | None:
        return self._one(kind, {"key": f"eq.{key}"})

    def revision(self, kind: str, key: str) -> int | None:
        """Cheap check for changes, for screens that refresh every couple of seconds."""
        _, rows = self._send("GET", kind, params={"select": "revision", "key": f"eq.{key}", "limit": "1"})
        return rows[0]["revision"] if rows else None

    def save_if_revision(self, kind: str, key: str, doc: dict, expected: int | None) -> bool:
        row: dict[str, Any] = {"doc": doc, "revision": doc["revision"]}
        if kind == "league":
            row["members"] = sorted(doc["members"])
        if expected is None:
            status, _ = self._send("POST", kind, body={"key": key, **row})
            return status != 409
        row["updated_at"] = datetime.now(timezone.utc).isoformat()
        _, changed = self._send("PATCH", kind, params={"key": f"eq.{key}", "revision": f"eq.{expected}"}, body=row)
        return bool(changed)

    def for_member(self, user: str) -> list[dict]:
        quoted = user.replace("\\", "\\\\").replace('"', '\\"')
        _, rows = self._send("GET", "league", params={"select": "doc", "members": f'cs.{{"{quoted}"}}', "limit": "50"})
        return [r["doc"] for r in rows or []]

    def by_code(self, code: str) -> dict | None:
        return self._one("league", {"code": f"eq.{code}"}) if code.isalnum() else None
