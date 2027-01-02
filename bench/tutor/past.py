"""Give a student a past: finished games with their mistakes, notes, and positions that are waiting.

    python -m bench.tutor.past games.jsonl --home /tmp/demo     # a filled database to look at the app with
"""

from __future__ import annotations

import argparse
import json
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path

import chess

from luft.lessons import cards, homework, plan, skills
from luft.opponents.roster import REGULARS
from luft.store.db import Store

WON = {"1-0": "white", "0-1": "black"}


def game(store: Store, g: dict, foe: str, you: str, families: dict[int, tuple[str, str, str]] | None = None) -> int:
    """Store one finished game as if it had been played just now. `families`: half move -> (family, error, words) for talks they had."""
    b = chess.Board()
    fens = []
    for uci in g["moves"]:
        fens.append(b.fen())
        b.push_uci(uci)
    person = next(p for p in REGULARS if p.id == foe)
    winner = WON.get(g["result"])
    result = "drawn" if g["result"] == "1/2-1/2" else ("won" if winner == you else "lost") if winner else "lost"
    reason = "checkmate" if b.is_checkmate() else "stalemate" if b.is_stalemate() else "resignation"
    curve = g["curve"] if you == "white" else [100 - x for x in g["curve"]]
    id = store.add("games", started=store.stamp(minutes=-20), ended=store.stamp(), foe=foe, foe_rating=person.rating, you=you, result=result, reason=reason, moves=g["moves"], curve=curve)
    for m in g["mistakes"]:
        if m["you"] != you:
            continue
        family, error, words = (families or {}).get(m["at"], (None, None, ""))
        store.add("mistakes", game=id, ply=m["at"], at=store.stamp(minutes=-10), source="game", fen=fens[m["at"]], played=m["move"], reply=m["reply"], better=m["better"], idea=m["idea"], kind=m["kind"],
                  win_before=m["before"], win_after=m["after"], ms=9000, family=family, error=error, words=words, solved=int(bool(words)), told=int(bool(words)), sure=int(bool(words)), pieces=m.get("pieces", []), plain=m.get("plain") or None)
        skills.learn(store, m.get("plain") or m["idea"], False, 800, 0.6)
        if family:
            skills.learn(store, family, False, 800, 0.6)
    cards.from_game(store, id)
    return id


TALKS = {"missed_threat": ("saw_only_own_attack", "i was looking at my own attack"), "wrong_calculation": ("stopped_early", "i thought he just takes and then its fine"), "rushed_move": ("grabbed_material", "it was free"), "bad_plan": ("no_aim", "didnt know what to do so i pushed a pawn")}


def fill(store: Store, games: list[dict], days: int = 16, seed: int = 3) -> None:
    """About two weeks with Maren: games every other day, three lessons, positions solved in between."""
    rng, start = random.Random(seed), datetime.now(UTC) - timedelta(days=days)
    clock = [start]
    store.now = lambda: clock[0]
    store.put("rating", 790)
    store.put("settings", {"name": ""})
    levels, lesson = [], 0
    for i, g in enumerate(games):
        clock[0] = start + timedelta(days=days * (i + 0.4) / len(games), hours=rng.uniform(-3, 3))
        foe, you = rng.choice([p.id for p in REGULARS[:6]]), rng.choice(("white", "black"))
        talks = {m["at"]: (family, *TALKS[family]) for m in g["mistakes"] if m["you"] == you and m["idea"] != "quiet" and rng.random() < 0.6 for family in [rng.choices(list(TALKS), (5, 3, 2, 1))[0]]}
        game(store, g, foe, you, dict(list(talks.items())[:2]))
        levels.append({"at": store.stamp(), "level": 790 + 9 * i + rng.randrange(-14, 14)})
        store.put("rating", levels[-1]["level"])
        for _ in range(4):
            skill = rng.choice(("loose", "fork", "mate", "backrank", "pin", "threats"))
            right = rng.random() < {"loose": 0.75, "fork": 0.5, "mate": 0.8, "backrank": 0.35, "pin": 0.55, "threats": 0.5}[skill]
            store.add("attempts", at=store.stamp(), source="theme", ref="", skill=skill, rating=820, right=int(right), ms=rng.randrange(6000, 40000), hints=0)
            skills.learn(store, skill, right, 820)
        if i % 3 == 0:
            lesson += 1
            goal = plan.next_goal(store)
            if task := homework.open_task(store):
                homework.check(store, task)
            id = store.add("lessons", started=store.stamp(minutes=-11), ended=store.stamp(), number=lesson, goal=goal.skill, why=goal.why.text, takeaway=goal.habit, own_words=1, steps=[{"source": "theme", "right": rng.random() < 0.6} for _ in range(5)])
            store.add("notes", at=store.stamp(), kind="takeaway", text=goal.habit, source=f"lesson {lesson}")
            homework.give(store, id, goal.skill, rng)
    store.put("levels", levels)
    store.add("notes", at=(start + timedelta(hours=1)).isoformat(timespec="seconds"), kind="goal", text="i want to stop losing pieces for nothing", source="first lesson")
    store.add("notes", at=(start + timedelta(hours=1)).isoformat(timespec="seconds"), kind="about", text="mostly i hang something and then its over", source="first lesson")
    store.now = lambda: datetime.now(UTC)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("games")
    p.add_argument("--home", required=True)
    p.add_argument("-n", type=int, default=9)
    a = p.parse_args()
    library = [json.loads(line) for line in Path(a.games).read_text().splitlines()]
    library = [g for g in library if g["result"] != "*"][: a.n]
    Path(a.home).mkdir(parents=True, exist_ok=True)
    fill(Store(Path(a.home) / "luft.db"), library)
    print(len(library), "games")
