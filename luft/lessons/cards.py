"""The student's own mistakes come back as puzzles after a day, a week and a month.

A card shows the position before the mistake. Right means: any move that is not a mistake, not only the engine's favourite.
Mixed in are positions where nothing is going on, because a real game gives no warning either.
"""

from __future__ import annotations

import random

from luft.store import memory
from luft.store.db import Store

STAGES = (1, 7, 30)  # days


def from_game(store: Store, game: int) -> int:
    """Make cards from the mistakes of a game that has just ended. Returns how many are new."""
    have = {r["fen"] for r in store.rows("select c.fen from cards c join mistakes m on m.id = c.mistake where m.game = ?", game)}
    rows = [m for m in memory.moments(store, game) if m["fen"] not in have]
    for m in rows:
        store.add("cards", mistake=m["id"], fen=m["fen"], idea=m["idea"], answer=m["better"], due=store.stamp(days=STAGES[0]), created=store.stamp())
    return len(rows)


def due(store: Store, limit: int = 8) -> list[dict]:
    return store.rows("select c.*, m.game, m.at, m.played, m.reply, m.kind, g.foe, g.you from cards c left join mistakes m on m.id = c.mistake left join games g on g.id = m.game "
                      "where c.due <= ? and c.stage < ? order by c.due limit ?", store.stamp(), len(STAGES), limit)


def waiting(store: Store) -> int:
    return store.value("select count(*) from cards where due <= ? and stage < ?", store.stamp(), len(STAGES))


def answered(store: Store, card: dict, right: bool, hints: int = 0) -> None:
    """Right moves it on to the next interval; wrong starts it again from one day."""
    stage = card["stage"] + 1 if right and not hints else card["stage"] if right else 0
    days = STAGES[min(stage, len(STAGES) - 1)]
    store.set("cards", card["id"], stage=stage, due=store.stamp(days=days))


def mix(own: list[dict], quiet: list[dict], rng: random.Random, share: float = 0.25) -> list[dict]:
    """About one position in four has no trick in it."""
    n = min(len(quiet), max(1, round(len(own) * share / (1 - share)))) if own else 0
    out = own + rng.sample(quiet, n)
    rng.shuffle(out)
    return out
