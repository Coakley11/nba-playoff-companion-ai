# The historical archive (`game.csv`)

Checked December 21, 2026. This is a reading of public pages, not legal advice.

## What it is

- **Source:** "NBA Database" by Wyatt Walsh on Kaggle, https://www.kaggle.com/datasets/wyattowalsh/basketball
  (download needs a free Kaggle account). Our `game.csv` matches its `csv/game.csv` (20,314,762 bytes there; ours is
  larger only by Windows line endings). It was added to this repository on May 3, 2026 ("Add files via upload").
- **Built from:** stats.nba.com, through the `nba_api` package. The project's code is at https://github.com/wyatt9000/nbadb.
- **Licence:** the Kaggle dataset is **CC BY-SA 4.0** (Kaggle's own metadata, `licenseName`). The code repository is MIT,
  which covers the code, not the data.
- **Coverage in our copy:** 1946-47 to 2022-23. Missing entirely: 1960-61, 1961-62, 1966-67, 1970-71, 1975-76, 1976-77
  and 2012-13. No playoff games: 1957-58, 1958-59, 1964-65, 1968-69, 1993-94, 1995-96, 1999-00, 2001-02 and 2005-06.
  Some early seasons are short of games. 2019-20 has only part of the season. The app shows these as gaps.
- The Kaggle version is updated daily (last update June 29, 2026) and also has quarter scores (`line_score.csv`),
  play-by-play and player information. We only have `game.csv`.

## What the licence asks

CC BY-SA 4.0 allows commercial use, on two conditions:

1. **Attribution:** credit Wyatt Walsh and the dataset, link the licence, and say if it was changed.
2. **ShareAlike:** if we share an adapted version of the data (for example our season-by-season tables as a
   download), it must be under CC BY-SA 4.0 too. It does not apply to our code.

## The catch

The data comes from NBA.com. A licence only passes on rights the licensor has, and CC licences give no warranty.
NBA.com's terms of use list "statistics" as its content and allow personal, non-commercial use only, without its
written permission. Their statistics section, read only in summary so far, appears to bar use in fantasy games, other
commercial products and products featuring a database, and to require credit to NBA.com.

Final scores and win-loss records are facts. Facts are generally not protected by copyright in the United States,
and game results are widely published. That is the strongest argument for showing season records and championship
history. It does not settle the database rights or contract terms that may apply in some countries.

## Recommendation

- **Free Dev and personal use:** acceptable with the attribution below, as development work.
- **A paid subscription:** do not rely on this archive until a lawyer has looked at it, or get the results from a
  licensed supplier. BALLDONTLIE's paid plans state that their terms allow use, including commercial use, of the data
  in the plan.
- Credit to show wherever archive data appears:
  "Historical results: NBA Database by Wyatt Walsh (Kaggle), CC BY-SA 4.0, built from NBA.com statistics."

## How the app uses it

`hoops_core/history.py` builds everything from plain game records and does not care where they come from. The
archive is one source, and it is **off unless `[basketball] history_source = "archive"` is set**, which only internal
development machines should do. With it off, the Legacy Tracker shows no history and no series comparisons. A
licensed source (for example BALLDONTLIE's games, which go back to 1946) can be added as another entry in `SOURCES`
that yields the same records.
