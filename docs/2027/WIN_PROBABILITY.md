# Win-probability model

Code: `hoops_core/win_probability.py`. Shown to users as "Daniel AI estimate". It is our own model, not a provider's or a bookmaker's.

## Method

- Team strength is average point margin this season, pulled toward zero early on: `sum(margins) / (games + 10)`.
- Expected margin is home strength minus away strength, plus 2.0 points for home court (0 at neutral sites).
- The rest of the game is treated as normal around that expectation, with a spread of 14.5 points over 48 minutes that shrinks with the square root of the time left.

It does not know about injuries, rest, lineups, possession or fouls.

## Evidence (Brier score, lower is better)

Before tip-off, tested on the 2019-20 to 2022-23 regular seasons in `game.csv` after tuning on 2012-13 to 2018-19: about **0.226**, against 0.247 for always quoting the average home win rate.

During games, on 325 regular-season games from 2026-27 (13 dates could not be fetched):

| After | New model | Previous formula | Constant baseline |
|---|---|---|---|
| Tip-off | 0.222 | 0.250 | 0.250 |
| Q1 | 0.211 | 0.230 | 0.250 |
| Q2 | 0.168 | 0.182 | 0.250 |
| Q3 | 0.121 | 0.128 | 0.250 |

The previous formula ignored the clock. Up 5 at home with 10 seconds left, it said 75%.

## Known limits

- Slightly overconfident: estimates of 90% or more averaged 97% and came true 94% of the time.
- The spread was raised from 13.7 to 14.5 to match the scoring spread in this same 2026-27 sample, so the in-game table is not a fully independent test. The 13.7 version also beat the previous formula at every checkpoint.
- With under 12 seconds left the model keeps the spread of a 12-second game, so a one-shot lead is not called certain. That floor is a judgement, not a fitted value.
- The last two minutes have not been tested against play-by-play. Do that before relying on late-game numbers in the playoffs.
