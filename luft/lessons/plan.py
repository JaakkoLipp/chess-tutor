"""What to work on next. Decided from the skill map and the mistakes in recent games, not by the language model.

One goal per lesson. A goal stays for a second lesson when it still needs work, never for a third in a row, and the plan
moves on when the student has improved.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass

from luft.board.model import Fact
from luft.lessons import skills
from luft.store import memory
from luft.store.db import Store
from luft.store.memory import number

# What the goal is, as the end of "Today is about ...", and the habit it is meant to build.
GOALS: dict[str, tuple[str, str]] = {
    "loose": ("pieces left where they can be taken", "Before every move, go round your pieces: which one can be taken, and what do you get back for it?"),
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
# What she explains before the practice: what it is, why it matters, and how to look for it.
EXPLAIN: dict[str, str] = {
    "loose": "A piece is safe on its square when two things are true. Something of yours can take back, and nothing cheaper attacks it: a queen that a knight can take is lost, protected or not. So before you let go of a piece, go round your own pieces once and ask both questions.",
    "fork": "A fork is one move that attacks two things at once. You have one move to answer it, so usually one of the two is lost. Look for it when two of your pieces have no protector, and whenever a check is possible.",
    "pin": "A pinned piece stands between an attacker and something bigger behind it. When your king is behind it, it may not move at all. It still looks like a protector, so do not count it as one.",
    "skewer": "In a skewer the bigger piece stands in front. It is attacked and has to step away, and then the one behind it is taken. Look for two of your big pieces on the same row, file or diagonal.",
    "backrank": "Three pawns in front of the king look safe. But when a rook or a queen gives check along the last row, the king has no square to go to. So keep a rook at home, or move one of those pawns a step while there is time.",
    "mate": "Mate means three things: the king cannot step away, nothing can be put in between, and nothing can take the attacker. So for every check ask those three questions, one after the other.",
    "discovered": "Sometimes the piece that moves is not the one that attacks. It steps aside, and the one behind it has a free line. So when a piece moves, look also at what stood behind it.",
    "threats": "Before you think about your own plan, ask two things about their last move. What does that piece attack now? And what did it protect before, that it does not protect any more?",
    "calculation": "A line is finished when nobody has a check or a capture left, and not sooner. Go step by step: I play this, which checks and captures do they have, and what do I do then?",
    "planning": "When there is nothing to take and nothing to save, make a piece better. Find the one that does the least, and look for a square where it attacks something. For a rook that is a file without pawns.",
    "patience": "The first move you see is often good, and sometimes it is not. So keep your hand still for one question: if I play this, what can they take?",
    "opening": "Three things to do in the first ten moves: put a pawn in the middle, bring out the knights and bishops, and castle. Every time you move the same piece twice, another one stays at home.",
    "endgame": "With few pieces left, a king has much less to fear and becomes a strong piece. Bring it towards the middle early, and use it to help your own pawns forward.",
}
PRACTICE = {"threats": ("fork", "loose", "backrank"), "calculation": ("defender", "discovered", "mate"), "patience": ("loose", "fork", "mate"), "planning": ("quiet",), "opening": ("quiet", "loose")}  # skills without puzzles of their own


@dataclass(frozen=True)
class Goal:
    skill: str
    what: str
    habit: str
    why: Fact  # the reason, from the student's own games or positions
    again: bool  # the same goal as last time


def _cost(store: Store, games: int = 8) -> dict[str, dict[int, dict]]:
    """Which skills have cost the student something in their latest games: by skill and game, the last mistake of that kind."""
    out: dict[str, dict[int, dict]] = {}
    for m in store.rows("select m.*, g.foe, g.started from mistakes m join games g on g.id = m.game where m.kind = 'allowed' and g.id in (select id from games where result is not null order by id desc limit ?) order by m.id", games):
        for key in {m["idea"], m["family"]}:
            if (skill := skills.of(key or "")) in GOALS:
                out.setdefault(skill, {})[m["game"]] = m
    return out


def scores(store: Store, wish: list[str] = ()) -> dict[str, float]:
    level, cost = store.get("rating", 800), _cost(store)
    worked_on = {r["goal"]: r["at"] for r in store.rows("select goal, max(ended) as at from lessons where ended is not null and number > 1 group by goal")}
    out = {}
    for s in skills.everything(store):
        behind = max(-2.0, min(4.0, (level - s.rating) / 100)) * s.sure
        out[s.id] = behind + sum(1.3 if m["started"] > worked_on.get(s.id, "") else 0.5 for m in cost.get(s.id, {}).values())  # a game from before the lesson about it says less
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
    cost = _cost(store).get(skill, {})
    tried = store.rows("select right from attempts where skill = ? order by id desc limit 10", skill)
    if cost and played >= 2:
        text = f"In {number(len(cost))} of your last {number(played)} games it cost you something."
        if _sits(tried):
            text = f"In positions you see it by now, {_share(tried)}. In your games not yet: it cost you something in {number(len(cost))} of the last {number(played)}."
        return Fact("why", "memory", text, 0, data={"games": sorted(cost), "of": played})
    if (wrong := sum(not r["right"] for r in tried)) >= 1:
        return Fact("why", "memory", f"Of the last {number(len(tried))} positions of this kind you got {number(wrong)} wrong at the first try." if len(tried) > 1 else "The last position of this kind went wrong at the first try.", 0, data={"tried": len(tried), "wrong": wrong})
    if not tried and not played:
        return Fact("why", "general", "We have not looked at that together yet.", 0)
    return Fact("why", "general", "It is the next thing on your map that needs work.", 0)


def rests(store: Store, now: str) -> str:
    """The plan moves on. Which subject can rest, and what makes her think so? Empty when nothing shows it."""
    last = store.value("select goal from lessons where goal is not null and ended is not null and number > 1 order by id desc limit 1")
    tried = store.rows("select right from attempts where skill = ? order by id desc limit 10", last) if last and last != now else []
    if not _sits(tried) or last in _cost(store, 4):
        return ""
    return f"Last time it was {GOALS[last][0]}. In positions you see it by now, {_share(tried)}, so that can rest."


def _sits(tried: list[dict]) -> bool:
    return len(tried) >= 5 and sum(r["right"] for r in tried) >= 0.7 * len(tried)


def _share(tried: list[dict]) -> str:
    right = sum(r["right"] for r in tried)
    return f"{'all' if right == len(tried) else number(right)} of the last {number(len(tried))}"


def last_time(store: Store, skill: str, rng: random.Random) -> str:
    """The latest moment in which it cost them something. Empty when there is none."""
    if not (cost := _cost(store).get(skill)):
        return ""
    m = cost[max(cost)]
    seconds = round((m["ms"] or 0) / 1000)
    quick = f"the move took you {number(seconds)} second{'s' * (seconds > 1)}, and " if skill == "patience" and 1 <= seconds <= 8 else ""
    return f"The last time was {memory.when(m['at'], store.now())}, against {memory.foe_name(m['foe'], inside=True)}: {quick}{rng.choice(memory.happened(m['idea'], json.loads(m['pieces'])))}."


def latest(store: Store, skill: str) -> dict | None:
    """The latest mistake of theirs that shows what this is about."""
    cost = _cost(store).get(skill)
    return cost[max(cost)] if cost else None


def materials(skill: str) -> tuple[str, ...]:
    """Which positions train this skill."""
    return PRACTICE.get(skill, (skill,))


def weak_points(store: Store, n: int = 2) -> list[str]:
    """For the end of the first lesson: the skills that need work most, by what we have seen so far."""
    ranked = sorted(scores(store).items(), key=lambda x: -x[1])
    return [s for s, score in ranked if score > 0][:n] or ["loose"]


def saved_steps(store: Store, lesson: int) -> list[dict]:
    return json.loads(store.value("select steps from lessons where id=?", lesson) or "[]")
