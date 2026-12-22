# Playoff chances

Code: `hoops_core/playoff_odds.py`. Shown as "Daniel AI estimate" on Standings and My Team Today. Our own estimate.

## Method

- 4,000 simulations of the rest of the regular season, the play-in (7 hosts 8, 9 hosts 10, then the 7-8 loser hosts
  the 9-10 winner) and four best-of-seven rounds. The team with more wins has home court.
- Each game uses the in-game model before tip-off (see [WIN_PROBABILITY.md](WIN_PROBABILITY.md)): average margin
  pulled toward zero, plus 2 points for home court.
- Each simulated season also draws each team's true strength around its rating, with less spread as games are played.
- Ties in the standings are broken at random. The NBA uses head-to-head and division records first.
- Takes about one second, once per copy of the schedule (every 30 minutes on the free data plan), shared by all visitors.

## Back-test on 2025-26

`python scripts/backtest_playoff_odds.py` simulates from three dates using only games played by then. Brier score,
lower is better. "Standing" means treating the table on that date as final.

| From | Top six: simulation | Top six: standing | Made playoffs: simulation | Made playoffs: standing |
|---|---|---|---|---|
| December 21 | 0.086 | 0.133 | 0.080 | 0.133 |
| February 1 | 0.083 | 0.067 | 0.094 | 0.133 |
| March 15 | 0.066 | 0.067 | 0.087 | 0.133 |

The simulation was clearly better for making the playoffs at every date, and for the top six in December. From
February the table alone was as good or better for the top six. One season is a small sample.

The champion, the Knicks, was given 6% to 9% at those dates. The Thunder led every time (38% to 51%).

## Back-test on 16 seasons, 2004-05 to 2022-23

`python scripts/backtest_playoff_odds_history.py` uses `game.csv` (no requests). Seasons 2005-06 (no playoff games in
the file), 2012-13 (missing) and 2019-20 (cut short) are left out. Before 2020-21 the top eight went straight through,
so those seasons are simulated without a play-in. Each season is simulated from four dates with only the games
played by then: 480 team-seasons per date.

| From | Brier score, made the playoffs |
|---|---|
| A quarter of the games played | 0.134 |
| Half | 0.100 |
| Three quarters | 0.058 |
| One week left | 0.029 |

Calibration, all dates together (1,920 predictions):

| We said | Teams | Average we said | Share that made it |
|---|---|---|---|
| under 5% | 499 | 0.6% | 1.2% |
| 5% to 25% | 188 | 14.4% | 16.0% |
| 25% to 50% | 204 | 36.8% | 35.8% |
| 50% to 75% | 202 | 63.6% | 62.4% |
| 75% to 95% | 237 | 86.3% | 87.3% |
| over 95% | 590 | 99.3% | 98.6% |

Every band is within two points of what happened. At the extremes the model is slightly too sure: of 590 teams
given over 95%, 8 missed (1.4%, against 0.7% expected), and of 499 given under 5%, 6 made it.

### Teams still in doubt a week before the end

Teams given between 5% and 95% with a week left: 2, 5, 4, 1, 2, 0, 6, 5, 6, 5, 7, 4 and 4 in the seasons without a
play-in; 9, 8 and 11 in the three play-in seasons (standard deviation over all 16: 2.9). The play-in leaves four
teams in each conference uncertain until it is played, so more teams are in doubt than before 2020-21.

The test `test_a_late_season_leader_is_near_certain_but_not_called_certain` expects 5 to 14 such teams for 2025-26:
the play-in seasons' range (8 to 11) widened by about one standard deviation each way. 2025-26 has 9. Fewer than 5
would suggest the model had become overconfident, and more than 14 that it no longer learns from the standings.
Three play-in seasons is a small sample; the range should be recomputed as seasons are added.

## Known limits

- No injuries, trades or schedule strength beyond the teams' margins.
- Tie-breaks are random, so close seeding races can be off by a place.
- Seasons from 2023-24 to 2025-26 are not in `game.csv`; only 2025-26 is tested, from recorded data.
