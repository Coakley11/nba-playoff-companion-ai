# Fantasy Basketball roadmap: what Baseball Explorer has, and what Basketball needs

Prepared December 21, 2026 from a read-only snapshot of Baseball Explorer `dev` (`d044f31`): 510 modules, 852 test
files. Baseball was not changed. Basketball stays an independent app: proven Baseball designs and tests are copied
and adapted, never imported.

**Approach.** Baseball's value is in its rules, its tests and its hard-won lessons, more than in its file layout.
About 115 Baseball modules (42,600 lines) are diagnostics for one Streamlit timer bug, and most live-draft modules
share state through about 40 session keys. So for each capability: port the pure logic and its tests, rebuild the
screen in Basketball's smaller structure, and keep Baseball's behaviour where users would notice.

Legend: ✅ done in Basketball · 🟡 partly · ⬜ not yet · ➕ Basketball has it, Baseball does not.

## 1. Draft Center

| Capability | Baseball | Basketball now | Plan | Phase |
|---|---|---|---|---|
| Mock draft against computer teams | Solo live draft and Draft Lab | ✅ Snake mock, 2–16 teams, timer, pause/resume | Keep | — |
| Computer opponents with their own style | Shared auto-pick rule only | 🟡 Five strategies, one per opponent | Adapt Baseball's legal-position filter | F1 |
| Recommendations with reasons | Decision Score (value, rank, need, scarcity, trend), survival odds, "Why this pick" (`live_draft_pick_scoring.py`) | 🟡 Draft coach: rank and open slot | **Port** the Decision Score and survival odds with basketball inputs (9-cat z-scores or points, PG/SG/SF/PF/C scarcity, games this week) | F1 |
| Draft strategies | Global queue, named strategies, in-draft approaches | ✅ Five strategies, private per manager | Add the queue modes (fixed vs adaptive) | F2 |
| Ask the coach during a draft | AMI draft coach | ✅ AMI | Add "should I take a center now or wait?" using survival odds | F1 |
| Live multiplayer room | Create by code, lobby, start countdown, leave/cancel | ✅ Create/join by code, shared room, refresh | Add start countdown, leave, cancel and lobby presence | F2 |
| Concurrency | Revision plus write id; side writes such as chat keep the board revision; zero-row PATCH checked | 🟡 Revision check | **Port** the write-id rule and the PostgREST-shaped fake from `test_shared_room_concurrent_writes` | F1 |
| Pick clock rules | Clock starts at first live paint; one auto-pick per pick; a guest takes over if the host stalls | 🟡 One auto-pick per expiry | **Port** first-paint start and the takeover lease | F1 |
| Draft chat | Room chat, private messages | ⬜ (league talk exists) | Port `live_draft_chat` rules | F2 |
| Player search and filtering | Accent-insensitive names, position filter | ✅ Search, 40 shown, queue | Port name normalisation ("Jokić" = "Jokic") | F1 |
| Player cards | Profile and recommendation cards with stat chips | ⬜ | Build basketball cards: per-game line, position, team, games this week | F2 |
| Player photos | MLB headshots, initials fallback | ⬜ | **Owner decision.** NBA.com and ESPN images are not licensed for us; Wikimedia needs per-image credit and a publicity-rights decision. Start with initials badges | F2 |
| Draft boards and rosters | Board, rosters, per-pick grades | ✅ Board and rosters | Add per-pick grades after the draft | F2 |
| Draft history and saved drafts | Library: browse, rename, duplicate, delete, active league | 🟡 Last saved mock drafts | Build a draft library with rename and delete | F2 |
| Post-draft analysis | Strengths, gaps, best and worst picks, trade ideas, export | 🟡 Lineup rank | Port the analysis shape | F2 |
| Convert a mock into a league team | Simulator → live draft; live → library/league | ⬜ | Build: keep a practice or mock team as a league team | F2 |
| Save and continue later | Resumable drafts; resume only when every reserved team rejoins | ⬜ | Port the resume-lobby rule | F2 |
| Settings | Teams, picks, timer, roster slots, scoring, start countdown | ✅ Teams, timer, scoring (points or 9 categories), slots | Add a roster-slot editor and point weights | F2 |
| Draft types | Snake only | Snake only | Auction and linear only if wanted | Later |

## 2. League management

| Capability | Baseball | Basketball now | Plan | Phase |
|---|---|---|---|---|
| Create and join private leagues | Invites by account name; accept and claim in one step | ✅ Invitation code | Add invites by account name; keep codes | F3 |
| Commissioner controls | Settings change with review, confirmation and history; proxy for unclaimed teams | 🟡 Commissioner starts the draft and runs the league | Port review-and-confirm settings changes and history | F3 |
| Weekly matchups | ⬜ Cumulative roto only | ➕ Head-to-head weeks and fantasy playoffs | Keep | — |
| Scoring | Points, roto categories | ✅ Points and 9-category head-to-head | Add custom point weights | F3 |
| Standings | Official from finalised periods | ✅ From finished weeks | Add tie-breaks and a "current week, not final" view | F3 |
| Lineups and bench | Lineup board, suggested lineup, start/sit scores, lock | ✅ Weekly starters, best-lineup fill | Add a suggested lineup using games this week | F1 |
| Positions and eligibility | One rule for every page | ✅ G/F/C mapped to PG/SG/SF/PF/C, G, F, UTIL | Keep one rule | — |
| Free agents and waivers | Personalised add/drop advice; moves are instant | ➕ Claims with waiver priority | Port the personalised add/drop advice; add FAAB later if wanted | F3 |
| Trade analyzer | Give/get table, verdict, legality warnings, trade ideas | ✅ Lineup-value verdict | Port legality warnings and trade ideas | F3 |
| Trade proposals | Propose, accept, decline, counter, cancel, expire; inbox; commissioner trade | 🟡 Propose, accept, decline | Port counter, expire, inbox; **build** a veto window (Baseball has none) | F3 |
| Player comparison | Comparison tool | ⬜ | Build side by side per-game and weekly outlook | F3 |
| Weekly schedule analysis | ⬜ | ➕ Games per week, projected points, best pickups | Extend to back-to-backs and the rest of the season | F1 |
| AI management advice | Plain answers on lineup, waiver and trade pages | ✅ AMI | Port the read-only "team access" checks | F3 |
| League discussion | Room with private messages, rule changes | ✅ League talk | Port private messages and rule-change workflow | F3 |
| Season-long management | Home cards, activity log | 🟡 League tabs | Add an activity log | F3 |

## 3. Security, persistence and quality (Baseball's lessons)

| Lesson (Baseball reference) | Basketball now | Plan | Phase |
|---|---|---|---|
| Commissioner authority only from the stored league, never a local copy; default deny (`BASEBALL_SHARED_LEAGUE_SECURITY_FIXES.md`, rules R-1 to R-7) | 🟡 Checks in `fantasy/league.py` | Port the 49 commissioner-authority test scenarios | F1 |
| RLS on, no policies, service role only | ✅ `db/basketball_2027.sql` | Keep | — |
| A zero-row update still "succeeds": check the rows (lesson 3) | 🟡 | Covered by the F1 concurrency port | F1 |
| A failed read is not "no data" (lesson 5) | ✅ Feeds; 🟡 leagues | Typed read results in the league store | F1 |
| Accounts must never see each other's drafts or queues (lessons 6–7) | ✅ Suite account code synced | Port the account-isolation scenarios to leagues and saved drafts | F1 |
| Clock must not expire during a slow first load (lesson 12) | ⬜ | F1 clock port | F1 |
| Match players by id first, name second (lesson 19) | ✅ Ids | Keep | — |
| Keep a green test baseline; no fixed dates in tests (lesson 21) | ✅ | Keep | — |

## 4. Basketball-specific work (not a rename)

- **Stats:** points, rebounds, assists, steals, blocks, turnovers, threes, FG% and FT% by volume, minutes.
- **Values:** 9-category z-scores against the players likely to be rostered; points from adjustable weights.
- **Positions:** PG, SG, SF, PF, C plus G, F and UTIL; the NBA lists only G/F/C, so G covers both guard spots.
- **Schedules:** NBA games per fantasy week, back-to-backs, lineup locks on Monday.
- **Projections:** per-game rates × expected games × availability; replacement level by position for scarcity.
- **Trades:** value by lineup change, category balance and games remaining.

## Progress, December 22

Done on `feature/basketball-roadmap-2027`, with tests:

- **F1:** Decision-style coach with positional scarcity and survival odds (Baseball's formula had its sign reversed;
  Basketball uses the intended direction); first-pick clock starts when that manager sees the board; accent-free
  search; best weekly lineup; Baseball's shared-league security scenarios as tests. Concurrency already matched
  Baseball's lessons (row-checked saves, chat separate from picks).
- **F2:** player cards with team-coloured initials badges and an optional credited photo source (off); draft grades;
  named saved drafts; save for later and continue (paused, same identity); chat in the draft room; roster presets.
- **F3:** trade offers expire after three days; counter-offers; optional commissioner review with veto; suggested
  add/drop moves; player comparison.

## Progress, December 22 (afternoon)

- **Lobby:** start countdown (10, 30, 60 or 120 seconds; "Start the draft" still starts at once) that begins the
  draft on every screen once; who has the room open, kept in its own record so presence never touches the draft's
  revision or delays a pick (Baseball's chat lesson, applied to presence).
- **Invitations by account name** (Baseball's `fantasy_league_invites` rules): the commissioner finds the account,
  confirms it, then sends; the invitation records the account id, so a name that later moves to someone else does
  not carry it; no self-invites, no duplicates, 14-day expiry, withdraw, accept-and-join in one step, decline seen
  only by the commissioner. Invited accounts never see the code or other managers' accounts. Codes still work.
- **Commissioner settings after the draft** (Baseball's `league_official_settings`): review the difference and its
  consequences, confirm, optional reason, settings history every manager can read. Roster slots, draft type and the
  waiver system are fixed once players are drafted; scoring is fixed once any week is final; playoff size until the
  playoffs start; waiver days and trade review always.
- **Draft continuation and recovery:** a mock draft is saved after every pick, so a reload or a lost connection
  offers it back ("Continue that draft", reopened paused); finishing replaces the saved copy; quitting removes it.
- **Mock draft to league team:** "Play a season with this team" turns a finished mock draft (live or saved) into a
  practice season: the same rosters against the computer teams, on the NBA calendar, with the full league screens.
  Computer teams set their best lineup weekly and accept a trade only when it clearly helps them. It is saved with
  the account, like saved drafts, so it works without the league database.
- **FAAB** (optional league setting; virtual dollars): blind bids, highest wins, ties by waiver priority, winner pays
  its bid; bids stay private until awarded; standings show budget left. Waiver priority stays the default.
- **Auction drafts** (optional; virtual $200 by default): rotating nominations, bids must keep $1 for every empty
  spot, a 12-second bidding clock after each bid, computer teams bid by proxy up to a fair price (each a little
  differently), absent managers are nominated for at $1 when their clock runs out. Works in the mock simulator and in
  the shared league room (same safe saves). After the draft: what each team paid against our fair price. Snake stays
  the default.
- **Player photos** (owner approval 2026-12-22): `fantasy/player_photo_index.json`, 420 of 499 current players, each
  under CC BY, CC BY-SA, CC0 or public domain with author, licence link and source page shown on the card ("cropped").
  The 26 images Commons flags for personality rights show initials until the publicity review. Never on practice
  players; images load lazily from Wikimedia, sized in advance, and any failure leaves the badge, so drafting never
  waits for a photo. Turn on with `[basketball] player_photos = "wikimedia"`.

**The skipped Fantasy test** is `test_friends_draft_and_play_a_season_together[database]`: three managers in separate
sessions create a league, join by code, draft together, start the season, talk, trade and play a matchup, against a
real PostgreSQL + PostgREST. Without that database it skips; `db/verify_on_vm.sh` builds one inside a VM job and runs
it there. The `[local]` half runs in every suite.

Still open: a shared lobby countdown for resuming a paused league draft once every team is back (Baseball's resume
rule); private messages in league talk; custom point weights in the create form (editable in settings).

## 5. Phases

- **F1, foundations (now):** Decision Score and survival odds; pick-clock and concurrency rules with Baseball's test
  scenarios; name search; suggested weekly lineup; commissioner-authority and isolation tests.
- **F2, Draft Center:** player cards and badges, draft library, conversions, save and continue later, draft chat,
  lobby countdown, post-draft analysis, roster-slot editor.
- **F3, league management:** invites by account, settings review and history, trade counter/expire/veto and legality,
  personalised waiver advice, player comparison, activity log.
- **Needs an owner decision:** player photos and their licence; a real player-statistics source; FAAB; auction drafts.

Everything runs on practice data until a licensed statistics source is approved.
