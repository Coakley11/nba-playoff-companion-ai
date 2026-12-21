# Settings

Set in the environment as `HOOPS_<NAME>`, or in Streamlit secrets under `[basketball]` in lower case. With nothing set, the app uses NBA.com, AI is off and leagues are closed.

| Name | Values | Meaning |
|---|---|---|
| `DATA_SUPPLIER` | `nba_stats`, `balldontlie`, `recorded` | Source of games. BALLDONTLIE is chosen automatically when its key is set |
| `PLAYER_SUPPLIER` | as above, or `none` | Source of player statistics, if different |
| `BALLDONTLIE_KEY` | key | Free from balldontlie.io |
| `AI` | `on`, `off` (default) | AI writing. Also needs a key, so finding the Suite's key never starts spending |
| `AI_KEY`, `AI_MODEL`, `AI_URL` | | Defaults: the Suite's OpenAI key, `gpt-4o-mini`, OpenAI |
| `AI_DAILY_LIMIT`, `AI_VISITOR_LIMIT` | numbers, 50 and 10 | Most AI answers a day for the app, and per visit |
| `LEAGUE_STORE` | `off` (default), `local`, `database` | Where leagues are saved. `local` is for development on one machine |
| `LEAGUE_DB_URL`, `LEAGUE_DB_KEY` | | REST address (ending `/rest/v1` on Supabase) and service key of the basketball database |
| `LEAGUE_DB_SHARED` | `approved` | Required before leagues may use the Suite's own project |
| `LEAGUE_DEV_USERS` | `on` | Local only: `?dev_user=name` lets one person test several managers |

## Trying it with recorded data

```
HOOPS_DATA_SUPPLIER=recorded HOOPS_LEAGUE_STORE=local HOOPS_LEAGUE_DEV_USERS=on streamlit run streamlit_app.py
```

## AI writing

Answers use only the facts already on the page. An answer containing a number, or a name of two or more words, that is not in those facts is discarded. This does not catch every possible mistake, such as a wrong comparison between two correct numbers. It has been tested with stand-in answers only, not with a real model.
