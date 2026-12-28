"""Positions for practice from the Lichess puzzle database (CC0), a small selection that ships with Luft.

A puzzle starts one move before the trick, with the side that is about to go wrong. That gives two kinds of positions: after
that move there is something to win, and before it there is nothing to win and something to avoid.
"""

from __future__ import annotations

import csv
import gzip
from functools import lru_cache
from pathlib import Path

import chess

from luft.store.db import Store

FILE = Path(__file__).with_name("positions.csv.gz")


@lru_cache(maxsize=1)
def _load() -> list[dict]:
    if not FILE.exists():
        return []
    with gzip.open(FILE, "rt", newline="") as f:
        return [{**r, "rating": int(r["rating"])} for r in csv.DictReader(f)]


def _seen(store: Store) -> set[str]:
    return {r["ref"] for r in store.rows("select distinct ref from attempts where source in ('theme', 'quiet')")}


def themed(store: Store, skill: str, rating: int, n: int) -> list[dict]:
    """Positions with something to win that needs this skill, near the student's level, none of them seen before."""
    seen = _seen(store)
    pool = sorted((r for r in _load() if r["skill"] == skill and r["id"] not in seen), key=lambda r: abs(r["rating"] - rating))[: 8 * n]
    out = []
    for r in pool[:: max(1, len(pool) // n)][:n] if pool else []:
        b = chess.Board(r["fen"])
        b.push_uci(r["moves"].split()[0])
        out.append({"id": r["id"], "fen": b.fen(), "rating": r["rating"], "moves": r["moves"].split()[1:], "skill": skill})
    return out


def quiet(store: Store, rating: int, n: int) -> list[dict]:
    """Positions where nothing can be won and one natural move would lose something."""
    seen = _seen(store)
    pool = sorted((r for r in _load() if r["id"] not in seen and r["even"] == "1"), key=lambda r: abs(r["rating"] - rating))[: 12 * n]
    step = max(1, len(pool) // max(1, n))
    return [{"id": r["id"], "fen": r["fen"], "rating": r["rating"], "avoid": r["moves"].split()[0]} for r in pool[5::step][:n]]
