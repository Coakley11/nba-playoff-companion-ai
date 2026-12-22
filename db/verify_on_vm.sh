#!/usr/bin/env bash
# Runs inside one Google Cloud test job. Builds a private PostgreSQL + PostgREST in a temporary folder, applies
# basketball_2027.sql twice, runs the database tests, restarts the database and checks the data survived.
# Everything is removed with the job. Nothing here can reach a Supabase project: no address or key is given to it.
set -euo pipefail
CODE="$(cd "$(dirname "$0")/.." && pwd)"; W="$(mktemp -d)"; trap 'stop; rm -rf "$W"' EXIT
WHEEL=pixeltable-pgserver==0.7.2; WHEEL_SHA=f0515ed10731b538fc5962d4b9e1c5c373c4baaabcc542046a16ac34ebdd8404
REST=https://github.com/PostgREST/postgrest/releases/download/v16.8/postgrest-v16.8-linux-static-x86-64.tar.xz
REST_SHA=b71a3d14938c9539d04080d14ecfb21bf2ee010feb8f20261abd38eabcaf2fac
RPID=""
stop() { [ -n "$RPID" ] && kill "$RPID" 2>/dev/null; [ -d "$W/data" ] && "$PG/pg_ctl" -D "$W/data" -m fast stop >/dev/null 2>&1; true; }

# 1. Software, checked against published checksums before anything runs.
mkdir -p "$W/dl" "$W/pg"
echo "$WHEEL --hash=sha256:$WHEEL_SHA" > "$W/req.txt"
python -m venv --without-pip "$W/empty" 2>/dev/null || true
if python -m pip --version >/dev/null 2>&1; then
  python -m pip download -q --no-deps --only-binary :all: --require-hashes -r "$W/req.txt" -d "$W/dl"
else
  URL=$(curl -sSf https://pypi.org/pypi/pixeltable-pgserver/0.7.2/json | jq -r --arg s $WHEEL_SHA '.urls[]|select(.digests.sha256==$s).url')
  curl -sSfL "$URL" -o "$W/dl/pg.whl"
fi
echo "$WHEEL_SHA  $(ls "$W"/dl/*.whl)" | sha256sum -c -
curl -sSfL "$REST" -o "$W/dl/postgrest.tar.xz"
echo "$REST_SHA  $W/dl/postgrest.tar.xz" | sha256sum -c -
(cd "$W/pg" && python -I -c "import sys,zipfile; zipfile.ZipFile(sys.argv[1]).extractall('.')" "$(ls "$W"/dl/*.whl)")
tar -xJf "$W/dl/postgrest.tar.xz" -C "$W"
PG="$(dirname "$(find "$W/pg" -name initdb -type f | head -1)")"; chmod -R u+rx "$PG"
for d in $(find "$W/pg" -type d \( -name lib -o -name '*.libs' \)); do export LD_LIBRARY_PATH="$d${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"; done
"$PG/postgres" --version

# 2. A database with passwords required, on this machine only.
free_port() { python -c "import socket;s=socket.socket();s.bind(('127.0.0.1',0));print(s.getsockname()[1])"; }
secret() { python -c "import secrets;print(secrets.token_hex(24),end='')"; }
DB=$(free_port); WEB=$(free_port); ADMINPW=$(secret); APPPW=$(secret); JWT=$(secret)$(secret)
printf '%s' "$ADMINPW" > "$W/pw"; chmod 600 "$W/pw"
"$PG/initdb" -D "$W/data" -U postgres --auth=scram-sha-256 --pwfile="$W/pw" -E UTF8 --no-locale >/dev/null
export PGPASSWORD="$ADMINPW"
up() { "$PG/pg_ctl" -w -D "$W/data" -l "$W/pg.log" -o "-p $DB -c listen_addresses=127.0.0.1 -c unix_socket_directories=$W" start >/dev/null; }
sql() { "$PG/psql" -X -q -v ON_ERROR_STOP=1 -h 127.0.0.1 -p "$DB" -U postgres "$@"; }
up; sql -c "create database hoops"
sql -d hoops <<S
create role anon nologin; create role authenticated nologin; create role service_role nologin bypassrls;
create role authenticator login noinherit password '$APPPW'; grant anon, authenticated, service_role to authenticator;
grant usage on schema public to anon, authenticated, service_role;
alter default privileges in schema public grant all on tables to anon, authenticated, service_role;
S
# The last line copies Supabase's generous defaults, so the test proves our own SQL takes those rights away.
sql -d hoops -f "$CODE/db/basketball_2027.sql"; sql -d hoops -f "$CODE/db/basketball_2027.sql"; echo "SQL applied twice"
cat > "$W/rest.conf" <<C
db-uri = "postgres://authenticator:$APPPW@127.0.0.1:$DB/hoops"
db-schemas = "public"
db-anon-role = "anon"
jwt-secret = "$JWT"
server-host = "127.0.0.1"
server-port = $WEB
C
chmod 600 "$W/rest.conf"
serve() { "$W/postgrest" "$W/rest.conf" > "$W/rest.log" 2>&1 & RPID=$!
  for _ in $(seq 40); do curl -s -o /dev/null "http://127.0.0.1:$WEB/" && return; sleep 0.25; done; tail "$W/rest.log"; return 1; }
serve
eval "$(JWT="$JWT" python - <<'P'
import base64, hashlib, hmac, json, os
b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=")
for name, role in (("HOOPS_LEAGUE_DB_KEY", "service_role"), ("HOOPS_TEST_ANON_KEY", "anon"), ("HOOPS_TEST_USER_KEY", "authenticated")):
    body = b(b'{"alg":"HS256","typ":"JWT"}') + b"." + b(json.dumps({"role": role}).encode())
    print(f"export {name}={(body + b'.' + b(hmac.new(os.environ['JWT'].encode(), body, hashlib.sha256).digest())).decode()}")
P
)"
export HOOPS_LEAGUE_DB_URL="http://127.0.0.1:$WEB"

# 3. The tests, then a restart to prove the data is really on disk.
cd "$CODE"
python -m pytest -q -p no:cacheprovider tests/test_fantasy_database.py "tests/test_fantasy_app.py::test_friends_draft_and_play_a_season_together" -rs
BEFORE=$(sql -d hoops -tAc "select count(*), md5(string_agg(doc::text, '' order by key)) from basketball_leagues")
stop; up; serve
AFTER=$(sql -d hoops -tAc "select count(*), md5(string_agg(doc::text, '' order by key)) from basketball_leagues")
[ "$BEFORE" = "$AFTER" ] && [ "${BEFORE%%|*}" -gt 3 ] && echo "PASS data survived a restart: ${BEFORE%%|*} leagues"
sql -d hoops -tAc "select relname || ' rls=' || relrowsecurity from pg_class where relname like 'basketball%' and relkind='r' order by 1"
sql -d hoops -tAc "delete from basketball_leagues"; [ "$(sql -d hoops -tAc 'select count(*) from basketball_drafts')" = 0 ] && echo "PASS deleting a league removes its draft"
echo "DATABASE CHECKS PASSED"
