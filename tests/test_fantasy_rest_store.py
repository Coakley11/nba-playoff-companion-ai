"""The database store against an in-process stand-in for the REST interface.

The stand-in understands only the few filters the store uses, and refuses anything else. It checks our requests and
how we handle the answers. It does NOT check db/basketball_2027.sql or its access rules: that needs a real database.
"""

import json
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from hoops_fixtures import provider  # noqa: E402

from fantasy import backend, rooms  # noqa: E402
from fantasy import draft as dr  # noqa: E402
from fantasy import league as lg  # noqa: E402
from fantasy import store as fs  # noqa: E402
from fantasy.rest_store import RestStore  # noqa: E402
from fantasy.rules import Settings  # noqa: E402
from fantasy.valuation import build_pool  # noqa: E402

KEY = "service-key"


@pytest.fixture
def server():
    tables: dict[str, dict[str, dict]] = {"basketball_leagues": {}, "basketball_drafts": {}, "basketball_pools": {}}
    lock = threading.Lock()

    def match(row: dict, column: str, test: str) -> bool:
        op, _, value = test.partition(".")
        if op == "cs" and column == "members":
            inner = re.fullmatch(r'\{"((?:[^"\\]|\\.)*)"\}', value)
            assert inner, value
            return re.sub(r"\\(.)", r"\1", inner[1]) in row["members"]
        assert op == "eq", test
        have = row["doc"].get("code") if column == "code" else row[column]
        return str(have) == value

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, status, body=None):
            data = json.dumps(body).encode() if body is not None else b""
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def handle_any(self):
            url = urlparse(self.path)
            table, query = tables[url.path.strip("/")], {k: v[0] for k, v in parse_qs(url.query).items()}
            size = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(size)) if size else None
            if self.headers.get("Authorization") != f"Bearer {KEY}" or self.headers.get("apikey") != KEY:
                return self.reply(401, {"message": "refused"})
            columns = [c for c in query if c not in ("select", "limit")]
            with lock:
                rows = [r for r in table.values() if all(match(r, c, query[c]) for c in columns)]
                if self.command == "GET":
                    picked = [{query["select"]: r[query["select"]]} for r in rows[: int(query["limit"])]]
                    return self.reply(200, picked)
                if self.command == "POST":
                    if body["key"] in table:
                        return self.reply(409, {"message": "duplicate"})
                    table[body["key"]] = body
                    return self.reply(201, [body])
                assert self.command == "PATCH" and set(columns) == {"key", "revision"}  # never an unguarded update
                for r in rows:
                    r.update(body)
                return self.reply(200, rows)

        do_GET = do_POST = do_PATCH = handle_any

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()


def make(n=3, **kw):
    g = lg.create("DB test", "u0", "User 0", "Team 0", Settings(playoff_teams=2, **kw), n, 0)
    for i in range(1, n):
        lg.join(g, f"u{i}", f"User {i}", f"Team {i}", g["code"], 0)
    return g


def test_save_load_find_and_refuse_stale_writes(server):
    s, g = RestStore(server, KEY), make()
    odd = 'a"b,{c}\\d'
    g["members"][odd] = {"name": "Odd", "team": "t"}
    doc = fs.create(s, "league", g["id"], g)
    assert s.load("league", g["id"]) == doc and s.revision("league", g["id"]) == 1
    assert s.by_code(g["code"])["id"] == g["id"] and s.by_code("NOPE1234") is None and s.by_code("a,b") is None
    assert [x["id"] for x in s.for_member("u1")] == [x["id"] for x in s.for_member(odd)] == [g["id"]]
    assert s.for_member("a") == [] and s.load("league", "missing") is None
    with pytest.raises(fs.Conflict):
        fs.create(s, "league", g["id"], g)
    assert s.save_if_revision("league", g["id"], {**doc, "revision": 2}, 1)
    assert not s.save_if_revision("league", g["id"], {**doc, "revision": 2}, 1)


def test_simultaneous_messages_are_all_kept(server):
    g = make()
    fs.create(RestStore(server, KEY), "league", g["id"], g)

    def say(i):
        fs.update(RestStore(server, KEY), "league", g["id"], lambda d: lg.post(d, f"u{i % 3}", f"m{i}", i), attempts=100)

    with ThreadPoolExecutor(5) as ex:
        list(ex.map(say, range(15)))
    saved = RestStore(server, KEY).load("league", g["id"])["messages"]
    assert sorted(m["body"] for m in saved) == sorted(f"m{i}" for i in range(15))


def test_shared_draft_through_the_store(server):
    s, g = RestStore(server, KEY), make(pick_seconds=30)
    fs.create(s, "league", g["id"], g)
    pool = build_pool(provider().player_totals("2026-27").data, Settings(), teams=3, min_games=1)
    rooms.open_room(s, g["id"], "u0", pool, shuffle=False)
    draft, _ = rooms.act(s, g["id"], lambda d: dr.start(d, 0))
    first = draft["teams"][0]["id"]

    def click(i):
        try:
            rooms.act(RestStore(server, KEY), g["id"], lambda d: dr.pick(d, first, pool[i]["id"], 1, 1))
            return 1
        except dr.DraftError:
            return 0

    with ThreadPoolExecutor(5) as ex:
        assert sum(ex.map(click, range(5))) == 1
    with ThreadPoolExecutor(5) as ex:  # the next clock runs out while five screens watch
        list(ex.map(lambda _: rooms.poll(RestStore(server, KEY), g["id"], 40), range(5)))
    assert len(rooms.load(s, g["id"])["picks"]) == 2


def test_errors_never_contain_the_key(server):
    with pytest.raises(ConnectionError) as e:
        RestStore(server, "wrong-secret").load("league", "x")
    assert "wrong-secret" not in str(e.value) and "401" in str(e.value)


class St:
    def __init__(self, session=None, query=None):
        self.session_state, self.query_params = session or {}, query or {}


def test_leagues_are_closed_unless_set_up(monkeypatch):
    for k in ("LEAGUE_STORE", "LEAGUE_DB_URL", "LEAGUE_DB_KEY", "LEAGUE_DB_SHARED", "LEAGUE_DEV_USERS"):
        monkeypatch.delenv(f"HOOPS_{k}", raising=False)
    with pytest.raises(backend.Closed, match="not open yet"):
        backend.store()
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "database")
    with pytest.raises(backend.Closed, match="not set up"):
        backend.store()
    monkeypatch.setenv("HOOPS_LEAGUE_DB_URL", "https://suite.example.co/rest/v1")
    monkeypatch.setenv("HOOPS_LEAGUE_DB_KEY", "k")
    monkeypatch.setattr(backend, "_suite_host", lambda: "suite.example.co")
    with pytest.raises(backend.Closed, match="Suite's own project"):
        backend.store()


def test_who_you_are_comes_from_sign_in(monkeypatch):
    import suite_auth

    monkeypatch.setenv("HOOPS_LEAGUE_DEV_USERS", "on")
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "database")
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: True)
    forged = St({"_suite_auth_user_id": "someone"}, {"dev_user": "someone"})
    with pytest.raises(backend.Closed, match="Sign in"):
        backend.visitor(forged)
    real = St({"_suite_auth_user_id": "id-1", "_suite_auth_session": True, "_suite_auth_user_email": "fan@example.com"},
              {"dev_user": "other"})
    assert backend.visitor(real) == backend.Visitor("id-1", "fan")
    monkeypatch.setattr(suite_auth, "is_auth_enabled", lambda: False)
    with pytest.raises(backend.Closed, match="need sign-in"):
        backend.visitor(St(query={"dev_user": "x"}))
    monkeypatch.setenv("HOOPS_LEAGUE_STORE", "local")
    assert backend.visitor(St(query={"dev_user": "x"})).id == "dev:x"
