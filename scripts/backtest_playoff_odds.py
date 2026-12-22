"""Back-test playoff chances on 2025-26: python scripts/backtest_playoff_odds.py

Simulates the season from three dates and compares with what happened. Uses recorded data only, no requests.
"""
import sys, time, json
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]
from datetime import date
from hoops_fixtures import provider
from hoops_core import playoff_odds as po, standings
p = provider(); season = p.schedule('2025-26').data
official = {r['tricode']: r for r in p.standings('2025-26').data}
made = {s['tricode'] for g in season if g['type'] == 'playoffs' for s in (g['home'], g['away'])}
champ = None
finals = [g for g in season if g['type'] == 'playoffs' and g['date'] >= date(2026, 6, 1)]
if finals:
    from collections import Counter
    c = Counter((g['home']['tricode'] if g['home']['score'] > g['away']['score'] else g['away']['tricode']) for g in finals); champ = c.most_common(1)[0][0]
print('made playoffs:', len(made), 'champion:', champ)
for cut in (date(2025, 12, 21), date(2026, 2, 1), date(2026, 3, 15)):
    past = [dict(g, status='scheduled', home=dict(g['home'], score=None), away=dict(g['away'], score=None)) if g['date'] >= cut else g for g in season if g['type'] in ('regular', 'cup_final')]
    t = time.time(); odds = po.simulate(past); took = time.time() - t
    now = {r['tricode']: r for r in standings.from_results(past)}
    def brier(key, truth):
        return sum((odds[t][key] - truth(t)) ** 2 for t in odds) / 30
    def base(key, truth):  # where teams stand on that date, taken as certain
        return sum(((now[t]['rank'] <= (6 if key == 'top6' else 8)) - truth(t)) ** 2 for t in odds) / 30
    top6 = lambda t: official[t]['rank'] <= 6
    inn = lambda t: t in made
    print(f"{cut}: {took:.1f}s | top-6 Brier {brier('top6', top6):.3f} (standing on that date: {base('top6', top6):.3f}) | "
          f"playoffs {brier('playoffs', inn):.3f} (standing: {base('playoffs', inn):.3f}) | champion {champ} given {odds[champ]['title']:.0%}, top 3: "
          + ', '.join(f"{k} {v['title']:.0%}" for k, v in sorted(odds.items(), key=lambda kv: -kv[1]['title'])[:3]))
    print('   sum of title chances', round(sum(v['title'] for v in odds.values()), 3), '| sum top6', round(sum(v['top6'] for v in odds.values()), 2), '| sum playoffs', round(sum(v['playoffs'] for v in odds.values()), 2))
