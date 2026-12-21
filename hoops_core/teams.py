"""The 30 NBA teams, keyed by tricode."""

from __future__ import annotations

_ROWS = """ATL|1610612737|Atlanta Hawks|East
BOS|1610612738|Boston Celtics|East
BKN|1610612751|Brooklyn Nets|East
CHA|1610612766|Charlotte Hornets|East
CHI|1610612741|Chicago Bulls|East
CLE|1610612739|Cleveland Cavaliers|East
DAL|1610612742|Dallas Mavericks|West
DEN|1610612743|Denver Nuggets|West
DET|1610612765|Detroit Pistons|East
GSW|1610612744|Golden State Warriors|West
HOU|1610612745|Houston Rockets|West
IND|1610612754|Indiana Pacers|East
LAC|1610612746|LA Clippers|West
LAL|1610612747|Los Angeles Lakers|West
MEM|1610612763|Memphis Grizzlies|West
MIA|1610612748|Miami Heat|East
MIL|1610612749|Milwaukee Bucks|East
MIN|1610612750|Minnesota Timberwolves|West
NOP|1610612740|New Orleans Pelicans|West
NYK|1610612752|New York Knicks|East
OKC|1610612760|Oklahoma City Thunder|West
ORL|1610612753|Orlando Magic|East
PHI|1610612755|Philadelphia 76ers|East
PHX|1610612756|Phoenix Suns|West
POR|1610612757|Portland Trail Blazers|West
SAC|1610612758|Sacramento Kings|West
SAS|1610612759|San Antonio Spurs|West
TOR|1610612761|Toronto Raptors|East
UTA|1610612762|Utah Jazz|West
WAS|1610612764|Washington Wizards|East"""

TEAMS: dict[str, dict] = {}
for _line in _ROWS.splitlines():
    _tri, _id, _name, _conf = _line.split("|")
    TEAMS[_tri] = {"tricode": _tri, "id": int(_id), "name": _name, "conference": _conf}

BY_ID = {t["id"]: t for t in TEAMS.values()}
BY_NAME = {t["name"]: t for t in TEAMS.values()}
BY_NAME["Los Angeles Clippers"] = TEAMS["LAC"]


def resolve(value: object) -> dict | None:
    """A team from its tricode, full name or id."""
    text = str(value or "").strip()
    if text.isdigit():
        return BY_ID.get(int(text))
    return TEAMS.get(text.upper()) or BY_NAME.get(text)


def nickname(tricode: str) -> str:
    name = TEAMS[tricode]["name"]
    return "Trail Blazers" if tricode == "POR" else name.rsplit(" ", 1)[-1]
