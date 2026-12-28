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
