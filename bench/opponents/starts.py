"""Find the positions the visitors bring along: level, human, and with their speciality in the air.

    python -m bench.opponents.starts --out part.json [--part 0/3] [--minutes 6] [--who gardener,fencer]
    python -m bench.opponents.starts --out part.json --puzzles --who locksmith
    python -m bench.opponents.starts --merge part*.json [--who locksmith]     writes luft/opponents/starts.json

Two Maia-3 players of the student's level play from the beginning. Positions on the way that are level for Stockfish and
fit a visitor's trade are played on a few times, the visitor against such a player, and the ones where the trade really
comes up most often are kept. Not if the game tends to be over after a few moves: a visitor comes for a game, not for a
trick. In the file the visitor always has Black; for a student who wants Black the board is turned round.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import random
import time
from pathlib import Path

import chess

from luft.board.model import VALUE
from luft.board.motifs import find_idea
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.home import MODELS
from luft.opponents.play import SPECIALITY, features, weigh
from luft.opponents.roster import VISITORS

LEVEL = 850
FILE = Path(__file__).parents[2] / "luft/opponents/starts.json"
KEEP = 12


def _loose(b: chess.Board, side: chess.Color) -> int:
    return sum(p.color == side and p.piece_type not in (chess.PAWN, chess.KING) and not b.is_attacked_by(side, s) for s, p in b.piece_map().items())


def _shut_in(b: chess.Board, side: chess.Color) -> bool:
    k, up = b.king(side), 8 if side else -8
    front = [k + up + d for d in (-1, 0, 1) if 0 <= chess.square_file(k) + d <= 7]
    return chess.square_rank(k) == (0 if side else 7) and all(b.color_at(s) == side for s in front)


def fits(b: chess.Board, who: str) -> bool:
    """Is it the kind of position in which this visitor's trade can come up? The student is White, the visitor Black."""
    pieces = chess.popcount(b.occupied & ~b.pawns & ~b.kings)
    count = lambda kind: len(b.pieces(kind, chess.BLACK))  # noqa: E731
    match who:
        case "locksmith":
            return _shut_in(b, chess.WHITE) and count(chess.ROOK) == 2 and pieces <= 10 and any(not b.pawns & f for f in chess.BB_FILES)
        case "magpie":
            return pieces >= 9 and _loose(b, chess.WHITE) >= 2
        case "juggler":
            return pieces >= 8 and count(chess.KNIGHT) >= 1 and b.fullmove_number >= 7
        case "tailor":
            return pieces >= 9 and count(chess.BISHOP) >= 1 and b.fullmove_number >= 5
        case "fencer":
            return pieces <= 9 and count(chess.BISHOP) + count(chess.QUEEN) + count(chess.ROOK) >= 2 and len(b.pieces(chess.QUEEN, chess.WHITE)) + len(b.pieces(chess.ROOK, chess.WHITE)) >= 2
        case "whisperer":
            return pieces >= 8 and b.fullmove_number >= 8
        case "accountant":
            both = sum(p.color == chess.WHITE and len(b.attackers(chess.BLACK, s)) >= 1 and b.is_attacked_by(chess.WHITE, s) for s, p in b.piece_map().items() if p.piece_type != chess.KING)
            return pieces >= 9 and both >= 3
        case "auctioneer":
            return pieces >= 9 and sum(b.is_capture(m) for m in b.legal_moves) >= 4
        case "gardener":
            return pieces <= 4 and chess.popcount(b.pawns) >= 6 and sum(VALUE[p.piece_type] for p in b.piece_map().values() if p.piece_type not in (chess.PAWN, chess.KING)) <= 14
    return False


async def comes_up(b: chess.Board, p, analyst: Analyst, people: People, rng: random.Random, games: int = 2, plies: int = 14) -> float:
    """How often does it happen from here? A trap that is set counts one, a chance that is there to be taken counts one and a half."""
    total = 0.0
    for _ in range(games):
        g = b.copy(stack=False)
        for _ in range(plies):
            if g.is_game_over():
                break
            if g.turn == chess.WHITE:
                odds = people.policy(g, LEVEL, LEVEL)
                g.push(rng.choices(list(odds), list(odds.values()))[0])
                continue
            now = find_idea(g, (await analyst.lines(g, 1, 40_000))[0])
            total += 1.5 * (now.id in SPECIALITY[p.attacks] and now.gain >= 1)
            w = await weigh(p, LEVEL, g, people, analyst, LEVEL)
            move = rng.choices(list(w.weights), list(w.weights.values()))[0]
            total += w.traps.get(move) is not None
            total += 0.3 * (p.id == "tailor") * features(g, move).get("pins", 0)
            g.push(move)
    return total / games


async def lasts(b: chess.Board, p, analyst: Analyst, people: People, rng: random.Random, games: int = 3, plies: int = 16) -> float:
    """In how many of a few games is it still open who wins after eight moves each?"""
    still = 0
    for _ in range(games):
        g = b.copy(stack=False)
        for _ in range(plies):
            if g.is_game_over():
                break
            odds = people.policy(g, LEVEL, LEVEL) if g.turn == chess.WHITE else (await weigh(p, LEVEL, g, people, analyst, LEVEL)).weights
            g.push(rng.choices(list(odds), list(odds.values()))[0])
        still += not g.is_game_over() and 8 < (await analyst.lines(g, 1, 40_000))[0].win < 92
    return still / games


async def search(part: int, of: int, minutes: float, out: str, who: str = "") -> None:
    rng, people = random.Random(part * 7 + 1 + len(who)), People(MODELS / "maia3_23m.onnx", threads=1)
    mine, end = [p for p in VISITORS if p.id in who.split(",")] if who else VISITORS[part::of], time.time() + 60 * minutes
    found: dict[str, list] = {p.id: [] for p in mine}
    seen = set()
    async with Analyst(slots=1) as analyst:
        while time.time() < end:
            b, taken = chess.Board(), set()
            while not b.is_game_over(claim_draw=True) and b.ply() < 110 and time.time() < end:
                odds = people.policy(b, LEVEL, LEVEL)
                b.push(rng.choices(list(odds), list(odds.values()))[0])
                if b.ply() < 8 or b.is_check() or b.is_game_over():
                    continue
                for side in (chess.WHITE, chess.BLACK):
                    view = b.copy(stack=False) if side else b.mirror()
                    for p in sorted(mine, key=lambda p: len(found[p.id])):
                        if (p.id, side) in taken or p.id in {x for x, _ in taken} or not fits(view, p.id) or view.board_fen() in seen or len(found[p.id]) > min(map(len, found.values())) + 6:
                            continue
                        win = (await analyst.lines(view, 1, 80_000))[0].win
                        if not 44 <= (win if view.turn else 100 - win) <= 57:
                            continue
                        taken.add((p.id, side))
                        seen.add(view.board_fen())
                        found[p.id].append([round(await comes_up(view, p, analyst, people, rng), 2), view.fen()])
                        break
    Path(out).write_text(json.dumps(found))
    print({k: (len(v), sorted((x for x, _ in v), reverse=True)[:KEEP]) for k, v in found.items()})


TAGS = {"locksmith": "backRankMate", "fencer": "skewer", "tailor": "pin", "juggler": "fork", "magpie": "hangingPiece", "gardener": "endgame"}


async def from_puzzles(who: str, minutes: float, out: str) -> None:
    """The moment before somebody of the student's level went wrong, from the tuning pool of the chess test: a level position
    out of a real game in which the visitor's trade is in the air."""
    p, rng, people = next(p for p in VISITORS if p.id == who), random.Random(5), People(MODELS / "maia3_23m.onnx", threads=1)
    rows = [r for r in csv.DictReader((Path(__file__).parents[1] / "chess/dev.csv").open()) if TAGS[who] in (r["tag"], *r["themes"].split())]
    rng.shuffle(rows)
    found, end = [], time.time() + 60 * minutes
    async with Analyst(slots=1) as analyst:
        for r in rows:
            b = chess.Board(r["fen"])
            view = b.copy(stack=False) if b.turn else b.mirror()
            if time.time() > end or len(found) >= 3 * KEEP:
                break
            if view.is_check() or (not fits(view, who) if who == "gardener" else chess.popcount(view.occupied & ~view.pawns & ~view.kings) < 5) or not 43 <= (await analyst.lines(view, 1, 80_000))[0].win <= 60:
                continue
            found.append([round(await comes_up(view, p, analyst, people, rng), 2), view.fen()])
    Path(out).write_text(json.dumps({who: found}))
    print({who: (len(found), sorted((x for x, _ in found), reverse=True)[:KEEP])})


async def merge(files: list[str], who: str = "") -> None:
    everything: dict[str, list] = {}
    for f in files:
        for k, v in json.loads(Path(f).read_text()).items():
            everything.setdefault(k, []).extend(v)
    people, best = People(MODELS / "maia3_23m.onnx", threads=1), json.loads(FILE.read_text()) if who else {}
    async with Analyst(slots=4) as analyst:

        async def choose(p) -> None:
            kept, rng = [], random.Random(3)
            for score, fen in sorted(everything.get(p.id, []), reverse=True):
                # A position in which it never came up is only worth keeping when there are too few others.
                if len(kept) >= KEEP or score == 0 and len(kept) >= 8:
                    break
                if (share := await lasts(chess.Board(fen), p, analyst, people, rng)) >= 0.6:
                    kept.append((score, share, fen))
            best[p.id] = [fen for *_, fen in kept]
            print(p.id, len(everything.get(p.id, [])), [score for score, *_ in kept], flush=True)

        await asyncio.gather(*(choose(p) for p in VISITORS if not who or p.id in who.split(",")))
    FILE.write_text(json.dumps(dict(sorted(best.items())), indent=1) + "\n")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--out", default="starts.part.json")
    a.add_argument("--part", default="0/1")
    a.add_argument("--minutes", type=float, default=6)
    a.add_argument("--who", default="", help="only these visitors")
    a.add_argument("--puzzles", action="store_true", help="look in the tuning pool of the chess test, for one visitor (--who)")
    a.add_argument("--merge", nargs="*")
    args = a.parse_args()
    if args.merge:
        asyncio.run(merge(args.merge, args.who))
    elif args.puzzles:
        asyncio.run(from_puzzles(args.who, args.minutes, args.out))
    else:
        asyncio.run(search(*map(int, args.part.split("/")), args.minutes, args.out, args.who))
