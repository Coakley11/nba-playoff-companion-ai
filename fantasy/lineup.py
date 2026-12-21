"""Which players can fill which slots.

The matching method comes from Baseball Explorer's ``fantasy_lineup_fill`` (maximum bipartite matching),
with basketball slots and a best-lineup version.
"""

from __future__ import annotations

from collections.abc import Callable

from fantasy.rules import fits


def _place(player: int, positions: list[tuple], slots: list[str], filled: dict[int, int], seen: set[int]) -> bool:
    for i, slot in enumerate(slots):
        if i in seen or not fits(positions[player], slot):
            continue
        seen.add(i)
        if i not in filled or _place(filled[i], positions, slots, filled, seen):
            filled[i] = player
            return True
    return False


def assign(players: list[dict], slots: list[str], value: Callable[[dict], float] | None = None) -> dict[int, dict]:
    """Slot index -> player. With ``value``, the lineup with the highest total value.

    Adding players best-first and re-seating as needed is optimal here, because the sets of players that
    can all be seated together form a matroid.
    """
    order = sorted(range(len(players)), key=lambda i: -value(players[i])) if value else range(len(players))
    positions = [tuple(p["positions"]) for p in players]
    filled: dict[int, int] = {}
    for i in order:
        _place(i, positions, slots, filled, set())
    return {slot: players[i] for slot, i in filled.items()}


def open_slots(players: list[dict], slots: list[str]) -> list[str]:
    taken = assign(players, slots)
    return [s for i, s in enumerate(slots) if i not in taken]


def roster_fits(players: list[dict], slots: list[str]) -> bool:
    return len(assign(players, slots)) == len(players)
