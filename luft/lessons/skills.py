"""The skill map: how well does the student handle each thing, and how sure are we?

Each skill has a rating like a chess rating. A solved position pulls it up, a mistake in a game pulls it down, and it moves
a lot at first and less later. The map in the app is drawn from these numbers.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from luft.store.db import Store

NAMES = {
    "loose": "Loose pieces", "fork": "Forks", "pin": "Pins", "skewer": "Skewers", "backrank": "The back rank", "mate": "Mating nets",
    "discovered": "Discovered attacks", "threats": "Seeing threats", "calculation": "Calculating", "planning": "Finding a plan",
    "patience": "Taking time", "opening": "Openings", "endgame": "Endings",
}
# Where evidence about an idea or a thinking error belongs.
BELONGS = {"trapped": "loose", "defender": "calculation", "promotion": "endgame", "quiet": "planning",
           "chased": "threats", "mate_threat": "threats", "hunted": "threats", "at_home": "opening", "castle": "opening", "centre": "opening", "cannot_castle": "opening",
           "king_joins": "endgame", "free_pawn": "endgame", "their_free_pawn": "endgame", **dict.fromkeys(("strong_square", "traded_behind", "trade_when_ahead", "queens_off", "which_takes", "their_king", "their_piece"), "planning"),
           "missed_threat": "threats", "wrong_calculation": "calculation", "bad_plan": "planning", "rushed_move": "patience"}


_SAID = tuple((re.compile(p, re.I), skill) for p, skill in (
    (r"\bfork\w*\b", "fork"), (r"\bpin(?:s|ned|ning)?\b", "pin"), (r"\bskewer\w*\b", "skewer"), (r"\bback[- ]?ranks?\b", "backrank"), (r"\bdiscover\w*\b", "discovered"), (r"\bend ?games?\b", "endgame"),
    (r"\b(?:loose|hanging|undefended|unprotected|free) (?:pieces?|stuff)\b|\bhang(?:ing)?\b"
     r"|\b(?:queen|rooks?|bishops?|knights?|pieces?) (?:\w+ ){0,3}?(?:taken|captured|lost|disappear\w*)\b"
     r"|\b(?:los(?:e|ing|t)|drop(?:ping|ped)?|blunder(?:ing|ed)?|g(?:ive|iving|ave) away) (?:(?:my|a|all|the|some) )*(?:pieces?|queen|rooks?|bishops?|knights?|stuff|material)\b", "loose"), (r"\b(?:check)?mat(?:es?|ed|ing)\b", "mate"), (r"\bcalculat\w*\b|\bcounting\b", "calculation"),
    (r"\bthreats?\b|\bwhat (?:his|her|their|the(?: other)?) (?:\w+ ){0,2}?(?:pieces?|move|queen|rook|bishop|knight|pawn) (?:now )?(?:attacks?|wants?|does|do|threatens?|can take|hits?)\b|\bwhat (?:he|she|they|the other side|my opponent)(?:'?s)? (?:is |are )?(?:attack\w*|want\w*|threaten\w*|can take|up to)\b|\b(?:don'?t|didn'?t|never|not|forget to|forgot to) (?:\w+ ){0,2}(?:see|look at|notice|watch|check|think about) (?:what )?(?:he|his|she|her|they|their|my opponent\w*|the opponent\w*|the other side)\b", "threats"),
    (r"\btoo (?:fast|quick\w*|hast\w+|soon)\b|\brush\w*\b|\bimpuls\w*\b|\bimpatien\w*\b|\bin a hurry\b|\bwithout (?:thinking|looking)\b|\bfirst (?:move|thing|idea|one) (?:that )?i (?:see|saw|find|like|think)\b|\bslow(?:er)? down\b|\b(?:don'?t|didn'?t|never) (?:take|stop|give) (?:my|the|any|enough|myself|to think)\b", "patience"),
    (r"\bcalculat\w*\b|\bmis(?:count|calculat)\w*\b|\bmoves? (?:ahead|deep)\b|\blong lines?\b", "calculation"),
    (r"\bplans?\b|\bplanning\b|\bstrategy\b|\b(?:run|ran|running) out of ideas\b|\b(?:don'?t|didn'?t|never) know what to (?:do|play)\b|\bno (?:idea|clue) what to (?:do|play)\b|\bjust (?:push|move|pushing|moving) (?:pawns?|something|things|stuff|around)\b", "planning"),
    (r"\bopenings?\b|\bfirst (?:few|five|ten) moves\b", "opening")))


def named(text: str) -> str | None:
    """The skill they speak of: "I want to practise forks"."""
    return next(iter(all_named(text)), None)


def all_named(text: str) -> list[str]:
    """Every skill they speak of, the surest first."""
    return list(dict.fromkeys(skill for pattern, skill in _SAID if pattern.search(text.replace("\u2019", "'"))))


def of(id: str) -> str:
    """The skill that an idea, a plain reason or a thinking error counts towards."""
    return BELONGS.get(id, id)


@dataclass(frozen=True)
class Skill:
    id: str
    name: str
    rating: float
    n: int  # pieces of evidence
    trend: float  # change over the last ten

    @property
    def sure(self) -> float:
        """0 = no idea yet, 1 = well known."""
        return 1 - math.exp(-self.n / 8)


def _all(store: Store) -> dict:
    return store.get("skills", {})


def get(store: Store, id: str) -> Skill:
    s = _all(store).get(id, {})
    history = s.get("history", [])
    start = store.get("rating", 800)
    rating = s.get("rating", start)
    return Skill(id, NAMES[id], rating, s.get("n", 0), rating - history[-10] if len(history) >= 10 else rating - start if history else 0.0)


def history(store: Store, id: str) -> list[int]:
    return _all(store).get(id, {}).get("history", [])


def everything(store: Store) -> list[Skill]:
    return [get(store, id) for id in NAMES]


def learn(store: Store, id: str, right: bool, against: float, weight: float = 1.0) -> None:
    """One piece of evidence: did they handle it, and how hard was it?"""
    id = of(id)
    if id not in NAMES:
        return
    skills = _all(store)
    s = skills.setdefault(id, {"rating": store.get("rating", 800), "n": 0, "history": []})
    expected = 1 / (1 + 10 ** ((against - s["rating"]) / 400))
    k = max(24, 90 / (1 + s["n"] / 4)) * weight
    s["rating"] = max(300, min(2600, s["rating"] + k * (right - expected)))
    s["n"] += 1
    s["history"] = [*s["history"], round(s["rating"])][-60:]
    store.put("skills", skills)


def weakest(store: Store, n: int = 2, known: int = 2) -> list[Skill]:
    """The skills furthest below the student's own level, among those we have seen at least `known` times."""
    seen = [s for s in everything(store) if s.n >= known]
    return sorted(seen, key=lambda s: s.rating - 25 * s.sure)[:n]
