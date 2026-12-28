"""Build luft/lessons/positions.csv.gz from a selection of the Lichess puzzle database (CC0).

    python tools/positions.py app.csv        columns: id, fen, moves, rating, themes, url

Keeps a few hundred puzzles per skill and marks those whose first position is calm: nothing to win, several sound moves,
and one natural move that goes wrong. The 300 puzzles of the chess test are left out, so practice never shows them.
"""

from __future__ import annotations

import asyncio
import csv
import gzip
import random
import sys
from pathlib import Path

import chess

from luft.board.motifs import find_idea
from luft.engine.stockfish import Analyst

ROOT = Path(__file__).parent.parent
SKILLS = (("backRankMate", "backrank"), ("skewer", "skewer"), ("pin", "pin"), ("discoveredAttack", "discovered"), ("trappedPiece", "trapped"), ("fork", "fork"),
          ("mateIn1", "mate"), ("mateIn2", "mate"), ("hangingPiece", "loose"), ("deflection", "defender"), ("capturingDefender", "defender"), ("pawnEndgame", "endgame"), ("rookEndgame", "endgame"))
PER_SKILL, CALM = 260, 420


async def calm(analyst: Analyst, fen: str, blunder: str) -> bool:
    b = chess.Board(fen)
    lines = await analyst.lines(b, 4, 90_000)
    if len(lines) < 4 or abs((lines[0].cp if lines[0].cp is not None else 9999)) > 150:
        return False
    return lines[0].win - lines[3].win < 5 and find_idea(b, lines[0]).id == "quiet" and lines[0].moves[0] != chess.Move.from_uci(blunder)


async def main(source: str) -> None:
    rng = random.Random(7)
    test = {r["id"] for name in ("open", "hidden") for r in csv.DictReader(open(ROOT / f"bench/chess/{name}.csv"))}
    rows = [r for r in csv.DictReader(open(source)) if r["id"] not in test]
    rng.shuffle(rows)
    chosen: dict[str, dict] = {}
    for tag, skill in SKILLS:
        have = sum(r["skill"] == skill for r in chosen.values())
        for r in rows:
            if have >= PER_SKILL:
                break
            if tag in r["themes"].split() and r["id"] not in chosen:
                chosen[r["id"]] = {"id": r["id"], "fen": r["fen"], "moves": r["moves"], "rating": r["rating"], "skill": skill, "even": "0"}
                have += 1
    async with Analyst(slots=2) as analyst:
        found, gate = 0, asyncio.Semaphore(2)

        async def look(r):
            nonlocal found
            if found >= CALM:
                return
            async with gate:
                if await calm(analyst, r["fen"], r["moves"].split()[0]):
                    r["even"], found = "1", found + 1

        middle = [r for r in chosen.values() if 8 <= int(r["fen"].split()[-1]) <= 40]
        await asyncio.gather(*(look(r) for r in middle))
    out = ROOT / "luft/lessons/positions.csv.gz"
    with gzip.open(out, "wt", newline="") as f:
        w = csv.DictWriter(f, ["id", "fen", "moves", "rating", "skill", "even"])
        w.writeheader()
        w.writerows(sorted(chosen.values(), key=lambda r: r["id"]))
    print(f"{len(chosen)} positions, {found} calm ones, {out.stat().st_size // 1024} KB")


asyncio.run(main(sys.argv[1]))
