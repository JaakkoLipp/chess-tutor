"""The same idea with fewer pieces, made from the student's own position.

Taking pieces off a board changes who is winning, so the engine and the motif code have to agree every time that the same
move is still clearly the best one, and for the same reason.
"""

from __future__ import annotations

import time
import zlib
from collections.abc import Iterable
from dataclasses import dataclass

import chess

from luft.board.judge import follow
from luft.board.model import MATE_GAIN, VALUE, Idea, Line
from luft.board.motifs import find_idea, material, payoff
from luft.board.words import number

QUICK = 20_000  # nodes for a first look
SURE = 100_000  # nodes before anything is shown to the student
CLEARLY = 20.0  # win chance the key move must be ahead of the second best
FEW, MOST = 7, 9  # stop removing at FEW pieces, give up above MOST
SECONDS = 1.6


@dataclass(frozen=True)
class Simple:
    fen: str
    line: Line
    idea: Idea
    removed: tuple[chess.Square, ...]
    caption: str  # one true sentence that does not give the move away

    @property
    def turn(self) -> chess.Color:
        """Who is to move, and has the idea."""
        return chess.Board(self.fen).turn


async def simplify(analyst, board: chess.Board, line: Line, idea: Idea) -> Simple | None:
    """`board` is the position in which `line` starts, `idea` what makes it work. None when the position cannot be reduced."""
    if idea.id == "quiet" or not line.moves:
        return None
    lab = _Lab(analyst, board, line, idea)
    small = await lab.shrink()
    if small is None or chess.popcount(small.occupied) > MOST:
        return None
    sure = await lab.same(small, SURE)
    if sure is None:
        return None
    gone = tuple(chess.scan_forward(board.occupied & ~small.occupied))
    return Simple(small.fen(), sure, find_idea(small, sure), gone, _caption(small, gone))


def library(idea: str, turn: chess.Color, n: int = 0) -> Simple:
    """A small position with this idea from our own collection, for when the student's position cannot be reduced.

    It is not their position (`removed` is empty), so do not say it is. A different `n` gives a different position.
    """
    placed, moves = _LIBRARY[idea][n % len(_LIBRARY[idea])]
    board, steps = chess.Board(f"{placed} w - - 0 1"), [chess.Move.from_uci(uci) for uci in moves.split()]
    if turn == chess.BLACK:
        board = board.mirror()
        steps = [chess.Move(chess.square_mirror(m.from_square), chess.square_mirror(m.to_square), m.promotion) for m in steps]
    end = board.copy(stack=False)
    for move in steps:
        end.push(move)
    line = Line(tuple(steps), mate=(len(steps) + 1) // 2) if end.is_checkmate() else Line(tuple(steps), WON)
    return Simple(board.fen(), line, find_idea(board, line), (), _LIBRARY_CAPTIONS[n % len(_LIBRARY_CAPTIONS)])


def _caption(small: chess.Board, gone: tuple[chess.Square, ...]) -> str:
    n = number(chess.popcount(small.occupied))
    options = (
        f"The same idea, with only {n} pieces left on the board.",
        f"This is the same position with {number(len(gone))} piece{'s' if len(gone) > 1 else ''} taken away, and the idea is still there.",
        f"{n.capitalize()} pieces are enough to show the same idea.",
    )
    return options[zlib.crc32(small.fen().encode()) % len(options)]


class _Lab:
    """Tries out smaller positions until the time is up."""

    def __init__(self, analyst, board: chess.Board, line: Line, idea: Idea):
        self.analyst, self.line, self.idea = analyst, line, idea
        self.board = board.copy(stack=False)
        self.me = board.turn
        self.until = time.monotonic() + SECONDS
        self.core = _core(self.board, line, idea)
        self.seen: set[int] = set()

    async def same(self, small: chess.Board, nodes: int) -> Line | None:
        """The line that shows the idea in the small position, if it is still the same idea and clearly the best move."""
        lines = await self.analyst.lines(small, 2, nodes)
        if not lines or lines[0].moves[0] != self.line.moves[0]:
            return None
        if len(lines) > 1:
            if self.idea.gain >= MATE_GAIN:
                if not lines[0].mate or lines[0].mate < 0 or (lines[1].mate or 0) > 0:
                    return None
            elif lines[0].win - lines[1].win < CLEARLY:
                return None
        line = await follow(self.analyst, small, lines[0], nodes)
        now = find_idea(small, line)
        same = now.id == self.idea.id and now.ply == self.idea.ply and set(now.targets) == set(self.idea.targets)
        return line if same else None

    async def works(self, keep: int) -> chess.Board | None:
        """The position with only the pieces in `keep`, if it is sound and still shows the idea."""
        if keep in self.seen or time.monotonic() > self.until:
            return None
        self.seen.add(keep)
        small = _without(self.board, self.board.occupied & ~keep)
        if small is None:
            return None
        return small if await self.same(small, QUICK) else None

    async def shrink(self) -> chess.Board | None:
        # First guess: only what takes part, and some of the other pieces so that the idea decides the game.
        for keep in self._guesses():
            if small := await self.works(keep):
                return await self._polish(small)
        # Otherwise take pieces away in bunches, half as many whenever it does not work any more.
        best = self.board
        others = self._by_use(self.board.occupied & ~self.core)
        size = len(others)
        while others and time.monotonic() < self.until and chess.popcount(best.occupied) > FEW:
            size = max(1, size // 2)
            left: list[chess.Square] = []
            for i in range(0, len(others), size):
                bunch = others[i : i + size]
                if small := await self.works(best.occupied & ~_mask(bunch)):
                    best = small
                else:
                    left += bunch
            if size == 1 and len(left) == len(others):
                break
            others = left
        return best if best is not self.board else None

    async def _polish(self, small: chess.Board) -> chess.Board:
        """Every piece that can still go makes it easier to see."""
        for square in self._by_use(small.occupied & ~self.core):
            if chess.popcount(small.occupied) <= FEW:
                break
            small = await self.works(small.occupied & ~chess.BB_SQUARES[square]) or small
        return small

    def _by_use(self, pieces: chess.Bitboard) -> list[chess.Square]:
        """Big pieces first: they distract most. Among equals the ones far from the action."""
        spot = self.line.moves[self.idea.ply].to_square
        return sorted(chess.scan_forward(pieces), key=lambda s: (-VALUE[self.board.piece_type_at(s)], -chess.square_distance(s, spot)))

    def _guesses(self) -> Iterable[chess.Bitboard]:
        """The core, balanced so that the attacker is not winning before the idea and is winning after it."""
        gain = min(self.idea.gain, VALUE[chess.QUEEN])
        core = _without(self.board, self.board.occupied & ~self.core, check=False)
        others = self._by_use(self.board.occupied & ~self.core)[::-1]  # pawns first
        for target in (0, -1, -gain // 2, 1 - gain, -gain):
            keep, ahead = self.core, material(core, self.me)
            for square in others:
                value = VALUE[self.board.piece_type_at(square)]
                mine = self.board.color_at(square) == self.me
                if (ahead > target and not mine and ahead - value >= target - 1) or (ahead < target and mine and ahead + value <= target + 1):
                    keep |= chess.BB_SQUARES[square]
                    ahead += value if mine else -value
            yield keep


def _core(board: chess.Board, line: Line, idea: Idea) -> chess.Bitboard:
    """The kings and every piece that moves, falls, or is hit while the idea unfolds."""
    core, b, came_from = board.kings, board.copy(stack=False), {}
    for ply, move in enumerate(line.moves[: payoff(board, line, idea) + 1]):
        for square in (move.from_square, move.to_square):
            if b.piece_at(square):
                core |= chess.BB_SQUARES[came_from.get(square, square)]
        came_from[move.to_square] = came_from.pop(move.from_square, move.from_square)
        b.push(move)
        if ply == idea.ply:
            for square in (*idea.targets, *([idea.by] if idea.by is not None else [])):
                if b.piece_at(square):
                    core |= chess.BB_SQUARES[came_from.get(square, square)]
    return core & board.occupied


def _mask(squares: Iterable[chess.Square]) -> chess.Bitboard:
    out = chess.BB_EMPTY
    for square in squares:
        out |= chess.BB_SQUARES[square]
    return out


def _without(board: chess.Board, gone: chess.Bitboard, check: bool = True) -> chess.Board | None:
    """The board without these pieces. None if nobody could have got there: a king left in check, or a new check."""
    small = board.copy(stack=False)
    for square in chess.scan_forward(gone):
        small.remove_piece_at(square)
    small.castling_rights = small.clean_castling_rights()
    small.halfmove_clock, small.fullmove_number = 0, 1
    if check and (not small.is_valid() or small.is_check() != board.is_check()):
        return None
    return small


# ---------------------------------------------------------------- the collection

WON = 500  # centipawns; every line in the collection wins, and no other move does
_LIBRARY_CAPTIONS = (
    "This is another position, a small one, with the same kind of idea in it.",
    "A different position with only a few pieces, and the same kind of idea.",
    "Not your game this time, but the same kind of idea with fewer pieces.",
)
# White to move. Each one started as a position from a real game and went through simplify() above. The line ends where the
# idea has paid off. tests/test_simplify.py checks all of them with the engine.
_LIBRARY: dict[str, tuple[tuple[str, str], ...]] = {
    "loose": (
        ("5k2/5pp1/1p6/3n4/2B5/8/8/5K2", "c4d5"),
        ("5k2/8/1p2p3/3p4/8/b3K3/8/1N6", "b1a3"),
        ("3r2k1/5pp1/4p3/Q7/8/8/8/6K1", "a5d8"),
        ("6k1/8/8/8/8/8/3P1PPb/6K1", "g1h2"),
    ),
    "fork": (
        ("5r1k/8/8/8/5N2/6P1/5PK1/8", "f4g6 h8g8 g6f8"),
        ("3q3k/5p2/7b/4P1N1/8/8/8/6K1", "g5f7 h8g7 f7d8"),
        ("8/1b3k2/2p1p3/8/8/8/8/3R2K1", "d1d7 f7f6 d7b7"),
        ("2b1k3/2p5/8/2bp4/8/3Q4/8/4K3", "d3b5 e8d8 b5c5"),
    ),
    "pin": (
        ("6k1/8/8/3r4/B7/8/1P4P1/6K1", "a4b3 g8f8 b3d5"),
        ("5k2/8/3q4/8/Q1p5/3p4/3B4/6K1", "d2b4 f8e7 b4d6"),
        ("8/7k/4q2p/8/4N2R/6P1/6K1/8", "e4g5 h7g7 g5e6"),
    ),
    "skewer": (
        ("8/2k3r1/2p5/1p1p4/8/8/Q7/7K", "a2a7 c7d8 a7g7"),
        ("8/8/8/7R/1K6/P7/2q2k2/8", "h5h2 f2e3 h2c2"),
        ("8/5B2/8/8/4kPKP/3r4/8/8", "f7g6 e4d5 g6d3"),
        ("8/8/6R1/8/8/2r2k2/5P2/6K1", "g6g3 f3e4 g3c3"),
    ),
    "backrank": (
        ("r6k/6pp/8/4R3/8/8/8/4R1K1", "e5e8 a8e8 e1e8"),
        ("6k1/5ppp/8/3r1Q2/8/8/7K/8", "f5c8 d5d8 c8d8"),
        ("3r2k1/5ppp/8/8/8/8/4r3/3R2K1", "d1d8 e2e8 d8e8"),
        ("7k/1p3rpp/8/8/8/8/8/3R2K1", "d1d8 f7f8 d8f8"),
    ),
    "mate": (
        ("3qk3/5p2/8/7Q/2B5/8/8/2K5", "h5f7"),
        ("5r1k/1p4pp/7N/8/8/1Q6/8/2K5", "b3g8 f8g8 h6f7"),
        ("k3r3/3R4/B7/R7/8/8/K7/8", "a6b7 a8b8 a5a8"),
        ("k2r4/2Qq4/pP6/8/8/8/8/6K1", "b6b7 a8a7 b7b8q"),
    ),
    "discovered": (
        ("3q2k1/5pp1/8/8/8/3B4/8/3R2K1", "d3h7 g8h7 d1d8"),
        ("6k1/8/8/8/3q4/3B3P/8/2KR4", "d3h7 g8h7 d1d4"),
        ("6k1/5p2/3r4/2pN4/8/8/8/3R2K1", "d5e7 g8f8 d1d6"),
        ("6k1/7p/4p3/8/8/2qBQ3/8/6K1", "d3h7 g8h7 e3c3"),
    ),
    "trapped": (
        ("6k1/5p1q/5Pp1/4P3/8/8/6K1/4R3", "e1h1 h7h1 g2h1"),
        ("8/p6k/6p1/7p/8/4B1Pr/8/6K1", "g1g2 h3g3 g2g3"),
        ("8/1p3k2/8/4Br2/3P1P2/6P1/8/6K1", "g3g4 f5e5 d4e5"),
    ),
    "defender": (
        ("3r2k1/8/3q4/8/5Q2/8/8/4R1K1", "e1e8 d8e8 f4d6"),
        ("2r3k1/8/8/8/4Q3/8/2q5/3R1K2", "d1d8 c8d8 e4c2"),
        ("6k1/4npp1/5q2/8/8/8/1Q6/4R1K1", "b2f6 g7f6 e1e7"),
        ("6k1/5pp1/5n1q/8/3B3Q/8/8/4K3", "h4h6 g7h6 d4f6"),
    ),
    "promotion": (
        ("2R5/2P2k2/8/4K3/1n6/5p2/8/5r2", "c8f8 f7f8 c7c8q"),
        ("8/3P1n2/8/8/2N1kp2/1K6/8/8", "c4d6 f7d6 d7d8q"),
        ("8/6K1/4k3/6PP/6n1/8/8/8", "h5h6 e6f5 h6h7 f5g5 h7h8q"),
        ("8/1N1P1p2/2n5/8/8/1k6/8/5K2", "b7a5 c6a5 d7d8q"),
    ),
}
