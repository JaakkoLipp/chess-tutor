"""Engine answers from a file: the tests of the truth layer need no engine and always see the same lines.

  python tests/replay.py     records them again. Needed when judge() starts to ask the engine something new; takes minutes.
"""

from __future__ import annotations

import asyncio
import csv
import gzip
import json
import os
import random
from pathlib import Path

import chess

from luft.board.judge import judge
from luft.board.model import Line, Verdict

FILE = Path(__file__).parent / "data" / "engine_lines.json.gz"
BENCH = Path(__file__).parents[1] / "bench"
DEV, GAMES = BENCH / "chess" / "dev.csv", BENCH / "tutor" / "games.jsonl"
PUZZLES = 320
KEEP = 14  # half moves of a line that are worth storing


def key(board: chess.Board, n: int, only: tuple = ()) -> str:
    return " ".join([str(n), board.fen(), *(m.uci() for m in only)])


class Replay:
    """Answers like luft.engine.stockfish.Analyst, but only what was recorded."""

    def __init__(self) -> None:
        with gzip.open(FILE, "rt") as f:
            self.answers = json.load(f)

    async def lines(self, board: chess.Board, n: int = 3, nodes: int | None = None, only: tuple = ()) -> tuple[Line, ...]:
        if board.is_game_over():
            return ()
        found = self.answers.get(key(board, n, only))
        if found is None:
            raise LookupError(f"not recorded: {key(board, n, only)}. Run python tests/replay.py")
        return tuple(Line(tuple(map(chess.Move.from_uci, moves.split())), cp, mate) for moves, cp, mate in found)

    async def best(self, board: chess.Board, nodes: int | None = None) -> Line | None:
        lines = await self.lines(board, 1, nodes)
        return lines[0] if lines else None


class Recorder:
    """Passes every question on to a real engine and writes the answers down."""

    def __init__(self, analyst) -> None:
        self.analyst, self.answers = analyst, {}

    async def lines(self, board: chess.Board, n: int = 3, nodes: int | None = None, only: tuple = ()) -> tuple[Line, ...]:
        lines = tuple(Line(line.moves[:KEEP], line.cp, line.mate) for line in await self.analyst.lines(board, n, nodes, only))
        if lines:
            self.answers[key(board, n, only)] = [[" ".join(m.uci() for m in line.moves), line.cp, line.mate] for line in lines]
        return lines

    best = Replay.best


def puzzles() -> list[tuple[chess.Board, chess.Move, set[str]]]:
    """Positions with the mistake that was played in them, and the Lichess tags of the puzzle that followed."""
    rows = sorted(csv.DictReader(open(DEV)), key=lambda r: r["id"])
    random.Random(7).shuffle(rows)
    return [(chess.Board(r["fen"]), chess.Move.from_uci(r["moves"].split()[0]), set(r["themes"].split())) for r in rows[:PUZZLES]]


def quiet() -> list[tuple[chess.Board, chess.Move]]:
    """Mistakes from whole games in which nothing falls."""
    out = []
    for g in map(json.loads, GAMES.read_text().splitlines()):
        for m in g["mistakes"]:
            if m["idea"] == "quiet":
                board = chess.Board()
                for uci in g["moves"][: m["at"]]:
                    board.push_uci(uci)
                out.append((board, chess.Move.from_uci(m["move"])))
    return out


def verdicts(positions=None) -> list[Verdict]:
    async def run() -> list[Verdict]:
        replay = Replay()
        return [await judge(replay, board, move) for board, move, *_ in positions or puzzles()]

    return asyncio.run(run())


async def record(analyst) -> None:
    recorder = Recorder(analyst)
    await asyncio.gather(*(judge(recorder, board, move) for board, move, *_ in (*puzzles(), *quiet())))
    FILE.parent.mkdir(exist_ok=True)
    with gzip.GzipFile(FILE, "wb", mtime=0) as f:
        f.write(json.dumps(recorder.answers, sort_keys=True).encode())


async def main() -> None:
    from luft.engine.stockfish import Analyst

    async with Analyst(slots=os.cpu_count() or 2) as analyst:
        await record(analyst)


if __name__ == "__main__":
    asyncio.run(main())
