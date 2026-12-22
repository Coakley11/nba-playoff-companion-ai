# Fantasy Basketball and Fantasy Baseball: feature parity

December 22, 2026, updated after the redesign round. Compared against a read-only snapshot of Baseball Explorer
`dev` (`d044f31`, still Baseball's newest `dev` on this machine), including desktop and phone screenshots of six
Baseball pages taken from a separate copy on the test machine. Baseball was not changed. Basketball state: the
redesign work after `e431634` (Dev runs `e431634`).

## The short answer

| | How close | What is left |
|---|---|---|
| | Before the redesign | Now | What is left |
|---|---|---|---|
| **Fantasy Basketball: what it does** | 75% | **About 80%** of Baseball's fantasy capabilities, and ahead in several areas | Saved named strategies, draft "what if" editing, private messages, notifications |
| **Fantasy Basketball: how it looks** | 25% | **About 80%**: Baseball's component set is in place; 11 of the 13 priority pages are fully redesigned, 2 partly | Phone section buttons; Saved drafts and the commissioner screens are still mostly plain |
| **NBA Playoff Companion** | 80% | **About 87%**: redesigned around your team, with what each game means for it | Hosted data during the playoffs, AI writing (off until a key is approved), series history, the in-game series and title line during the playoffs |

How the look was measured: each of Baseball's eight design components counts once (now 7.5 of 8), and each of
the thirteen priority pages counts once if it uses them throughout, half if partly (now 11 + 2 × 0.5 = 12 of 13).
Both measures are above 90%; the overall figure is set lower, at about 80%, because screens outside the priority
list (Saved drafts, league creation and settings, the commissioner tools) are still mostly plain Streamlit.

How the percentages were worked out: each Baseball capability below counts once. A match counts 1, a partial
match counts 0.5 and a missing one counts 0. Features Basketball has and Baseball does not are listed separately
and do not raise the score.

Legend: ✅ matches · 🟡 partly · ⬜ missing · ➕ Basketball only.

## 1. Mock drafts (Draft Room Simulator)

| Baseball capability | Basketball | |
|---|---|---|
| Draft against computer teams | Snake or auction, 2–16 teams, pick clock, pause and resume, five computer styles | ✅ |
| Recover an unfinished draft | Autosaved after every pick; "Continue that draft" after a reload | ✅ |
| Saved draft library (name, rename, delete, active draft) | Named saved drafts with rename and delete; no "active draft" marker | 🟡 |
| Post-draft grades | Pick grades and a lineup rank | ✅ |
| Draft board (round by team) | Board, with prices in auctions | ✅ |
| Edit the board: set any pick, undo, add a round, "what if" picks | Undo only | ⬜ |
| Import a draft from a file | — | ⬜ |
| Draft Lab: full computer draft with best and worst picks and team rankings | **Strategy lab**: each strategy drafts from the same seats against the same computer teams, then plays full simulated seasons; ranked by average place, playoffs and titles. No best and worst picks list | 🟡 |
| Export picks (CSV or Excel) | — | ⬜ |
| Convert a mock into a live draft or a league | Converts into a practice season; not into a private league | 🟡 |
| ➕ Auction mock drafts with a virtual budget | Baseball offers snake only | ➕ |

**Parity: about 65%** (was 60%).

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
| Private and direct messages, chat moderation | — | ⬜ |
| Status strip: on the clock, up next, your next pick | On the clock only | 🟡 |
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
| Strategy page: settings, team needs, recommended targets, positional depth | Inside the draft only | 🟡 |
| Saved named strategies with notes | — | ⬜ |
| Queue modes: fixed order or adaptive | — | ⬜ |
| In-draft approaches (balanced, best available, value, scarcity, roster-aware) | Strategies cover similar ground; no separate approach selector | 🟡 |
| Strategy fit indicator on players | The draft coach rates each suggestion 1 to 5 stars for fit with your roster and plan | 🟡 |
| ➕ Test a strategy over whole simulated seasons | Strategy lab | ➕ |

**Parity: about 50%** (was 40%). Still the weakest functional area: saved named strategies and queue modes are
missing.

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
| Choice of deadline (none, 24 h, 48 h, 7 days) | A fixed three days | 🟡 |
| Trade ideas generator ("trade with X: why, what you gain, risk") | One-for-one ideas with each team: what you gain, what it does for them, why, and whether they would likely accept; one click to propose. In a practice season, "would accept" is exactly the computer teams' rule | ✅ |
| Two-sided verdict card design and detailed calculation | Verdict card and a two-sided trade card with each side's change, also on offers you receive | ✅ |
| Trade history and alerts | In league news; no alert | 🟡 |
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
| Remove a member before the draft | The rule exists and is tested; no commissioner button yet (Baseball can only revoke invitations) | 🟡 |
| Act for an unclaimed team during the season (lineups, waivers, trades) | Draft only | 🟡 |
| Rule-change workflow (announce, discuss, confirm) | — | ⬜ |
| Chat moderation | — | ⬜ |

**Parity: about 65%.**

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
| Notifications and alerts (trade offers, invitations) | Invitation inbox only | 🟡 |
| Command Center "recent work" cards for fantasy | — | ⬜ |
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
| Phone layouts (compact cards, pinned columns, section pills) | Compact cards and stacked tiles on phones, no sideways scrolling on any checked page; no section buttons | 🟡 |

**Parity: about 94% of the components** (was 25%).

Priority pages: home ✅, Draft Room Simulator ✅, Live Draft Room ✅ (clock banner, status strip, coach cards),
Draft Strategy 🟡 (strategy choice and lab, no separate page), player rankings and cards ✅, Team Management ✅,
Starting Lineup and Bench ✅ (lineup board), League Standings ✅, Weekly Matchups ✅ (scoreboard and category
bars), Trade Analyzer ✅, Free Agents and Waivers ✅, AI Management Assistant ✅, Practice Season 🟡 (tiles and
section head; the play-ahead panel is still a plain box).

Compared with Baseball's screenshots: Basketball now has the same structure (page head, then the answer, then
tiles, then detail) and the same feature colours. Baseball still differs in two visible ways: a row of section
buttons at the top of phone screens, and "other tools" chips that jump to related pages. Streamlit tabs, which
Basketball uses inside Fantasy, cannot be opened from a button, so those chips are not copied.

## 13. Other fantasy features

| Baseball capability | Basketball | |
|---|---|---|
| Player comparison | ✅ | ✅ |
| Rankings page | Rankings tab, points or categories | ✅ |
| Projection styles (conservative, balanced, aggressive) | One projection | ⬜ |
| Sleepers and busts against expert rankings (ADP) | No free ADP source | ⬜ |
| Watchlist | — | ⬜ |
| Exports | — | ⬜ |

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

In order of value to the two core experiences:

1. ~~Design system~~: done in this round (page heads, answer cards, tiles, ranked lists, position pills, coach and
   lineup cards, team banners and scoreboards).
2. **Draft strategy page.** Saved named strategies with notes, fixed or adaptive queues and recommended targets.
3. ~~Trade ideas~~: done. Still to add: a choice of offer deadline and trade alerts.
4. **Remaining plain screens.** Saved drafts, league creation and settings, commissioner tools.
5. **Draft room details.** Private messages, reset timer, save for later and export.
6. **Mock draft extras.** "What if" board editing, best and worst picks in the lab, exports.
7. **Commissioner.** Acting for an unclaimed team in season, and the rule-change workflow.

Item 2, with the deadline choice and alerts, would bring functional parity to about 85%.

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
| Bracket and series analysis | ✅ Every series by round, chance for the side ahead, path to the title by round |
| Momentum and comeback probabilities | ✅ Labelled estimates |
| Championship probabilities | ✅ Simulated from the bracket as it stands |
| Legacy Tracker | ✅ |
| Historical playoff comparisons | 🟡 Internal only, until the archive's data rights are settled |
| Live in the playoffs only | Set `live_season = "playoffs"` before customer launch |

Each game's effect on your team's playoff chances is read from the same simulated seasons as the playoff chances
(no extra simulation), and is shown only when it is larger than twice the simulation's margin of error, so noise
is never presented as a reason to root for someone.

Still open: how game developments change your series and title chances, said in one line during a live playoff game;
series history comparisons once the archive can be used; written AI commentary once an AI key is approved.
