# Basketball 2027: audit and plan

Audited 2026-12-20. Basketball `origin/dev` 1d92082. Baseball `origin/dev` 961136b, read only and not changed.

## Main findings

1. **The app was frozen in the 2026 playoffs.** Season, rosters, bracket, schedule and lineups are hard-coded for the 2026 postseason, and only its 16 playoff teams can be chosen on those pages.
2. **Some numbers shown as real were made up.** When the feed was empty, the app generated player game logs, credited a "standout" without evidence and, with Fast load on (the default), showed placeholder averages as "actual games". Fixed on the companion branch.
3. **Hard-coded legacy totals were wrong.** Jalen Brunson was listed with 760 Knicks playoff points, ranked 7th. The NBA's figure is 1,796, 3rd in franchise history. Pages now use official totals.
4. **The data source is the main launch risk.** See "Data".

## What exists

| Area | State at the start |
|---|---|
| Architecture | Streamlit. One 18,515-line `streamlit_app.py`, plus shared Daniel AI Suite modules for sign-in, workspaces and cloud saving (Supabase) |
| Branches | `dev` is the working branch, 95 commits ahead of `main`. `main` is from May 2026 |
| Live Game Center | Built, in "safe mode", never signed off during a real game. Relies on the NBA live feed |
| Box scores, play-by-play | Built, but only from the live feed |
| Playoff bracket, matchups, previous rounds | Built for the 2026 playoffs |
| Legacy Tracker, Team History | Built. Order and commentary are hand-written; totals were hand-entered |
| "AI" analysis | Rules and templates. No language model is called anywhere |
| Injuries | Read from ESPN's web page, with a small hand-written fallback list |
| Win probability | Simple formula that ignored the clock |
| Notifications, news, daily briefing, regular season, fantasy | Missing |
| Tests | At the start: 78 tests, 6 or 7 failing. No tests of basketball logic |

The six steady failures are explained under "Account security" below. A seventh, `test_team_change_round_trip`, failed only when saved state was left over from another run.

## Data

| Source | Finding |
|---|---|
| `stats.nba.com` | Has everything needed: schedule, live score and clock, standings, players, franchise totals. Box score and play-by-play came back empty during a live game and complete once it was final |
| Rate limit | Stopped answering after about 60 quick requests, and recovered within about 15 minutes |
| Cloud hosting | The site did not answer from our Google Cloud test machine (one request at each of two screen sizes, both timed out). The `nba_api` project reports the same for many cloud providers. **Expect the hosted app to have no live data from this source**; the Streamlit Cloud address itself is still to be tested |
| `cdn.nba.com` live feed | Refused every request from this machine (403) |
| Licence | NBA.com's terms restrict commercial reuse of its materials. We have no licence. **Get legal advice or a licensed feed before charging money** |
| ESPN injury page | Page scraping with no agreement. Needs a licensed replacement |

First search, since replaced by DATA_SUPPLIERS.md: Goalserve lists $250 a month or $1,500 a year for NBA/NCAA live data; BALLDONTLIE offers live box scores and play-by-play, with $299.99 a month for all sports quoted by a third party; SportsDataIO and Sportradar quote on request. Confirm price and commercial rights in writing.

Sources: [NBA terms](https://www.nba.com/terms), [nba_api](https://github.com/swar/nba_api), [Goalserve](https://www.goalserve.com/en/sport-data-feeds/nba-api/prices), [BALLDONTLIE](https://balldontlie.io), [SportsDataIO](https://sportsdata.io/pricing).

All data goes through `hoops_core/provider.py`, so changing supplier means changing one file.

## Baseball reuse

Baseball has about 330 modules. Its rules are sound, but most live-draft modules read and write the Streamlit session, import many others, or are diagnostics for one past bug. Copying them would bring that weight along. We reused rules and designs, and wrote small basketball modules without Streamlit.

| Capability | Baseball source | Basketball |
|---|---|---|
| Lineup matching | `fantasy_lineup_fill` | Adapted, plus a best-lineup version |
| Pick clock, one automatic pick per expiry | `live_draft_timer_logic`, `live_draft_expired_pick` | Same rules, rewritten |
| Late or double picks refused | `live_draft_pick_engine` | Same rule, rewritten |
| Saving with a revision check | `draft_room_shared_state`, `fantasy_shared_league_store` | Same contract, one generic store |
| Commissioner rights, private information | `fantasy_shared_league_authz` | Same rules, rewritten |
| Trades, waivers, discussion | `fantasy_trade_proposals`, `fantasy_waiver_wire`, `league_discussion_store` | Rewritten for basketball |
| Positions, categories, values, strategy | Baseball only | New |
| Database store and sign-in checks | `draft_room_supabase_store`, `fantasy_shared_league_supabase_store` | **Next.** Port once storage is approved |

`fantasy/store.py`, `fantasy/league.py` and the clock rules in `fantasy/draft.py` contain almost nothing specific to basketball. They could become the shared package once Baseball is out of its release.

Open Baseball defects to avoid copying: a chat message lost as the draft completes, and an occasional stall of the draft timer.

## State of the build (December 20, 2026, second pass)

See also [data suppliers](DATA_SUPPLIERS.md), [settings](SETTINGS.md) and [win probability](WIN_PROBABILITY.md). All work is on local branches: `feature/basketball-companion-2027`, `feature/fantasy-basketball-2027`, and both together on `integration/basketball-2027`. Rollback tags start with `rollback/`.

**Working**

- One app, Basketball Companion, with NBA Companion and Fantasy Basketball. Old Command Center links still open the right page.
- My Team Today, Live Game Center, Standings and Legacy Tracker for all 30 teams, in the regular season, playoffs and offseason.
- Live: score by quarter, estimate, momentum, what it takes, and how often such deficits were really overcome this season.
- Fantasy: mock drafts, five strategies, rankings, trade analyzer, AMI, and private leagues with shared draft rooms, lineups, waivers, trades, weekly scoring, playoffs and discussion.
- The 2026 playoff pages, kept as an archive.

**Built, waiting for something**

- Private leagues on the hosted app: need the basketball tables (`db/basketball_2027.sql` on the fantasy branch) in a hosted development database. The SQL is tested on an isolated PostgreSQL by `db/verify_on_vm.sh`.
- BALLDONTLIE: needs a free key.
- AI writing: needs to be switched on, with a key.

**Not built**

- Notifications, news, injuries and expected lineups.
- Live box score and play-by-play: needs a paid supplier.
- Playoff odds.
- Daily lineups. Lineups are weekly.

**Account security**

Fixed on December 21. This app used to grant admin by the first part of an email address, and any address containing "daniel" or "ariel" opened that person's profile. The account files now match Command Center's dev branch (67e6905): a profile belongs to the first account that signs in with it, and look-alike addresses get a private profile of their own. `tests/test_admin_email_domains.py` covers the attacks.

After deploying, reboot the app once, so no old sign-in code stays in memory.

## Development candidate, December 21

`integration/basketball-2027` holds everything. Tested on the existing Google Cloud VM with recorded data:

- The full automated suite, and the league tables on an isolated PostgreSQL 16 whose downloads were checked against published checksums. Covered: membership, commissioner rights, two people acting at once, private leagues, refused browser access, forged keys, and data surviving a restart.
- Desktop and phone browsers: every page, the late-game estimate, and a two-person draft through to the season.

**To deploy to Dev, with the owner's approval**

1. In the Dev app's secrets: `admin_emails` under `[suite_activity]`, and `balldontlie_key` under `[basketball]`.
2. Push the candidate to `dev`, then reboot the app once so no old sign-in code stays in memory.
3. Check while signed out, then signed in as the owner, then signed in as an ordinary account.
4. To go back: redeploy commit 1d92082. That brings back the admin email problem, so use it only briefly.

Private leagues stay closed on the hosted app until the tables exist in a hosted development project and `league_store` is set.

## Next

1. A free data key, and a hosted development project for the league tables.
2. Injuries and notifications.
3. A check of the estimate's last two minutes against play-by-play.
