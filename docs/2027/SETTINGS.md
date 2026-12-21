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

## Setting up the free BALLDONTLIE key

1. Go to https://app.balldontlie.io/signup, enter an email and a password, and press Submit. The free account asks for no payment details. Do not press "Start trial": the trial needs a card.
2. In the left sidebar choose Account (https://app.balldontlie.io/account). In the "API Key" card press Copy.
3. On this computer, open or create `.streamlit/secrets.toml` inside the project folder and add:

   ```
   [basketball]
   balldontlie_key = "paste the key here"
   ```

   Git ignores this file, and the cloud test tool does not upload ignored files.
4. Run `python scripts/check_data_supplier.py`. It makes three requests and compares the scores with NBA.com. Add `--season` to load the whole season as well, which takes about four minutes.
5. For the hosted app, add the same two lines in Streamlit Cloud under Settings, Secrets, for the Dev app only.

Never put the key in chat, in a commit or in a screenshot. If it leaks, press "Rotate key" on the same Account page, which cancels the old one.

With only this key, the app has live scores, standings, briefings, momentum and playoff series. It has no player statistics, so followed players, the Legacy Tracker and Fantasy say that the data source does not include them. During development, `player_supplier = "nba_stats"` fills that gap from NBA.com, which must not be used in a public release.

## Checking AI writing

Add `ai = "on"` and `ai_key = "..."` to the same block and run `python scripts/check_ai_writing.py`. It makes at most four short requests and prints what fans would see.

## Admin accounts

Admin belongs to the owner's own signed-in accounts, as in Command Center. For an exact list, set `admin_emails` under `[suite_activity]`, for example `admin_emails = "you@example.com, other@example.com"`. This is recommended on every hosted app.

## Trying it with recorded data

```
HOOPS_DATA_SUPPLIER=recorded HOOPS_LEAGUE_STORE=local HOOPS_LEAGUE_DEV_USERS=on streamlit run streamlit_app.py
```

## AI writing

Answers use only the facts already on the page. An answer containing a number, or a name of two or more words, that is not in those facts is discarded. This does not catch every possible mistake, such as a wrong comparison between two correct numbers. It has been tested with stand-in answers only, not with a real model.
