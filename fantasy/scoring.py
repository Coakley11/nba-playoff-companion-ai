"""Points and category scoring."""

from __future__ import annotations

from fantasy.rules import CATEGORIES, COUNTING, LOWER_IS_BETTER, RATIOS, Settings


def fantasy_points(stats: dict, weights: dict[str, float]) -> float:
    return round(sum((stats.get(k) or 0) * w for k, w in weights.items()), 2)


def total(lines: list[dict]) -> dict:
    return {k: sum(line.get(k) or 0 for line in lines) for k in COUNTING}


def category_value(totals: dict, category: str) -> float | None:
    """None for a percentage with no attempts: that is no result, not 0%."""
    if category in RATIOS:
        made, tried = RATIOS[category]
        return totals[made] / totals[tried] if totals[tried] else None
    return totals[category]


def compare_categories(a: dict, b: dict, categories: tuple[str, ...]) -> dict:
    """Head-to-head by category. Percentages compare exactly, by cross-multiplying makes and attempts."""
    out = {"a": 0, "b": 0, "tied": 0, "winners": {}}
    for c in categories:
        if c in RATIOS:
            made, tried = RATIOS[c]
            if not a[tried] or not b[tried]:
                diff = bool(a[tried]) - bool(b[tried])
            else:
                diff = a[made] * b[tried] - b[made] * a[tried]
        else:
            diff = a[c] - b[c]
        if c in LOWER_IS_BETTER:
            diff = -diff
        side = "a" if diff > 0 else "b" if diff < 0 else "tied"
        out[side] += 1
        out["winners"][c] = side
    return out


def matchup(a_lines: list[dict], b_lines: list[dict], settings: Settings) -> dict:
    """One fantasy matchup. Teams with no games played at all tie rather than win turnovers by default."""
    a, b = total(a_lines), total(b_lines)
    if settings.scoring == CATEGORIES:
        if not a_lines or not b_lines:
            cats = {"a": 0, "b": 0, "tied": len(settings.categories), "winners": {}}
            if a_lines or b_lines:
                side = "a" if a_lines else "b"
                cats = {**cats, side: len(settings.categories), "tied": 0}
        else:
            cats = compare_categories(a, b, settings.categories)
        sa, sb = cats["a"], cats["b"]
    else:
        cats, sa, sb = None, fantasy_points(a, settings.weights), fantasy_points(b, settings.weights)
    return {"a_score": sa, "b_score": sb, "winner": "a" if sa > sb else "b" if sb > sa else None,
            "categories": cats, "a_totals": a, "b_totals": b}
