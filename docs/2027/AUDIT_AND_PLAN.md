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
| Tests | 78 tests, 6 or 7 failing before this work. No tests of basketball logic |

The six steady failures concern the developer workspace and account ownership (`test_developer_workspace_gating`, `test_portfolio_polish`, `test_workspace_account_ownership`). They are unrelated to this work and still open. A seventh, `test_team_change_round_trip`, failed only when saved state was left over from another run.

## Data

| Source | Finding |
|---|---|
| `stats.nba.com` | Has everything needed: schedule, live score and clock, standings, players, franchise totals. Box score and play-by-play came back empty during a live game and complete once it was final |
| Rate limit | Stopped answering after about 60 quick requests, and recovered within about 15 minutes |
| Cloud hosting | The site did not answer from our Google Cloud test machine (one request at each of two screen sizes, both timed out). The `nba_api` project reports the same for many cloud providers. **Expect the hosted app to have no live data from this source**; the Streamlit Cloud address itself is still to be tested |
| `cdn.nba.com` live feed | Refused every request from this machine (403) |
| Licence | NBA.com's terms restrict commercial reuse of its materials. We have no licence. **Get legal advice or a licensed feed before charging money** |
| ESPN injury page | Page scraping with no agreement. Needs a licensed replacement |

Paid options found in one search, none bought: Goalserve lists $250 a month or $1,500 a year for NBA/NCAA live data; BALLDONTLIE offers live box scores and play-by-play, with $299.99 a month for all sports quoted by a third party; SportsDataIO and Sportradar quote on request. Confirm price and commercial rights in writing.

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

## Built so far (local branches, not pushed)

| Branch | Contents |
|---|---|
| `feature/basketball-companion-2027` | Shared data layer and win model. My Team Today for all 30 teams, with off-day, pregame, live and postgame briefings. Followed players. Official franchise rankings. Invented numbers removed |
| `feature/fantasy-basketball-2027` | Draft simulator, rankings, trade analyzer and saved drafts. League engine, tested but not open to users |
| `integration/basketball-2027` | Both together |

Rollback point: tag `rollback/dev-1d92082-20261220`.

## Not built

- Notifications, news, injuries and expected lineups in the briefing.
- Live box score, scoring runs and play-by-play during a game. The analysis code exists, but the feed we can reach is empty until the final.
- Playoff odds. The briefing shows seed and games behind, not a probability.
- Language-model writing. Briefings are built from templates and facts.
- Fantasy: hosted leagues, multiplayer draft rooms, weekly lineups and live scoring, and an AI general manager.
- Moving the 2026 playoff pages to the current season. They still show the 2026 postseason.

## Sequence

1. **Now:** decide the data supplier, and review these branches.
2. **January:** hosted league storage and multiplayer draft room. Injuries and expected lineups in the briefing. Season-independent playoff pages.
3. **February:** live box score and runs, notifications, optional language-model briefings, weekly fantasy scoring.
4. **March:** beta, load and memory tests, late-game model check against play-by-play.
5. **April:** playoff-ready Companion.
6. **Autumn 2027:** full-season fantasy.

## Decisions needed from the owner

1. Data supplier and monthly budget.
2. New tables for leagues and drafts, in a test database first.
3. Whether to use a paid language model for briefings.
