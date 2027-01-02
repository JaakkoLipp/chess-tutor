"""What a beginner should see at a glance: own pieces that can be taken, and holes in their own camp.

Both are quiet by design. In an ordinary position nothing hangs and nothing is weak, so nothing is drawn.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess

from luft.board.model import VALUE
from luft.board.motifs import exchange, takers

MOST = 4  # marks at once; with more of them nobody looks at the pieces any more


@dataclass(frozen=True)
class Shape:
    """An arrow. `a` is where it starts, `b` where it points."""

    a: chess.Square
    b: chess.Square
    tone: str = "danger"

    def mark(self) -> dict[str, str]:
        """As the browser wants it, see docs/ARCHITECTURE.md."""
        return {"do": "arrow", "from": chess.square_name(self.a), "to": chess.square_name(self.b), "tone": self.tone}


def threats(board: chess.Board, you: chess.Color) -> list[Shape]:
    """Your pieces that the other side can take with profit, the most expensive loss first. Whose move it is does not matter."""
    foe = not you
    found = []
    for square in chess.scan_forward(board.occupied_co[you] & ~board.kings):
        gain = exchange(board, square, foe)
        if gain > 0:
            # Several pieces may be able to take. Point from the cheapest one that really wins something.
            by = next(a for a in takers(board, square, foe) if exchange(board, square, foe, first=a) == gain)
            found.append((gain, VALUE[board.piece_type_at(square)], Shape(by, square)))
    return [shape for *_, shape in sorted(found, key=lambda f: (-f[0], -f[1], f[2].b))[:MOST]]


def weak_squares(board: chess.Board, you: chess.Color) -> list[chess.Square]:
    """Holes in your camp that matter now: no pawn of yours can ever guard them again, and an enemy piece sits there or can
    settle there with its next move. The worst one first."""
    foe = not you
    officers = board.occupied_co[foe] & ~board.pawns & ~board.kings
    if chess.popcount(officers) < 3:
        return []  # with so few pieces left, squares are weak everywhere and it stops meaning anything
    found = []
    for square in chess.SquareSet(_CAMP[you]):
        if board.color_at(square) == you or _pawn_can_guard(board, square, you):
            continue
        score = _use(board, square, you)
        if score:
            found.append((score, square))
    return [square for _, square in sorted(found, key=lambda f: (-f[0], f[1]))[:MOST]]


# The third and fourth row from your side. No pawn ever guards the first two, so nothing can become weak there.
_CAMP = {chess.WHITE: chess.BB_RANK_3 | chess.BB_RANK_4, chess.BLACK: chess.BB_RANK_6 | chess.BB_RANK_5}


def _pawn_can_guard(board: chess.Board, square: chess.Square, you: chess.Color) -> bool:
    """Is there a pawn of yours on a neighbouring file that has not walked past yet?"""
    file, rank = chess.square_file(square), chess.square_rank(square)
    for pawn in board.pieces(chess.PAWN, you):
        behind = chess.square_rank(pawn) < rank if you == chess.WHITE else chess.square_rank(pawn) > rank
        if behind and abs(chess.square_file(pawn) - file) == 1:
            return True
    return False


def _use(board: chess.Board, square: chess.Square, you: chess.Color) -> float:
    """How much the other side gets out of the square. 0 when nobody can settle there."""
    foe = not you
    guest = board.piece_type_at(square)
    near = chess.square_distance(square, board.king(you)) <= 2
    if guest is None:
        arrive = [a for a in board.attackers(foe, square) if board.piece_type_at(a) in _SETTLERS and _can_stay(board, a, square, foe)]
        if not arrive:
            return 0
        # One lonely visitor in the middle of the board is no reason to draw anything.
        if not near and len(board.attackers(foe, square)) < 2:
            return 0
        guest, here = min((board.piece_type_at(a) for a in arrive), key=VALUE.get), 0
    elif guest in _SETTLERS and exchange(board, square, you) <= 0:
        here = 2
    else:
        return 0
    return 1 + here + 2 * near + (guest in (chess.KNIGHT, chess.BISHOP))


_SETTLERS = (chess.KNIGHT, chess.BISHOP, chess.QUEEN)


def _can_stay(board: chess.Board, a: chess.Square, square: chess.Square, side: chess.Color) -> bool:
    """Could the piece on `a` go to the empty `square` without being lost there?"""
    then = board.copy(stack=False)
    then.turn, then.ep_square = side, None
    move = chess.Move(a, square)
    if move not in then.legal_moves:
        return False
    then.push(move)
    return exchange(then, square, not side) <= 0
