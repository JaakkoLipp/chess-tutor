"""The positions the visitors bring along: level, from games between people, and with their speciality in the air.
Found and checked by bench/opponents/starts.py. In the file the visitor has Black."""

from __future__ import annotations

import json
import random
from functools import cache
from pathlib import Path

import chess

from luft.store.db import Store


@cache
def everybody() -> dict[str, list[str]]:
    return json.loads(Path(__file__).with_name("starts.json").read_text())


def pick(store: Store, visitor: str, you: chess.Color, rng: random.Random) -> str | None:
    """One they have not played from yet, if there is one left."""
    fens = [f if you == chess.WHITE else chess.Board(f).mirror().fen() for f in everybody().get(visitor, [])]
    seen = {r["start_fen"] for r in store.rows("select start_fen from games where foe=? and start_fen is not null", visitor)}
    return rng.choice([f for f in fens if f not in seen] or fens) if fens else None
