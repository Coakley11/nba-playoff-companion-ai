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

## Known limits

- No injuries, trades or schedule strength beyond the teams' margins.
- Tie-breaks are random, so close seeding races can be off by a place.
- Untested on seasons before 2025-26.
