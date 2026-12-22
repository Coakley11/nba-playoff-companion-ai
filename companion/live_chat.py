"""Ask the companion about a live game. Answers come only from facts already worked out for the page.

No language model is needed: a question is matched to what it is about, and the answer is put together from the
briefing lines, the game feed and the series. When AI writing is switched on, the page can hand these same facts to it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

QUICK = ("How are we doing?", "Can we come back?", "Who has the momentum?", "What just happened?", "What do we need?")

_TOPICS = (
    ("comeback", r"come ?back|comeback|still win|can we win|chance|odds|hope|over\b|done\b|lose"),
    ("momentum", r"momentum|run\b|hot|rolling|streak|energy|swing"),
    ("recent", r"what (just )?happened|recap|update|catch me up|missed|latest|so far"),
    ("need", r"need|have to|what (do|does) it take|how (do|can) we|key\b|plan"),
    ("series", r"series|round|playoff|advance|elimin"),
    ("status", r"how are we|how('s| is) it going|score|doing|where are we|status"),
)


@dataclass
class Context:
    team: str                 # nickname, e.g. "Knicks"
    headline: str
    lines: list[str]          # the briefing lines, in order
    feed: list[dict] = field(default_factory=list)  # newest first, from companion.game_feed
    series: list[str] = field(default_factory=list)  # series line and history line, if any


def topic(question: str) -> str:
    q = question.lower()
    for name, pattern in _TOPICS:
        if re.search(pattern, q):
            return name
    return "status"


def _find(lines: list[str], *words: str) -> list[str]:
    return [line for line in lines if any(w in line for w in words)]


def answer(question: str, ctx: Context) -> list[str]:
    """A few short sentences, each one a fact or a labelled estimate from the page."""
    kind = topic(question)
    estimate = _find(ctx.lines, " chance the ")
    out: list[str] = []
    if kind == "comeback":
        out = [*estimate, *_find(ctx.lines, "came back to win", "up against it", "very much a game", "rare comeback"),
               *_find(ctx.lines, "What it takes")]
    elif kind == "momentum":
        out = _find(ctx.lines, "Momentum:") + [f"{i['when']}: {i['text']}" for i in ctx.feed if i["kind"] == "run"][:2]
        if not out:
            out = ["Neither side has put together a big run in the scores we have seen so far."]
    elif kind == "recent":
        out = [f"{i['when']}: {i['text']}" for i in ctx.feed[:4]] or \
              ["Nothing notable yet in the scores we have seen. Keep this page open and the feed will fill in."]
    elif kind == "need":
        out = _find(ctx.lines, "What it takes") + _find(ctx.lines, "Best stretch") + estimate
    elif kind == "series":
        out = ctx.series or ["This is not a playoff series game."]
    if not out:
        out = [ctx.headline + ".", *estimate[:1], *[f"{i['when']}: {i['text']}" for i in ctx.feed[:1]]]
    return out[:4]
