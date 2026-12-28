"""What to work on next. Decided from the skill map and the mistakes in recent games, not by the language model.

One goal per lesson. A goal stays for a second lesson when it still needs work, never for a third in a row, and the plan
moves on when the student has improved.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

from luft.board.model import Fact
from luft.lessons import skills
from luft.store.db import Store
from luft.store.memory import number

# What the goal is, as the end of "Today is about ...", and the habit it is meant to build.
GOALS: dict[str, tuple[str, str]] = {
    "loose": ("pieces that nobody protects", "Before every move, look for the piece nobody protects, yours and theirs."),
    "fork": ("one move that hits two things", "Before you move, look for squares from which one piece reaches two of yours."),
    "pin": ("pieces that cannot move because of what stands behind them", "When a piece stands on a line with your king or queen, ask whether it can still move."),
    "skewer": ("big pieces with something behind them on the same line", "Look along the lines: what stands behind your queen, your rook, your king?"),
    "backrank": ("the back rank, and air for the king", "Before a rook leaves the back rank, ask who guards it."),
    "mate": ("kings that run out of squares", "When a check is possible, count the squares the king can still go to."),
    "discovered": ("pieces that step aside and open a line", "When a piece moves away, look at what was standing behind it."),
    "threats": ("what the other side wants", "After every move of theirs, say what it wants before you look at your own ideas."),
    "calculation": ("following a line to its end", "Go one move further than feels necessary, until nobody has a check or a capture left."),
    "planning": ("what to do when nothing is going on", "When nothing is going on, find your laziest piece and give it a job."),
    "patience": ("the few seconds before the hand moves", "When you like a move, find a second one to compare it with."),
    "opening": ("the first ten moves", "Bring a new piece out with every move, and castle before you attack."),
    "endgame": ("kings and pawns when the board is nearly empty", "When the queens are gone, walk your king to the middle."),
}
PRACTICE = {"threats": ("fork", "loose", "backrank"), "calculation": ("defender", "discovered", "mate"), "patience": ("loose", "fork", "mate"), "planning": ("quiet",), "opening": ("quiet", "loose")}  # skills without puzzles of their own


@dataclass(frozen=True)
class Goal:
    skill: str
    what: str
    habit: str
    why: Fact  # the reason, from the student's own games or positions
    again: bool  # the same goal as last time


def _cost(store: Store, games: int = 8) -> dict[str, set[int]]:
    """Which skills have cost the student something in their latest games, and in which games."""
    out: dict[str, set[int]] = {}
    for m in store.rows("select idea, family, game from mistakes where kind = 'allowed' and game in (select id from games where result is not null order by id desc limit ?)", games):
        for key in {m["idea"], m["family"]}:
            if (skill := skills.of(key or "")) in GOALS:
                out.setdefault(skill, set()).add(m["game"])
    return out


def scores(store: Store, wish: list[str] = ()) -> dict[str, float]:
    level, cost = store.get("rating", 800), _cost(store)
    out = {}
    for s in skills.everything(store):
        behind = max(-2.0, min(4.0, (level - s.rating) / 100)) * s.sure
        out[s.id] = behind + 1.3 * len(cost.get(s.id, ()))
    for skill in {k for r in store.rows("select text from notes where kind in ('goal', 'about') and at > ?", store.stamp(days=-14)) for k in skills.all_named(r["text"])}:
        out[skill] += 0.7  # what they bring up themselves counts, too
    for skill in wish:  # and most of all what they have said a moment ago
        out[skill] += 1.5
    past = [r["goal"] for r in store.rows("select goal from lessons where goal is not null and ended is not null order by id desc limit 2")]
    if past:
        out[past[0]] = out.get(past[0], 0) + 0.4  # a second look is worth more than a new subject ...
        if len(past) == 2 and past[0] == past[1]:
            out[past[0]] = -9.0  # ... a third one in a row is not
    return out


def next_goal(store: Store, wish: list[str] = ()) -> Goal:
    ranked = sorted(scores(store, wish).items(), key=lambda x: -x[1])
    skill = ranked[0][0] if ranked[0][1] > 0 else "loose"
    last = store.value("select goal from lessons where goal is not null and ended is not null and number > 1 order by id desc limit 1")  # the first lesson only looks
    return Goal(skill, *GOALS[skill], reason(store, skill), last == skill)


def reason(store: Store, skill: str) -> Fact:
    """Why this goal? A number that can be looked up."""
    played = store.value("select count(*) from (select id from games where result is not null order by id desc limit 8)")
    cost = _cost(store).get(skill, set())
    if len(cost) >= 1 and played >= 2:
        return Fact("why", "memory", f"In {number(len(cost))} of your last {number(played)} games it cost you something.", 0, data={"games": sorted(cost), "of": played})
    tried = store.rows("select right from attempts where skill = ? order by id desc limit 10", skill)
    if (wrong := sum(not r["right"] for r in tried)) >= 1:
        return Fact("why", "memory", f"Of the last {number(len(tried))} positions of this kind you got {number(wrong)} wrong at the first try." if len(tried) > 1 else "The last position of this kind went wrong at the first try.", 0, data={"tried": len(tried), "wrong": wrong})
    if not tried and not played:
        return Fact("why", "general", "We have not looked at that together yet.", 0)
    return Fact("why", "general", "It is the next thing on your map that needs work.", 0)


def rests(store: Store, now: str) -> str:
    """The plan moves on. Which subject can rest, and what makes her think so? Empty when nothing shows it."""
    last = store.value("select goal from lessons where goal is not null and ended is not null and number > 1 order by id desc limit 1")
    tried = store.rows("select right from attempts where skill = ? order by id desc limit 10", last) if last and last != now else []
    right = sum(r["right"] for r in tried)
    if len(tried) < 5 or right < 0.7 * len(tried):
        return ""
    return f"Last time it was {GOALS[last][0]}. Of the last {number(len(tried))} positions of that kind you got {'every one' if right == len(tried) else number(right)} at the first try, so that can rest."


def materials(skill: str) -> tuple[str, ...]:
    """Which positions train this skill."""
    return PRACTICE.get(skill, (skill,))


def weak_points(store: Store, n: int = 2) -> list[str]:
    """For the end of the first lesson: the skills that need work most, by what we have seen so far."""
    ranked = sorted(scores(store).items(), key=lambda x: -x[1])
    return [s for s, score in ranked if score > 0][:n] or ["loose"]


def saved_steps(store: Store, lesson: int) -> list[dict]:
    return json.loads(store.value("select steps from lessons where id=?", lesson) or "[]")
