# Basketball Companion: development completion report

December 22, 2026. Covers the two core experiences only: **Fantasy Basketball** (regular season) and the **NBA
Playoff Companion** (postseason). Feature-by-feature comparison with Baseball Explorer: `FEATURE_PARITY.md`.
Baseball Explorer was used as a read-only reference and was not changed.

Verification: every item marked ✅ below is covered by automated tests (unit and page tests) and, where it has a
screen, by browser checks at desktop (1280 px) and phone (390 px) width on the test machine. The final numbers for
the candidate are in the candidate's release note to the owner.

## 1. Completed and verified

### Fantasy Basketball: the whole season

| Step | What works | Verified by |
|---|---|---|
| Create a league | Name, size, scoring (nine categories or points with your own point values), roster, pick clock, snake or auction, waivers or FAAB, commissioner trade review | page tests, database checks |
| Invite and join | Invitation code, or invitation by account name with accept or decline | page tests (local and database) |
| Before the draft | Lobby with who has joined, commissioner tools (remove a member, hand over), settings with history | unit and page tests |
| Live draft | Countdown, pick clock that starts when the manager is there, pause and resume (only when everyone is back), app drafts for an absent team, draft chat with private messages, status strip, coach with fit stars and reasons, queue (fixed or adaptive) and automatic-pick choice | unit tests, two-person browser checks |
| Draft sync | The other manager's screen shows a pick in about 1 to 2 seconds on desktop and phone | two-browser speed checks, phone A/B against Dev |
| Taps during the draft | Menus and buttons are redrawn only when the room changes; the clock refreshes on its own every second | phone menu check |
| Season | Weekly head-to-head matchups, lineups with a lineup board and best-lineup button, free agents with best-move cards, waivers and FAAB, trades with ideas, deadlines, alerts, counters and commissioner review, standings with clinched and eliminated teams, playoffs and a champion | unit tests, page tests, browser checks |
| Mock drafts | Snake and auction against computer teams that draft in different ways, recovery after a reload, saved draft library with names, export and an active draft | page tests, browser checks |
| Draft strategy | Saved named strategies, the one used in your next mock draft, strategies in mock drafts, league rooms and auctions | unit and page tests |
| Strategy lab | Repeated simulated seasons for any strategies, both scoring formats, snake and auction, average place with a margin of error, playoff and title rates, roster construction, explanations, number of simulated seasons shown | unit and page tests, browser checks |
| Practice season | A full season against computer teams that set lineups, pick up free agents, offer and answer trades; play ahead week by week or to a champion; real and simulated weeks kept apart and labelled | page tests, browser checks |
| AMI | Draft, weak categories, comparisons, pickups, trades and strategy questions, from your own leagues, drafts and lab runs | unit and page tests |
| Accounts | Drafts, practice season, strategies, preferences and the active draft stay with the account and never pass to the next account on the same browser | account isolation test |

### NBA Playoff Companion: a fan's playoff run

| Step | What works | Verified by |
|---|---|---|
| Pick your team | Saved with the account; every page then follows it | page tests |
| My Team Today | Banner in the team's colours, the latest result or tonight's game, what the game means (series and title chances after a win and a loss), keys to victory, legacy watch | page tests, playoff journey test |
| Live Game Center | Scoreboard with a win-chance bar, game at a glance (lead changes, biggest leads, runs), game feed, chance chart, what the game means, Ask your companion | page tests, browser checks with a recorded live game |
| Rooting and bracket | Series cards by round, championship chances ranked, rooting guide (your title chance under each result elsewhere) | unit tests, playoff journey test |
| Legacy Tracker | Franchise ranks, the next player to pass, all-time leaders, franchise history | page tests |
| Estimates | Every chance is labelled as our estimate; nothing says 100% or 0% before it happens; game effects are shown only when larger than twice the simulation's margin of error | unit tests |

The playoff journey test follows a Knicks fan through the recorded 2026 playoffs, round by round, on the real
pages. Regular-season games are used for live development only.

### Command Center

Milestones are reported through the existing activity path, once each, with safe fields only (counts, formats,
public team names): strategy saved, strategy lab run, mock draft started, continued and completed, live draft
joined and completed, league created and joined, lineup set (once a week), trade analyzed, offered and accepted,
AMI question (never the question itself), practice season started and completed, My Team Today, Live Game Center
game followed, rooting guide checked. Never sent: strategy contents or notes, messages, questions, league names,
other accounts. Verified by tests that capture what is sent.

## 2. Remaining development (code only)

| Item | Size |
|---|---|
| Draft "what if" board editing and best and worst picks in the lab | medium |
| Commissioner rule-change workflow (announce, discuss, confirm) | medium |
| Commissioner acting for an absent team on waivers and trades (lineups are done) | small |
| League settings history and league talk use plain lists, not the card style | small |

## 3. External dependencies (decisions, not code)

| Dependency | Needed for | State |
|---|---|---|
| Hosted database | Private leagues with friends on the hosted app | Tables prepared and unapplied; existing Supabase projects untouched |
| Statistics source on the hosted app | Real player statistics in Fantasy (practice players are used until then) | Free plan has no player statistics; no subscription bought |
| AI key | Written commentary and AI answers (everything else works without it) | Off |
| Photos setting | Wikimedia player photos with credits on the hosted app | Off; invented players always use initials |
| Archive data rights | Historical playoff comparisons for customers | Internal only |

## 4. Commercial release requirements

1. Set `live_season = "playoffs"`, so live Companion pages open only for the postseason.
2. Decide the dependencies above; private leagues need the hosted database.
3. Legal review of team names and colours, player photos and the publicity question already raised.
4. Terms of use and privacy text covering accounts, league messages and Command Center reporting.
5. A load test of the hosted app as for a busy playoff night, before customers arrive.

## 5. Outstanding manual acceptance tests (owner)

1. Create a league on Dev, invite a second account, draft live on a phone and a computer, and play a week.
2. In the draft room on a phone, open the strategy menu and the queue while picks are being made.
3. Send a trade with a one-day deadline and confirm the other manager's alert, then let it expire.
4. Send a private message in the draft chat and confirm the commissioner cannot see it.
5. Save two strategies, compare them in the strategy lab, and draft with the winner.
6. Play a practice season to a champion and check the Command Center shows the milestones.
7. Follow your team on My Team Today and in the Live Game Center during a regular-season game.
8. Check every page on your own phone for readability and navigation.
