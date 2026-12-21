# NBA data suppliers

Checked December 20, 2026. Nothing has been bought and no account has been opened.

## Options

| Supplier | Cost | What it gives | Commercial use |
|---|---|---|---|
| **BALLDONTLIE free** | $0, needs a free key | All games with live scores, clock and quarter scores. 5 requests a minute | Its terms allow any lawful use, including resale, of data in your plan. It cannot grant rights on behalf of the NBA |
| BALLDONTLIE ALL-STAR | $9.99 a month | Adds player game statistics and injuries. 60 requests a minute | Same |
| BALLDONTLIE GOAT | $39.99 a month | Adds live box scores, play-by-play, standings, season averages. 600 a minute | Same |
| Goalserve | $250 a month or $1,500 a year | NBA and NCAA live data | Not confirmed |
| MySportsFeeds | From $29 a month without live data; free or cheaper for personal use | Box scores and play-by-play cost extra. Says fees may be waived for a developer's first year, if available | Commercial plans exist |
| SportsDataIO | By quote. 30-day trial with scrambled data | Everything | Licensed for display in your product |
| Sportradar | By quote. 30-day trial, 1,000 requests | Official-grade feeds. Its Acceleradar programme gives startups recommended by an accelerator up to a year free | Trial is for testing only |
| API-Sports | Free plan of 100 requests a day; paid from 15 a month (currency not shown) | Not verified: its site refused our check | Not verified |
| NBA.com statistics | $0 | Everything except live box scores | **No.** See below |

NBA.com's terms limit its materials to personal, non-commercial use. A section on statistics appears to bar fantasy games and live products; we read that section only in summary, so read the original before relying on it. The site also did not answer from our Google Cloud machine.

This is a reading of public pages, not legal advice. Get advice before charging money, whichever supplier is used.

## Recommendation

1. **Now, $0:** open a free BALLDONTLIE key. That covers live scores, standings, win estimates, momentum, comeback context, playoff series and offseason reviews.
2. **When fantasy opens:** weekly scoring needs player game statistics. ALL-STAR at $9.99 a month is the cheapest confirmed source. Franchise history needs GOAT or another source.
3. **Worth asking, $0:** the MySportsFeeds first-year waiver and Acceleradar.

## How the app uses a supplier

`hoops_core/suppliers/` has one class per supplier. All return the same shapes, so pages do not change when the supplier does. What a supplier lacks is left out of the page or explained; it is never filled in.

| Supplier | State |
|---|---|
| `nba_stats` | Working. Development only |
| `balldontlie` | Written from its documentation and tested with sample data. **Not yet run against the real service**, which needs a key |
| `recorded` | Real NBA.com data from the evening of December 20, 2026. Every page says it is recorded |

Standings worked out from results matched the official win-loss record of all 30 teams for 2025-26. Tied teams can be in a different order.

Sources: [BALLDONTLIE NBA](https://nba.balldontlie.io/), [BALLDONTLIE terms](https://www.balldontlie.io/terms.html), [Goalserve](https://www.goalserve.com/sport-data-feeds/nba-api/prices), [MySportsFeeds](https://www.mysportsfeeds.com/feed-pricing/), [SportsDataIO](https://sportsdata.io/pricing), [Sportradar](https://developer.sportradar.com/), [Acceleradar](https://thefsga.org/sportradar-introduces-acceleradar), [API-Sports](https://api-sports.io/sports/nba), [NBA terms](https://www.nba.com/termsofuse).
