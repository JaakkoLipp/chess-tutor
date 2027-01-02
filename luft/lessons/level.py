"""How strong is the student? Which rating explains the moves they really play?

Maia-3 says how likely each move is at each rating. Multiplied over many moves that gives a level, without waiting for wins
and losses. Old moves fade slowly, so the estimate follows the student as they improve.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

import chess
import numpy as np

from luft.engine.maia import People
from luft.store.db import Store

RATINGS = [500, 600, 700, 800, 900, 1000, 1150, 1300, 1500, 1750, 2000]
FADE = 0.994  # per move; about 170 moves of memory
TRUST = 0.7  # moves of one game are not independent


@dataclass(frozen=True)
class Level:
    rating: int
    give: int  # give or take
    moves: int


def _prior(start: int) -> np.ndarray:
    return -((np.array(RATINGS) - start) ** 2) / (2 * 220.0**2)


def read(store: Store) -> Level:
    saved = store.get("level", {})
    logs = np.array(saved.get("logs", [0.0] * len(RATINGS))) + _prior(store.get("start_rating", 800))
    p = np.exp(logs - logs.max())
    p /= p.sum()
    r = np.array(RATINGS)
    mean = float((p * r).sum())
    return Level(round(mean), round(float(np.sqrt((p * (r - mean) ** 2).sum()))), saved.get("moves", 0))


async def learn(store: Store, people: People, board: chess.Board, move: chess.Move, foe: int) -> None:
    """One more move the student has played. Openings and forced moves say little and are skipped."""
    if board.ply() < 6 or board.legal_moves.count() < 4:
        return
    moves, p = await asyncio.to_thread(people.by_rating, board, RATINGS, foe)
    likely = np.log(np.maximum(p[:, moves.index(move)], 0.003))
    saved = store.get("level", {})
    logs = np.array(saved.get("logs", [0.0] * len(RATINGS))) * FADE + TRUST * (likely - likely.max())
    store.put("level", {"logs": [round(float(x), 4) for x in logs], "moves": saved.get("moves", 0) + 1})


def settle(store: Store) -> Level:
    """After a game the estimate becomes the working level, in small steps so that one odd game does not shake it."""
    level, now = read(store), store.get("rating", 800)
    if level.moves >= 12:
        new = round(now + max(-80, min(80, level.rating - now)))
        store.put("rating", new)
        store.put("levels", [*store.get("levels", []), {"at": store.stamp(), "level": new}][-200:])
    return level
