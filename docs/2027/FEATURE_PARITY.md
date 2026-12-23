# Fantasy Basketball and Fantasy Baseball: feature parity

December 22, 2026, updated after the redesign round. Compared against a read-only snapshot of Baseball Explorer
`dev` (`d044f31`, still Baseball's newest `dev` on this machine), including desktop and phone screenshots of six
Baseball pages taken from a separate copy on the test machine. Baseball was not changed. Basketball state: the
redesign work after `e431634` (Dev runs `e431634`).

## The short answer

| | Before the redesign | `dbdfde5` (on Dev) | Now | What is left |
|---|---|---|---|---|
| **Fantasy Basketball: what it does** | 75% | 84% | **About 90%** of Baseball's fantasy capabilities, and ahead in several areas | Draft "what if" editing, the commissioner's rule-change workflow |
| **Fantasy Basketball: how it looks** | 25% | 90% | **About 92%**: every Baseball component in place; all 13 priority pages redesigned | League settings history and the league talk page are still plain lists |
| **NBA Playoff Companion** | 80% | 92% | **About 94%**: built around your team, including what each playoff game means for your series and title chances | Needs outside decisions: hosted data during the playoffs, AI writing, the archive's data rights |

**Development complete versus deployment dependencies.** Everything above marked ✅ is built and tested. What
remains for customers is mostly not code: a hosted database for private leagues, a statistics source for real
player data on the hosted app, an AI key for written commentary, the photos setting, the archive's data rights, and
setting `live_season = "playoffs"` before launch (see "What needs outside decisions").

How the look was measured: each of Baseball's nine design components counts once (now 9 of 9), and each of the
thirteen priority pages counts once if it uses them throughout, half if partly (now 13 of 13). The
overall figure is set a little lower because a few secondary screens are still plain.

How the percentages were worked out: each Baseball capability below counts once. A match counts 1, a partial
match counts 0.5 and a missing one counts 0. Features Basketball has and Baseball does not are listed separately
and do not raise the score.

Legend: ✅ matches · 🟡 partly · ⬜ missing · ➕ Basketball only.

## 1. Mock drafts (Draft Room Simulator)

| Baseball capability | Basketball | |
|---|---|---|
| Draft against computer teams | Snake or auction, 2–16 teams, pick clock, pause and resume, five computer styles | ✅ |
| Recover an unfinished draft | Autosaved after every pick; "Continue that draft" after a reload | ✅ |
| Saved draft library (name, rename, delete, active draft) | Named saved drafts with rename and delete, an overview, and an active draft that Ask AMI answers about | ✅ |
| Post-draft grades | Pick grades and a lineup rank | ✅ |
| Draft board (round by team) | Board, with prices in auctions | ✅ |
| Edit the board: set any pick, undo, add a round, "what if" picks | Undo only | ⬜ |
| Import a draft from a file | — | ⬜ |
| Draft Lab: full computer draft with best and worst picks and team rankings | **Strategy lab**: each strategy drafts from the same seats against the same computer teams, then plays full simulated seasons; ranked by average place, playoffs and titles. No best and worst picks list | 🟡 |
| Export picks (CSV or Excel) | CSV download of every pick (and price in auctions) | ✅ |
| Convert a mock into a live draft or a league | Converts into a practice season; not into a private league | 🟡 |
| ➕ Auction mock drafts with a virtual budget | Baseball offers snake only | ➕ |

**Parity: about 80%** (was 60%).

## 2. Live multiplayer Draft Room

| Baseball capability | Basketball | |
|---|---|---|
| Create, join by code, claim a team | Codes, plus invitations by account name | ✅ |
| Lobby with who has joined | Lobby with who has the room open, kept in a separate record that never touches the draft | ✅ |
| Start countdown (cancelable, refresh-safe) | 10, 30, 60 or 120 seconds, or start now | ✅ |
| Pick clock starts at first view; one auto-pick per expiry | Same rules | ✅ |
| Pause and resume | ✅, and resume waits until every manager is back (Baseball's rule) | ✅ |
| Commissioner drafts for an absent team | "Let the app draft for this team" | ✅ |
| Draft chat | Draft chat in the room | ✅ |
| Private and direct messages, chat moderation | Private messages to one manager (only the two see them); the commissioner can delete league talk but not private messages | ✅ |
| Status strip: on the clock, up next, your next pick | On the clock, up next and your next pick, under the clock | ✅ |
| Auto-pick now, reset timer, save and continue later | Take back last pick; no reset timer or save for later in league rooms | 🟡 |
| Completion panel: save, analyze, export, open the league | The league opens by itself; no export | 🟡 |
| ➕ Auction drafts, nominations and proxy bidding | Baseball offers snake only | ➕ |

**Parity: about 80%.** Synchronization: the other manager's screen shows a pick in a median 1.5–2.0 seconds,
slowest 2.8 seconds, on desktop and phone.

## 3. Draft strategy

| Baseball capability | Basketball | |
|---|---|---|
| Strategy chosen per draft, kept private | Five strategies, private to each manager | ✅ |
| Player queue | Queue in mock and league drafts | ✅ |
| Strategy page: settings, team needs, recommended targets, positional depth | **Draft strategy** section: your strategies, the one used in your next mock draft, an editor and the strategy lab; team needs and targets stay in the draft coach | ✅ |
| Saved named strategies with notes | Your own strategies (categories to chase and give up, favoured positions, strictness, durability, notes), kept with the account, used in mock drafts, league rooms, auctions and the lab | ✅ |
| Queue modes: fixed order or adaptive | Fixed or adaptive queue, plus what the app takes with nothing queued (coach's pick or best on the board) | ✅ |
| In-draft approaches (balanced, best available, value, scarcity, roster-aware) | Strategies cover similar ground; no separate approach selector | 🟡 |
| Strategy fit indicator on players | The draft coach rates each suggestion 1 to 5 stars for fit with your roster and plan | 🟡 |
| ➕ Test a strategy over whole simulated seasons | Strategy lab | ➕ |

| ➕ Strategy lab: compare strategies over repeated simulated seasons, in both scoring formats and in snake and auction drafts, with roster construction, margins of error and explanations | | ➕ |

**Parity: about 90%** (was 40%).

## 4. Draft recommendations and AI help in the draft

| Baseball capability | Basketball | |
|---|---|---|
| Decision Score (value, rank, need, scarcity, trend) | Ported with basketball inputs | ✅ |
| Survival odds ("likely there at your next pick") | Ported; Baseball's formula has its sign reversed, and Basketball uses the intended direction | ✅ |
| "Why this pick" reasons | Coach reasons | ✅ |
| Ask the coach ("center now or wait?") | AMI coach, read-only | ✅ |
| Recommendation cards: photo, stat chips, score, badges, confidence stars | Cards with photo or initials and per-game stats; no smart badges or confidence label | 🟡 |
| Rankings tabs: best available, positional fits, value and sleepers | One ranked list with search and position filter | 🟡 |
| Category outlook bars and a scarcity heat grid | — | ⬜ |

**Parity: about 70%.**

## 5. Team management

| Baseball capability | Basketball | |
|---|---|---|
| Lineup with eligibility rules | Weekly starters, automatic fill from the bench, PG/SG/SF/PF/C/G/F/UTIL | ✅ |
| Suggested lineup | "Use my best lineup", from the games each team plays that week | ✅ |
| Lineup lock | Locks on Monday | ✅ |
| Visual lineup board (drag and drop, slot circles, photos) | A multiselect and a table | ⬜ |
| Start/sit advice with a diagnosis | Projected games and points per player; no diagnosis | 🟡 |
| Injuries and an injured-list slot | Neither app has them | — |
| ➕ Games this week per player, and projected points | Baseball does not have this | ➕ |

**Parity: about 70%.**

## 6. Standings and matchups

| Baseball capability | Basketball | |
|---|---|---|
| Official standings from finished periods | From finished weeks | ✅ |
| Home summary: your place, the gap, this week | Record, place and this week's opponent | ✅ |
| Week-by-week results browser | Scores by week; your schedule with results | ✅ |
| Activity log | League news | ✅ |
| "How rosters would rank now" provisional view | Provisional score in this week's matchup | 🟡 |
| Insight chips ("strength", "closest gain") and medal rank badges | — | ⬜ |
| ➕ Head-to-head weeks, a fantasy playoff bracket and a champion | Baseball has cumulative standings only | ➕ |
| ➕ Points leagues get standings | Baseball has no official table for points leagues | ➕ |

**Parity: about 80%, with Basketball ahead on game format.**

## 7. Trade Analyzer and trades

| Baseball capability | Basketball | |
|---|---|---|
| Give and get builder with a verdict | Lineup-value verdict for both sides; category changes in category leagues | ✅ |
| Legality check | Refuses a trade that leaves a roster unable to fill its slots (Baseball only warns) | ✅ |
| Propose, accept, decline, counter, cancel, expire | Propose, accept, decline, counter, cancel; offers expire after three days | ✅ |
| Choice of deadline (none, 24 h, 48 h, 7 days) | 1, 2, 3 or 7 days per offer, and the time left shown on each offer | ✅ |
| Trade ideas generator ("trade with X: why, what you gain, risk") | One-for-one ideas with each team: what you gain, what it does for them, why, and whether they would likely accept; one click to propose. In a practice season, "would accept" is exactly the computer teams' rule | ✅ |
| Two-sided verdict card design and detailed calculation | Verdict card and a two-sided trade card with each side's change, also on offers you receive | ✅ |
| Trade history and alerts | League news, plus an alert at the top of the league and a pop-up for each new offer; the commissioner is alerted to trades waiting for review | ✅ |
| ➕ Commissioner review with a veto window | Baseball has no veto | ➕ |
| ➕ Computer teams answer trade offers on their merits | Practice season | ➕ |
| ➕ Computer teams offer you trades | At most one a week, only when it clearly helps them and costs you little | ➕ |

**Parity: about 85%** (was 65%).

## 8. Free agents and waivers

| Baseball capability | Basketball | |
|---|---|---|
| Add and drop with roster checks | ✅ | ✅ |
| Personalised add-and-drop advice | Suggested moves against your weakest player, plus best pickups by games this week | ✅ |
| Compare a free agent with your weakest starter | Player comparison | ✅ |
| Advice cards ("why this helps"), review and confirm step | A table and buttons | 🟡 |
| ➕ Waiver claims and priority | Baseball's moves are instant | ➕ |
| ➕ FAAB with virtual budgets | Baseball has none | ➕ |

**Parity: about 90%, with Basketball ahead.**

## 9. Commissioner controls

| Baseball capability | Basketball | |
|---|---|---|
| Settings changes: review, confirm, history; locked once results exist | Same, with safe-after-draft rules | ✅ |
| Invitations by account name, revoke, accept or decline | ✅ | ✅ |
| Draft-room powers (countdown, pause, close) | ✅ | ✅ |
| Remove a member before the draft | Commissioner tools: remove, or make commissioner (Baseball can only revoke invitations) | ✅ |
| Act for an unclaimed team during the season (lineups, waivers, trades) | Sets an absent manager's best lineup; waivers and trades stay with the manager | 🟡 |
| Rule-change workflow (announce, discuss, confirm) | — | ⬜ |
| Chat moderation | The commissioner can delete league talk (never private messages) | ✅ |

**Parity: about 70%** (was 65%).

## 10. AI management help outside the draft

| Baseball capability | Basketball | |
|---|---|---|
| Ask about lineups, waivers, trades and standings with your own data | AMI answers from league data, read-only | ✅ |
| Team-access checks (an answer only about teams you may see) | Answers use only your league; Baseball's checks are not yet ported as tests | 🟡 |
| Follow-up questions | — | ⬜ |
| Advice inline on each page | Some (suggested moves, best lineup) | 🟡 |
| Written AI analysis | Both depend on an AI key; Basketball's is off until you approve one | — |

**Parity: about 50%.**

## 11. Season-long management

| Baseball capability | Basketball | |
|---|---|---|
| Season calendar | Automatic, from the NBA calendar; estimated dates are labelled | ✅ |
| League discussion | League talk | ✅ |
| Saved with the account | ✅ | ✅ |
| Notifications and alerts (trade offers, invitations) | Invitation inbox, trade offer and review alerts | ✅ |
| Command Center "recent work" cards for fantasy | Milestones for drafts, strategies, the lab, leagues, lineups, trades, AMI and the practice season, reported once each with safe fields only | ✅ |
| ➕ Practice season against computer teams, played to a champion | Baseball has nothing like it | ➕ |
| ➕ Playoff race: clinched and eliminated teams marked in the standings | | ➕ |

**Parity: about 75%.**

## 12. Interface design (the main gap)

| Baseball component | Basketball | |
|---|---|---|
| Page head with a feature colour, icon tile and one-line subtitle, plus a Quick guide | On every Fantasy and Companion page | ✅ |
| Answer card ("You're 3rd of 10, 4 points back") at the top of each page | Home, league summary, matchup, My team, free agents, trades, strategy lab, AMI, Live Game Center | ✅ |
| Metric tiles, chips, key-value grids | Tiles on the home page, league, free agents, practice season and standings; chips in team banners | ✅ |
| Ranked list with medal badges and your row highlighted | League standings, strategy lab, rooting picks | ✅ |
| Position colours and pills | Draft coach cards, rankings cards and the lineup board | ✅ |
| Player cards with photo or initials | Team-coloured initials badges and credited photos, now with rank, fit stars and reasons | ✅ |
| Feature colours (Draft amber, My League green, AMI purple) | Same families and colours | ✅ |
| Phone layouts (compact cards, pinned columns, section pills) | Compact cards and stacked tiles on phones; section buttons on phones for the Companion pages and a way back from Fantasy; Fantasy's sections are pill buttons on every screen | ✅ |
| "Other tools" chips that jump to related pages | Shortcut buttons on the home page, the simulator, Draft strategy, rankings, saved drafts and after a practice season starts | ✅ |

**Parity: all 9 components** (was 25%).

Priority pages: home ✅, Draft Room Simulator ✅, Live Draft Room ✅ (clock banner, status strip, coach cards),
Draft Strategy ✅ (its own section: strategies, editor, lab), player rankings and cards ✅, Team Management ✅,
Starting Lineup and Bench ✅ (lineup board), League Standings ✅, Weekly Matchups ✅ (scoreboard and category
bars), Trade Analyzer ✅, Free Agents and Waivers ✅, AI Management Assistant ✅, Practice Season ✅ (tiles keeping real and
simulated weeks apart, a play-ahead panel and the league screens).

Compared with Baseball's screenshots: Basketball now has the same structure (page head, then the answer, then
tiles, then detail), the same feature colours, section buttons on phones and shortcut chips. Fantasy's sections
moved from Streamlit tabs to pill buttons: tabs cannot be opened from a button, and they drew every section on each
refresh. League creation, the lobby, the commissioner tools and saved drafts now use the same pieces.

## 13. Other fantasy features

| Baseball capability | Basketball | |
|---|---|---|
| Player comparison | ✅ | ✅ |
| Rankings page | Rankings tab, points or categories | ✅ |
| Projection styles (conservative, balanced, aggressive) | One projection | ⬜ |
| Sleepers and busts against expert rankings (ADP) | No free ADP source | ⬜ |
| Watchlist | — | ⬜ |
| Exports | Draft picks as CSV | 🟡 |

**Parity: about 35%.**

## What Basketball has that Baseball does not

- Head-to-head weekly matchups, fantasy playoffs and a champion.
- Auction drafts, in mock drafts and in leagues.
- Waiver claims, priority and FAAB.
- Commissioner trade review with a veto.
- Practice season: your mock-draft team against computer teams that set lineups, pick up free agents and answer
  trades. Played on the real calendar, or played ahead with simulated weeks, all the way to a champion.
- Games-this-week planning for lineups and pickups.

## Plan to close the gaps

Done since the redesign began: the design system, trade ideas, saved named strategies and the Draft strategy
section, the expanded strategy lab, the saved draft library with export, league creation, the lobby and
commissioner tools, section buttons on phones and shortcut chips.

Still to do, in order of value:

1. **Mock draft extras:** "what if" board editing and best and worst picks in the lab.
2. **Commissioner:** the rule-change workflow (announce, discuss, confirm) and acting for an absent team on
   waivers and trades.

## What needs outside decisions (not code)

| Feature | Needs |
|---|---|
| Private leagues for friends on the hosted app | A hosted database (the tables are prepared and not applied; existing Supabase projects are untouched) |
| Real player statistics on the free plan | A licensed or free statistics source; practice players are used until then |
| Written AI commentary and AI answers | An approved AI key; everything else works without it |
| Player photos on the hosted app | The photos setting; only Wikimedia photos with credits, never for invented players |
| Historical playoff comparisons for customers | The archive's data rights |

## NBA Playoff Companion (product vision check)

| Part of the vision | State |
|---|---|
| Favourite-team choice | ✅ Saved with the account |
| Live Game Center | ✅ Live score, win estimate with a chart, momentum, quarter scores, box score, refreshes by itself |
| Ask Your Companion | ✅ Quick and typed questions answered from the page's data; AI writing off until approved |
| Favourite-team analysis and commentary | ✅ Briefing, keys to victory, standout players, comeback odds when behind |
| Rooting guide | ✅ Next likely opponent, plus a ranked guide: your title chance under each result elsewhere. In the regular season, "Today's other games that matter": who to root for and by how much |
| Your team at the centre | ✅ A banner in your team's colours on My Team Today (record, seed, playoff chance), your row highlighted on scoreboards, "What this game means for your team" in the Live Game Center |
| Bracket and series analysis | ✅ Series cards by round in the teams' colours, your series outlined, chance for the side ahead, path to the title by round |
| What a playoff game means | ✅ Before and during your team's game: series score, series chance and title chance after a win and after a loss (same random numbers in both cases) |
| Game at a glance | ✅ Lead changes, each side's biggest lead and a run in progress, coloured for your side |
| Momentum and comeback probabilities | ✅ Labelled estimates |
| Championship probabilities | ✅ Ranked list of title chances with your team highlighted, simulated from the bracket as it stands |
| Legacy Tracker | ✅ Rank, total, share of the record and the next player to pass as tiles; all-time leaders as a ranked list |
| Phone navigation | ✅ Section buttons at the top of every Companion page on phones |
| Historical playoff comparisons | 🟡 Internal only, until the archive's data rights are settled |
| Live in the playoffs only | Set `live_season = "playoffs"` before customer launch |

Each game's effect on your team's playoff chances is read from the same simulated seasons as the playoff chances
(no extra simulation), and is shown only when it is larger than twice the simulation's margin of error, so noise
is never presented as a reason to root for someone.

Still open (all need outside decisions): series history comparisons once the archive can be used; written AI
commentary once an AI key is approved; hosted live data during the playoffs. Playoff screens are tested with the
recorded 2025-26 playoffs; regular-season games are used for live development only.
