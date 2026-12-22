"""How well the in-game estimate did after each quarter: python scripts/calibrate_live_estimate.py ANSWERS.json

ANSWERS.json holds saved BALLDONTLIE answers for a season (games with quarter scores). For each finished game the
estimate is worked out at the end of the first, second and third quarters, using only games played before that day,
and compared with the result. Spreads of 14.5 (current), 15.5 and 16.5 are compared. The model was tuned on games up
to December 8, 2026, so later games are reported separately as a fresh check.
"""

from __future__ import annotations

import json
import statistics
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from companion import facts  # noqa: E402
from hoops_core import win_probability as wp  # noqa: E402
from hoops_core.suppliers import balldontlie as bdl  # noqa: E402

TUNED_UNTIL = date(2026, 12, 8)


def main(path: str) -> None:
    pages = json.loads(Path(path).read_text())
    games = list({g["id"]: bdl.normalize(g) for page in pages.values() for g in page["data"]}.values())
    done = [g for g in games if g["type"] == "regular" and g["status"] == "final" and len(g["home"]["periods"]) >= 4
            and len(g["away"]["periods"]) >= 4]
    rows = []
    for g in done:
        expected = facts.pregame_estimate(games, g)["expected_margin"]
        home_won = g["home"]["score"] > g["away"]["score"]
        for q in (1, 2, 3):
            lead = sum(g["home"]["periods"][:q]) - sum(g["away"]["periods"][:q])
            rows.append((g["date"] > TUNED_UNTIL, q, lead, expected, (4 - q) * 720, home_won))
    print(f"{len(done)} games, {sum(r[0] for r in rows) // 3} of them after December 8")
    saved = wp.MARGIN_SD
    try:
        for spread in (14.5, 15.5, 16.5):
            wp.MARGIN_SD = spread
            for fresh in (False, True):
                mine = [r for r in rows if r[0] == fresh]
                probs = [(wp.home_win_probability(e, lead=l, seconds_left=s), w) for _, _, l, e, s, w in mine]
                sure = [(max(p, 1 - p), w if p >= 0.5 else not w) for p, w in probs if max(p, 1 - p) >= 0.9]
                brier = statistics.fmean((p - w) ** 2 for p, w in probs)
                said = statistics.fmean(p for p, _ in sure) if sure else 0
                came = statistics.fmean(w for _, w in sure) if sure else 0
                print(f"spread {spread}: {'after Dec 8' if fresh else 'to Dec 8   '} Brier {brier:.4f} | "
                      f"at 90%+: {len(sure)} calls, said {said:.1%}, happened {came:.1%}")
    finally:
        wp.MARGIN_SD = saved


if __name__ == "__main__":
    main(sys.argv[1])
