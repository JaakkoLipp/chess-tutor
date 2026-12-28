"""What an opening is called. The names come from github.com/lichess-org/chess-openings (public domain, CC0).

    python -m luft.board.openings a.tsv b.tsv c.tsv d.tsv e.tsv     writes luft/assets/openings.tsv again
"""

from __future__ import annotations

import sys
from functools import cache
from pathlib import Path

import chess
import chess.polyglot

FILE = Path(__file__).parents[1] / "assets" / "openings.tsv"


@cache
def _book() -> dict[str, str]:
    return dict(line.split("\t") for line in FILE.read_text().splitlines())


def _key(board: chess.Board) -> str:
    return f"{chess.polyglot.zobrist_hash(board):016x}"


def name(board: chess.Board) -> tuple[str, bool] | None:
    """The opening of this game, and whether the position on the board still belongs to it. None when it has no name, or when
    the game did not begin at the beginning."""
    if board.root() != chess.Board():
        return None
    b, now = board.copy(), True
    while b.move_stack:
        if found := _book().get(_key(b)):
            return found, now
        b.pop()
        now = False
    return None


def said(opening: str) -> str:
    """"Italian Game: Giuoco Piano, Main Line" -> "the Italian Game, Giuoco Piano"."""
    family, _, line = opening.partition(": ")
    line = line.split(", ")[0]
    article = "" if "'s " in family and not family.startswith(("King's", "Queen's")) else "the "
    return f"{article}{family}, {line}" if line else f"{article}{family}"


def _build(files: list[str]) -> None:
    out = {}
    for f in files:
        for row in Path(f).read_text().splitlines()[1:]:
            _, title, moves = row.split("\t")
            board = chess.Board()
            for san in (w for w in moves.split() if not w.endswith(".")):
                board.push_san(san)
            out[_key(board)] = title.replace("Defense", "Defence")
    FILE.write_text("".join(f"{k}\t{v}\n" for k, v in sorted(out.items())))


if __name__ == "__main__":
    _build(sys.argv[1:])
