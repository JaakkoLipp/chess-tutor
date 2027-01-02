"""Do the opponents play like people? Each one plays a few games against a plain 800-rated Maia-3.

    python -m bench.opponents.run --games 2 [--only rosa,magpie] [--part 0/3]

Reported for each: how much win chance a move costs on average, how many of their blunders almost nobody of their rating
would make (should be none), and how likely their trademark is, against a plain Maia-3 of the same rating in the same
positions. For visitors, who start from their own positions, also: how likely it is that a move sets a trap of their own kind.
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
from luft.opponents import starts
from luft.opponents.play import features, hope, weigh
from luft.opponents.roster import EVERYONE, Person

LEVEL = 800
TRADEMARK = {"pekka": "capture", "rosa": "queen_early", "tomasz": "threat", "ines": "quiet", "kwame": "trade", "birgit": "knight", "anton": "small_step", "leila": "king_hunt", "sorin": "restrict", "mei": "check",
             "locksmith": "back", "magpie": "attack_loose", "juggler": "double", "tailor": "pins", "fencer": "in_line", "whisperer": "threat", "accountant": "pile", "auctioneer": "threat", "gardener": "trade"}


async def lost(analyst: Analyst, board: chess.Board, move: chess.Move) -> float:
    best = (await analyst.lines(board, 1, 60_000))[0]
    return 0.0 if best.moves[0] == move else max(0.0, best.win - (await analyst.lines(board, 1, 60_000, only=(move,)))[0].win)


async def watch(p: Person, games: int, analyst: Analyst, people: People) -> dict:
    rng, rating = random.Random(p.id), p.rating or LEVEL + 60
    plain = replace(p, style={}, openings=(), attacks=None)
    mark = TRADEMARK[p.id]
    t = dict.fromkeys(("moves", "cost", "blunders", "absurd", "sampled", "mark", "plain mark", "plain cost", "traps", "plain traps"), 0.0)
    expect = lambda w, f: sum(x * f(m) for m, x in w.items()) / sum(w.values())  # noqa: E731
    for g in range(games):
        board, side = chess.Board(), chess.WHITE if g % 2 else chess.BLACK
        if p.visitor:  # they bring a position of their own, with Black for themselves
            board = chess.Board(starts.everybody()[p.id][g % len(starts.everybody()[p.id])])
            board = board.mirror() if side else board
        while not board.is_game_over(claim_draw=True) and len(board.move_stack) < (40 if p.visitor else 80):
            if board.turn != side:
                odds = people.policy(board, LEVEL, rating)
                board.push(rng.choices(list(odds), list(odds.values()))[0])
                continue
            w = await weigh(p, rating, board, people, analyst, LEVEL)
            move = rng.choices(list(w.weights), list(w.weights.values()))[0]
            cost = await lost(analyst, board, move)
            t["moves"] += 1
            t["cost"] += cost
            t["blunders"] += cost >= 15
            t["absurd"] += cost >= 25 and w.odds[move] < 0.1
            if t["moves"] % 3 == 1:  # the same position without the character: what would be likely then?
                other = await weigh(plain, rating, board, people, analyst, LEVEL)
                shows = {m: features(board, m).get(mark, 0) for m in {*w.weights, *other.weights}}
                t["sampled"] += 1
                t["mark"] += expect(w.weights, shows.get)
                t["plain mark"] += expect(other.weights, shows.get)
                t["plain cost"] += await lost(analyst, board, max(other.weights, key=other.weights.get))
                if p.visitor:
                    hopes = {m: w.traps.get(m) is not None for m in w.weights}
                    for m in other.weights.keys() - hopes.keys():
                        after = board.copy(stack=False)
                        after.push(m)
                        hopes[m] = await hope(after, p, analyst) is not None
                    t["traps"] += expect(w.weights, hopes.get)
                    t["plain traps"] += expect(other.weights, hopes.get)
            board.push(move)
    n, k = max(1, t["moves"]), max(1, t["sampled"])
    out = {"moves": int(n), "cost of a move": round(t["cost"] / n, 1), "blunders per 100": round(100 * t["blunders"] / n), "absurd": int(t["absurd"]),
           mark: f"{100 * t['mark'] / k:.0f} against {100 * t['plain mark'] / k:.0f}"}
    if p.visitor:
        out["traps per 100 moves"] = f"{100 * t['traps'] / k:.0f} against {100 * t['plain traps'] / k:.0f}"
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
            print(f"{p.name:16}", ", ".join(f"{k} {v}" for k, v in (await watch(p, a.games, analyst, people)).items()), flush=True)


asyncio.run(main())
