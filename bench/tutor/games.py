"""Natural games: Maia-3 at about 800 plays itself, Stockfish marks where it goes wrong.

    python -m bench.tutor.games 25 --seed 1 --out part1.jsonl

One line per game, with all moves and every serious mistake. The simulated students get their past and their present from here.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
from pathlib import Path

import chess

from luft.board.judge import judge
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.home import MODELS
from luft.tutor import diagnosis, moments

NODES = 25_000  # enough to notice a mistake; `judge` then looks properly


async def one(rng: random.Random, people: People, analyst: Analyst, level: int = 800, most: int = 90) -> dict:
    board, mistakes, slipped, curve = chess.Board(), [], {True: -99, False: -99}, []
    before = (await analyst.lines(board, 1, NODES))[0].win
    while not board.is_game_over(claim_draw=True) and board.ply() < most:
        curve.append(round(before if board.turn else 100 - before))
        policy = people.policy(board, level + rng.choice((-50, 0, 50)), level)
        likely = {m: x for m, x in policy.items() if x > 0.03} or policy
        move = rng.choices(list(likely), list(likely.values()))[0]
        side, was = board.turn, board.copy()
        board.push(move)
        if board.is_game_over():
            break
        now = (await analyst.lines(board, 1, NODES))[0].win
        if before - (100 - now) >= 11:
            v = await judge(analyst, was, move)
            if v.is_mistake and not moments.decided(v):
                setback = was.ply() - slipped[side] <= 4
                mistakes.append({"at": was.ply(), "move": move.uci(), "you": chess.COLOR_NAMES[side], "before": round(v.win_before), "after": round(v.win_after), "idea": v.idea.id, "kind": v.kind, "gain": v.idea.gain,
                                 "better": v.best[0].moves[0].uci(), "reply": v.reply.moves[0].uci() if v.reply.moves else None, "signs": sorted(diagnosis.signs(v, setback)), "setback": setback})
            slipped[side] = was.ply()
        before = now
    return {"moves": [m.uci() for m in board.move_stack], "result": board.result(claim_draw=True), "curve": curve, "mistakes": mistakes}


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("games", type=int)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--level", type=int, default=800)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    rng, people = random.Random(a.seed), People(MODELS / "maia3_23m.onnx", threads=1)
    async with Analyst(slots=1) as analyst:
        with Path(a.out).open("a") as f:
            for _ in range(a.games):
                f.write(json.dumps(await one(rng, people, analyst, a.level)) + "\n")
                f.flush()


asyncio.run(main())
