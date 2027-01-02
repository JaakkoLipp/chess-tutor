"""How a blow became possible: the piece that moved had been protecting something, or it opened a line, or the threat had been
there all along. It answers "how did I get into this?", and it is what two mistakes can have in common, however different the
positions look. Everything here is geometry, on the position before the student's move and the one after it.
"""

from __future__ import annotations

from dataclasses import dataclass

import chess

from luft.board.motifs import exchange
from luft.board.words import say

_SLIDERS = (chess.BISHOP, chess.ROOK, chess.QUEEN)

# {mover}: the piece the student moved. {striker}: the one that hits. {victim}: what it takes on {land}. {second}: what it hits from there. {last}: the opponent's move before that.
SAYS: dict[str, tuple[str, ...]] = {
    "left": (
        "Your {mover} had been protecting your {victim} on {land}.",
        "!king|The {mover} you moved had been protecting your {victim} on {land}.",
        "Until that move, your {mover} was protecting your {victim} on {land}.",
        "Your {mover} had a job on {start}: it was protecting your {victim} on {land}.",
        "From {start} your {mover} had been protecting {land}.",
    ),
    "left_square": (
        "Your {mover} had been covering {land}.",
        "Until that move, your {mover} was covering {land}.",
        "Your {mover} had a job on {start}: it was covering {land}.",
        "From {start} your {mover} had been covering {land}.",
    ),
    "opened": (
        "Your {mover} had been standing in the way.",
        "Until that move, your {mover} was standing in between.",
        "Your {mover} on {start} had been blocking that line.",
        "That line was closed as long as your {mover} stood on {start}.",
    ),
    "opened_to": (
        "Your {mover} on {start} had been shielding your {second}.",
        "From {start} your {mover} had been shielding your {second}.",
        "Until that move, your {mover} was standing between {land} and your {second}.",
        "The way from {land} to your {second} was closed as long as your {mover} stood on {start}.",
    ),
    "into": (
        "{Foe}'s {striker} was already looking at {land} before you went there.",
        "It was covering {land} before your {mover} got there.",
        "Your {mover} went to a square that was already covered.",
        "{Foe}'s {striker} had been looking at {land} before you moved.",
    ),
    "into_guard": (
        "It was protecting {land} before you took there.",
        "The {taken} you took there had a protector, {foe}'s {striker}.",
        "{Foe}'s {striker} had been protecting that {taken}.",
        "So the {taken} on {land} was not alone: the {striker} was protecting it.",
    ),
    "made": (
        "{Last} had made that possible.",
        "Before {last} that was not possible.",
        "That had only been possible since {last}.",
        "{Foe}'s last move was {last}. Since then it had been possible.",
        "That came with {foe}'s last move, {last}.",
    ),
    "before": (
        "That was possible before your move, too.",
        "It could do that before your move already.",
        "That was there before you moved.",
        "Your move did not change that: it was possible before, too.",
    ),
    "paired": (
        "Before your move there was only one of them to hit.",
        "Only one of them was in reach before your {mover} moved.",
    ),
}


@dataclass(frozen=True)
class Cause:
    kind: str  # a key of SAYS
    words: dict[str, str]
    proof: list[list]


def cause(board: chess.Board, move: chess.Move, blow: chess.Move, targets: tuple[chess.Square, ...] = ()) -> Cause | None:
    """`board`: before the student's move, with the moves that led to it if they are known. `targets`: what the blow is after,
    when it does not simply take something."""
    you, start, to, land, by = board.turn, move.from_square, move.to_square, blow.to_square, blow.from_square
    after = board.copy()
    after.push(move)
    if after.is_en_passant(blow) or after.color_at(by) == you:
        return None
    victim, striker, name = after.piece_type_at(land), after.piece_type_at(by), chess.square_name
    words = {"mover": chess.piece_name(board.piece_type_at(start)), "start": name(start), "striker": chess.piece_name(striker), "land": name(land),
             "victim": chess.piece_name(victim) if victim else "", "taken": chess.piece_name(board.piece_type_at(to)) if board.piece_type_at(to) else ""}

    def found(kind: str, *proof: tuple) -> Cause:
        return Cause(kind, words, [["before", *p] for p in proof])

    if land != to and board.piece_at(land) == after.piece_at(land) and land in board.attacks(start) and not board.is_pinned(you, start) and land not in after.attacks(to):
        return found("left" if victim else "left_square", ("guards" if victim else "covers", name(start), name(land)))
    if board.piece_at(by) != after.piece_at(by):
        return None
    if striker in _SLIDERS and chess.between(by, land) & chess.BB_SQUARES[start]:
        return found("opened", ("between", name(by), name(start), name(land)))
    for t in targets if striker in _SLIDERS and len(targets) == 2 else ():  # from there it hits two things, and to one of them the way was closed
        if t not in (land, to) and after.piece_type_at(t) not in (None, chess.KING) and chess.between(land, t) & chess.BB_SQUARES[start] and not chess.between(land, t) & after.occupied:
            words["second"] = chess.piece_name(after.piece_type_at(t))
            return found("opened_to", ("between", name(land), name(start), name(t)))
    if land == to:
        if land not in board.attacks(by):
            return None
        return found("into_guard" if words["taken"] else "into", ("guards" if words["taken"] else "covers", name(by), name(land)))
    turned = _turned(board)
    if turned is None or blow not in turned.legal_moves:
        return None
    if len(targets) == 2 and to in targets:
        turned.push(blow)
        old = [start if t == to else t for t in targets]
        return found("paired", ("one_of_them", blow.uci(), *map(name, old))) if sum(turned.color_at(t) == you and t in turned.attacks(land) for t in old) == 1 else None
    if any(board.piece_at(t) != after.piece_at(t) for t in (land, *targets)):
        return None
    if victim and exchange(turned, land, not you) <= 0:
        return None
    if board.move_stack:
        earlier = board.copy()
        earlier.pop()
        if blow not in earlier.legal_moves or earlier.piece_at(land) != board.piece_at(land):
            last = board.move_stack[-1]
            words["last"] = "castling" if earlier.is_castling(last) else say(earlier, last).split(",")[0]
            return found("made", ("standing", board.fen(), blow.uci()), ("not_before", earlier.fen(), blow.uci()))
    return found("before", ("standing", board.fen(), blow.uci()))


def _turned(board: chess.Board) -> chess.Board | None:
    """The same position with the other side to move, if that can be."""
    if board.is_check():
        return None
    turned = board.copy(stack=False)
    turned.push(chess.Move.null())
    return turned
