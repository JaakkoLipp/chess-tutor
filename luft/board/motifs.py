"""Which idea makes a line work: a fork, a pin, a piece nobody protects, ...

A line is an engine line that starts with the side that profits from it, here called the attacker. First we find the
harvest, the move that brings the profit home. Then we ask why that was possible, and put the answers in the order a coach
would give them. Pure functions over python-chess, no engine.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property

import chess

from luft.board.model import MATE_GAIN, VALUE, Idea, Line

PIECES = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)
HORIZON = 9  # half moves; what an engine line does later has little to do with why the first move was strong
LONGEST_MATE = 5  # moves; a longer mate is explained by what it wins on the way

# ---------------------------------------------------------------- counting


def material(board: chess.Board, colour: chess.Color) -> int:
    """How many pawns' worth `colour` is ahead."""
    return sum(
        VALUE[kind] * (chess.popcount(board.pieces_mask(kind, colour)) - chess.popcount(board.pieces_mask(kind, not colour)))
        for kind in PIECES[:-1]
    )


def _next_taker(board: chess.Board, square: chess.Square, side: chess.Color, occupied: chess.Bitboard) -> chess.Square | None:
    """The cheapest piece of `side` that may take on `square`. Pinned pieces stay out, the king takes only what is free."""
    takers = board.attackers_mask(side, square, occupied) & occupied
    for kind in PIECES:
        for frm in chess.scan_forward(takers & board.pieces_mask(kind, side)):
            if kind == chess.KING:
                if board.attackers_mask(not side, square, occupied) & occupied & ~chess.BB_SQUARES[square]:
                    continue
            elif not board.pin_mask(side, frm) & chess.BB_SQUARES[square]:
                continue
            return frm
    return None


def exchange(board: chess.Board, square: chess.Square, by: chess.Color, first: chess.Square | None = None) -> int:
    """What `by` wins by starting to take on `square` when both sides may stop at any time (static exchange evaluation).

    With `first` the first capture is forced to come from that square, and the answer can be negative.
    Checks elsewhere on the board are ignored, so it can be asked for either side in any position.
    """
    if board.piece_type_at(square) is None:
        return 0
    occupied, side, last_rank = board.occupied, by, chess.BB_BACKRANKS & chess.BB_SQUARES[square]
    standing, wins, taker = VALUE[board.piece_type_at(square)], [], first
    while True:
        if taker is None:
            taker = _next_taker(board, square, side, occupied)
        if taker is None:
            break
        kind = board.piece_type_at(taker)
        crowned = kind == chess.PAWN and last_rank
        wins.append(standing + (VALUE[chess.QUEEN] - 1 if crowned else 0))
        standing = VALUE[chess.QUEEN if crowned else kind]
        occupied &= ~chess.BB_SQUARES[taker]
        side, taker = not side, None
    total = 0
    for i, won in reversed(list(enumerate(wins))):
        total = won - total
        if i or first is None:
            total = max(0, total)
    return total


def takers(board: chess.Board, square: chess.Square, side: chess.Color) -> chess.SquareSet:
    """The pieces of `side` that could take on `square`: pinned ones only along their pin, the king only if it is safe."""
    out = chess.SquareSet()
    for frm in board.attackers(side, square):
        if board.piece_type_at(frm) == chess.KING:
            if board.attackers_mask(not side, square, board.occupied & ~chess.BB_SQUARES[frm]) & ~chess.BB_SQUARES[square]:
                continue
        elif not board.pin_mask(side, frm) & chess.BB_SQUARES[square]:
            continue
        out.add(frm)
    return out


@dataclass(frozen=True)
class Pin:
    pinned: chess.Square
    by: chess.Square
    king: chess.Square


def pins(board: chess.Board, side: chess.Color) -> list[Pin]:
    """Pieces of `side` that may not leave a line because their king stands behind them."""
    king = board.king(side)
    out = []
    if king is None:
        return out
    for square in board.occupied_co[side] and chess.SquareSet(board.occupied_co[side]):
        line = board.pin_mask(side, square)
        if square != king and line != chess.BB_ALL:
            by = next(s for s in chess.SquareSet(line & board.occupied_co[not side]) if square in chess.SquareSet.between(s, king)
                      and board.piece_type_at(s) in SLIDERS and not (chess.between(s, king) & board.occupied & ~chess.BB_SQUARES[square]))
            out.append(Pin(square, by, king))
    return out


# ---------------------------------------------------------------- a line, played out


class Walk:
    """Every position of a line, and what the attacker has won after each move."""

    def __init__(self, board: chess.Board, line: Line):
        self.me, self.moves = board.turn, line.moves
        self.mate = line.mate if line.mate and line.mate > 0 else None
        self.boards = [board.copy(stack=1)]
        for move in line.moves:
            after = self.boards[-1].copy(stack=False)
            after.push(move)
            self.boards.append(after)
        start = material(board, self.me)
        self.won = [material(b, self.me) - start for b in self.boards]

    @cached_property
    def mated(self) -> bool:
        return bool(self.moves) and self.boards[-1].is_checkmate() and self.boards[-1].turn != self.me

    def kept(self, ply: int) -> int:
        """What is left of the profit after the attacker's move `ply` when the line, or the next capture, has answered."""
        after = self.won[ply + 1 : ply + 6]
        if len(after) > 2:
            return min(after)
        return min(after) - biggest_threat(self.boards[ply + 1], not self.me)


def biggest_threat(board: chess.Board, side: chess.Color) -> int:
    """The most `side` can win with one exchange."""
    return max((exchange(board, s, side) for s in chess.SquareSet(board.occupied_co[not side] & ~board.kings)), default=0)


@dataclass(frozen=True)
class Harvest:
    ply: int  # index of the move that brings it home
    gain: int


def harvest(walk: Walk) -> Harvest | None:
    """The move that brings the main profit home: mate, or the capture after which the attacker stays ahead."""
    if walk.mated and (len(walk.moves) + 1) // 2 <= LONGEST_MATE:
        return Harvest(len(walk.moves) - 1, MATE_GAIN)
    best = None
    for ply in range(0, min(len(walk.moves), HORIZON), 2):
        gain = walk.kept(ply)
        if gain < 1:
            continue
        if best is None or (gain >= best.gain + 2 and best.gain < 3):
            best = Harvest(ply, gain)
    return best


# ---------------------------------------------------------------- the ideas


def _fork_targets(board: chess.Board, square: chess.Square) -> tuple[chess.Square, ...]:
    """What the piece on `square` attacks that hurts: the king, a bigger piece, or a piece without enough protection."""
    side = board.color_at(square)
    kind = board.piece_type_at(square)
    line = board.pin_mask(side, square)
    out = []
    for t in chess.SquareSet(board.attacks_mask(square) & board.occupied_co[not side] & line):
        victim = board.piece_type_at(t)
        if victim == chess.KING or (victim != chess.PAWN and (VALUE[victim] > VALUE[kind] or exchange(board, t, side, first=square) > 0)):
            out.append(t)
    return tuple(sorted(out, key=lambda t: -VALUE[board.piece_type_at(t)]))


def _forks(w: Walk, h: Harvest) -> Iterator[Idea]:
    for ply in range(0, h.ply + 1, 2):
        square, after = w.moves[ply].to_square, w.boards[ply + 1]
        if after.piece_type_at(square) == chess.KING or (ply == h.ply and h.gain >= MATE_GAIN):
            continue
        if exchange(after, square, not w.me) > 0:
            continue
        targets = _fork_targets(after, square)
        if len(targets) > 1:
            yield Idea("fork", ply, square, targets, h.gain)


def _skewers(w: Walk, h: Harvest) -> Iterator[Idea]:
    for ply in range(2, h.ply + 1, 2):
        move, stepped = w.moves[ply], w.moves[ply - 1]
        before = w.boards[ply]
        victim = before.piece_type_at(move.to_square)
        if victim is None or before.piece_type_at(move.from_square) not in SLIDERS:
            continue
        if stepped.to_square == move.to_square or stepped.from_square not in chess.SquareSet.between(move.from_square, move.to_square):
            continue
        front = w.boards[ply - 1].piece_type_at(stepped.from_square)
        if VALUE[front] > VALUE[victim]:
            yield Idea("skewer", ply - 2, move.from_square, (stepped.from_square, move.to_square), h.gain)


def _backrank(w: Walk, h: Harvest) -> Iterator[Idea]:
    if h.gain < MATE_GAIN:
        return
    end = w.boards[h.ply + 1]
    king = end.king(not w.me)
    edge = 0 if not w.me == chess.WHITE else 7
    if chess.square_rank(king) != edge:
        return
    checkers = [s for s in end.checkers() if chess.square_rank(s) == edge]
    ahead = chess.BB_KING_ATTACKS[king] & chess.BB_RANKS[edge + (1 if edge == 0 else -1)]
    if checkers and ahead & ~end.occupied_co[not w.me] == 0:
        yield Idea("backrank", h.ply, checkers[0], (king,), h.gain)


def _pins(w: Walk, h: Harvest) -> Iterator[Idea]:
    for ply in range(0, h.ply + 1, 2):
        after, square = w.boards[ply + 1], w.moves[ply].to_square
        for pin in pins(after, not w.me):
            # The pinned piece could take the piece that just moved, if it were allowed to.
            if square in after.attacks(pin.pinned) and not after.pin_mask(not w.me, pin.pinned) & chess.BB_SQUARES[square]:
                yield Idea("pin", ply, pin.by, (pin.pinned, pin.king), h.gain)
            # The pinned piece itself falls.
            elif exchange(after, pin.pinned, w.me) > 0 and pin.by in after.attackers(w.me, pin.pinned):
                yield Idea("pin", ply, pin.by, (pin.pinned, pin.king), h.gain)


def _loose(w: Walk, h: Harvest) -> Iterator[Idea]:
    move, start = w.moves[0], w.boards[0]
    if start.is_capture(move) and start.piece_type_at(move.to_square) and exchange(start, move.to_square, w.me, first=move.from_square) > 0:
        yield Idea("loose", 0, move.to_square, (move.to_square,), h.gain)


def _mate(w: Walk, h: Harvest) -> Iterator[Idea]:
    if h.gain >= MATE_GAIN:
        yield Idea("mate", h.ply, w.moves[h.ply].to_square, (w.boards[h.ply + 1].king(not w.me),), h.gain)


def ranked_ideas(board: chess.Board, line: Line) -> list[Idea]:
    walk = Walk(board, line)
    h = harvest(walk)
    if h is None:
        return [Idea("quiet", 0, line.moves[0].to_square if line.moves else None)]
    out = []
    for find in (_backrank, _loose, _pins, _skewers, _forks, _mate):
        out.extend(find(walk, h))
    return out or [Idea("quiet", 0, line.moves[0].to_square, (), h.gain)]


def find_idea(board: chess.Board, line: Line) -> Idea:
    return ranked_ideas(board, line)[0]
