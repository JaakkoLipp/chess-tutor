"""Do the opponents play like people? Each one plays a few games against a plain 800-rated Maia-3.

    python -m bench.opponents.run --games 2 [--only rosa,magpie] [--part 0/3]

Reported for each: how much win chance a move costs on average (next to a plain Maia-3 of the same rating in the same
positions), how many of their blunders almost nobody of their rating would make (should be none), how often their
trademark shows, and for visitors how many traps of their own kind they set, next to the same positions without a style.
"""

from __future__ import annotations

import argparse
import asyncio
import random
from dataclasses import replace

import chess

from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.home import MODELS
from luft.opponents.play import choose, features, hope
from luft.opponents.roster import EVERYONE, Person

LEVEL = 800
TRADEMARK = {"pekka": "capture", "rosa": "queen_early", "tomasz": "threat", "ines": "quiet", "kwame": "trade", "birgit": "knight", "anton": "quiet", "leila": "king_hunt", "sorin": "restrict"}


async def lost(analyst: Analyst, board: chess.Board, move: chess.Move) -> float:
    best = (await analyst.lines(board, 1, 60_000))[0]
    return 0.0 if best.moves[0] == move else max(0.0, best.win - (await analyst.lines(board, 1, 60_000, only=(move,)))[0].win)


async def watch(p: Person, games: int, analyst: Analyst, people: People) -> dict:
    rng, rating = random.Random(p.id), p.rating or LEVEL + 60
    plain = replace(p, style={}, openings=(), attacks=None)
    mark = TRADEMARK.get(p.id)
    t = {"moves": 0, "cost": 0.0, "plain cost": 0.0, "blunders": 0, "absurd": 0, "mark": 0.0, "plain mark": 0.0, "traps": 0, "plain traps": 0}
    for g in range(games):
        board, side = chess.Board(), chess.WHITE if g % 2 else chess.BLACK
        while not board.is_game_over(claim_draw=True) and board.ply() < 90:
            if board.turn != side:
                odds = people.policy(board, LEVEL, rating)
                board.push(rng.choices(list(odds), list(odds.values()))[0])
                continue
            c = await choose(p, rating, board, people, analyst, rng, LEVEL)
            cost = await lost(analyst, board, c.move)
            t["moves"] += 1
            t["cost"] += cost
            t["blunders"] += cost >= 15
            t["absurd"] += cost >= 25 and c.share < 0.1
            t["traps"] += c.trap is not None
            if board.ply() % 3 == 0:  # the same positions without the character, on every third move
                other = await choose(plain, rating, board, people, analyst, rng, LEVEL)
                t["plain cost"] += 3 * await lost(analyst, board, other.move)
                after = board.copy(stack=False)
                after.push(other.move)
                t["plain traps"] += 3 * (p.visitor and await hope(after, p, analyst) is not None)
                if mark:
                    t["plain mark"] += 3 * features(board, other.move).get(mark, 0)
            if mark:
                t["mark"] += features(board, c.move).get(mark, 0)
            board.push(c.move)
    n = max(1, t["moves"])
    out = {"moves": n, "cost": round(t["cost"] / n, 1), "plain": round(t["plain cost"] / n, 1), "blunders per 100": round(100 * t["blunders"] / n, 1), "absurd": t["absurd"]}
    if mark:
        out[mark] = f"{100 * t['mark'] / n:.0f} against {100 * t['plain mark'] / n:.0f}"
    if p.visitor:
        out["traps per 100"] = f"{100 * t['traps'] / n:.0f} against {100 * t['plain traps'] / n:.0f}"
    return out


async def main() -> None:
    a = argparse.ArgumentParser()
    a.add_argument("--games", type=int, default=2)
    a.add_argument("--only", default="")
    a.add_argument("--part", default="0/1")
    a = a.parse_args()
    i, of = map(int, a.part.split("/"))
    chosen = [p for p in EVERYONE.values() if not a.only or p.id in a.only.split(",")][i::of]
    people = People(MODELS / "maia3_23m.onnx", threads=1)
    async with Analyst(slots=1) as analyst:
        for p in chosen:
            print(f"{p.name:16}", await watch(p, a.games, analyst, people), flush=True)


asyncio.run(main())
