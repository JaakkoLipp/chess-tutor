"""Small tasks that code can check. No honour system: the database knows what has been done since."""

from __future__ import annotations

import json
import random

from luft.board.model import Fact
from luft.lessons import plan
from luft.opponents.roster import EVERYONE, REGULARS, Person
from luft.store.db import Store
from luft.store.memory import number

# There are no positions about a habit. There the task says what to do in each of them.
IN_EACH = {
    "threats": "Say in each what the other side wants before you play.",
    "calculation": "Go one move further in each than feels necessary.",
    "patience": "Find two moves in each before you play one.",
    "planning": "Ask in each which of your pieces does the least.",
    "opening": "Look in each for the piece that is not in the game yet.",
}


def give(store: Store, lesson: int, skill: str, rng: random.Random) -> dict:
    """One task, about five minutes. It gets smaller when the last one was not done. The old task is closed only now, so a
    lesson that was broken off does not swallow it."""
    if old := open_task(store):
        store.set("homework", old["id"], done=progress(store, old), checked=store.stamp())
    last = store.row("select * from homework where checked is not null order by id desc limit 1")
    small = bool(last) and last["done"] < last["target"]
    kind = "game" if last and last["kind"] == "positions" else "positions"
    if kind == "game":
        level = store.get("rating", 800)
        foe = min(REGULARS, key=lambda p: abs(p.rating - level) + rng.randrange(80))
        text, target, data = f"Play one game with {foe.name}. {plan.GOALS[skill][1]}", 1, {"foe": foe.id, "skill": skill}
    else:
        target = 2 if small else 3
        text, data = f"Solve {number(target)} positions{'. ' + IN_EACH[skill] if skill in IN_EACH else f' about {plan.GOALS[skill][0]}.'}", {"skill": skill}
    id = store.add("homework", lesson=lesson, at=store.stamp(), kind=kind, text=text, target=target, data=data)
    return store.row("select * from homework where id=?", id)


def open_task(store: Store) -> dict | None:
    return store.row("select * from homework where checked is null order by id desc limit 1")


def owed(store: Store) -> Person | None:
    """The opponent they were told to play and have not played yet."""
    task = open_task(store)
    return EVERYONE[json.loads(task["data"])["foe"]] if task and task["kind"] == "game" and progress(store, task) < task["target"] else None


def progress(store: Store, task: dict) -> int:
    """How much of it has been done, counted from what is stored."""
    if task["kind"] == "game":
        done = store.value("select count(*) from games where result is not null and lesson is null and started >= ? and foe = json_extract(?, '$.foe')", task["at"], task["data"])
    else:
        done = store.value("select count(*) from attempts where at >= ? and right = 1 and source in ('own', 'theme', 'quiet') and lesson is null", task["at"])
    done = min(done, task["target"])
    if done != task["done"]:
        store.set("homework", task["id"], done=done)
    return done


def check(store: Store, task: dict) -> Fact:
    """What is true about it, for the start of the next lesson."""
    done, target = progress(store, task), task["target"]
    if task["kind"] == "game":
        foe = EVERYONE[json.loads(task["data"])["foe"]].name
        g = store.row("select result from games where result is not null and lesson is null and started >= ? and foe = ? order by id limit 1", task["at"], json.loads(task["data"])["foe"])
        text = f"The homework was a game with {foe}, and you {'won it' if g['result'] == 'won' else 'lost it' if g['result'] == 'lost' else 'drew it'}." if g else f"The homework was a game with {foe}. It has not been played yet."
    else:
        text = f"The homework was {number(target)} positions" + (f", and you solved {'all of them' if done == target else number(done)}." if done else ". They are still waiting for you.")
    return Fact("homework", "memory", text, 0, data={"done": done, "target": target})
