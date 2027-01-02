"""What was right about their idea. It is said before what is wrong with it: people listen better once they have been heard.

Only what the board confirms, and only about a reason the student gave. This is no praise.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

import chess

from luft.board.model import VALUE, Names, Verdict
from luft.board.motifs import exchange

_OUT = re.compile(r"\bdevelop\w*|\b(?:out|into the game|active|activate|off the back|first square|still at home)\b", re.I)


def saw_right(v: Verdict) -> bool:
    """Was there really something to deal with? A check, or a piece of theirs that could have been taken with profit, and that has
    left its square or has a protector now. Then it is not true that they were afraid of the wrong thing."""
    b, foe = v.board, not v.board.turn
    if b.is_check():
        return True
    before, after = b.copy(stack=False), b.copy(stack=False)
    before.push(chess.Move.null())
    after.push(v.move)
    return any(exchange(before, s, foe) > 0 and (s == v.move.from_square or exchange(after, s, foe) <= 0) for s in chess.SquareSet(b.occupied_co[b.turn] & ~b.kings))


def credit(v: Verdict, reasons: Iterable[str], names: Names, words: str = "") -> tuple[str, dict[str, str]] | None:
    """(kind of line, its words), see `credit_…` in compose.py. None when the board backs up none of their reasons.
    `words` is what they said: of several pieces under attack, the one they were talking about counts."""
    b, m = v.board, v.move
    after = b.copy(stack=False)
    after.push(m)
    striker = v.reply.moves[0].from_square if v.reply.moves else None  # to name the piece that answers would be a hint
    piece, foe = chess.piece_name(b.piece_type_at(m.from_square)), not b.turn
    for reason in reasons:
        match reason:
            case "had_to" | "fear":
                if b.is_check():
                    return "credit_checked", {}
                if b.is_attacked_by(foe, m.from_square):
                    return "credit_hit", {"piece": piece}
                if helped := [s for s in after.attacks(m.to_square) if after.color_at(s) == b.turn and b.is_attacked_by(foe, s) and after.is_attacked_by(foe, s) and m.from_square not in b.attackers(b.turn, s) and after.piece_type_at(s) != chess.KING]:
                    s = max(helped, key=lambda s: VALUE[after.piece_type_at(s)])
                    return "credit_guards", {"target": f"{chess.piece_name(after.piece_type_at(s))} on {chess.square_name(s)}"}
            case "attack" | "king":
                if after.is_check() and m.to_square in after.checkers() and (too := [s for s in after.attacks(m.to_square) if after.color_at(s) == foe and after.piece_type_at(s) in (chess.QUEEN, chess.ROOK) and s != striker
                                                                                     and VALUE[after.piece_type_at(s)] > VALUE[after.piece_type_at(m.to_square)] and re.search(rf"\b{chess.piece_name(after.piece_type_at(s))}\b|\bfork", words, re.I)]):
                    return "credit_fork", {"piece": chess.piece_name(after.piece_type_at(m.to_square)), "target": chess.piece_name(after.piece_type_at(max(too, key=lambda s: VALUE[after.piece_type_at(s)])))}
                if after.is_check():  # everybody can see a check, and "yes, it is check" is no answer
                    continue
                spoken = {k for k in chess.PIECE_NAMES[1:] if re.search(rf"\b{k}s?\b", words, re.I)} - {piece}
                hits = [s for s in after.attacks(m.to_square) if after.color_at(s) == foe and s != striker and (VALUE[after.piece_type_at(s)] > VALUE[after.piece_type_at(m.to_square)] or not after.is_attacked_by(foe, s))]
                if spoken and not any(chess.piece_name(after.piece_type_at(s)) in spoken for s in hits):
                    continue  # they were after something else
                if reason == "attack" and hits:
                    s = max(hits, key=lambda s: (chess.piece_name(after.piece_type_at(s)) in words.lower(), VALUE[after.piece_type_at(s)]))
                    return "credit_attacks", {"piece": chess.piece_name(after.piece_type_at(m.to_square)), "target": chess.piece_name(after.piece_type_at(s)), "foe": names.foe}
            case "plan":
                if b.is_castling(m):
                    return "credit_castles", {}
                if piece in ("knight", "bishop") and chess.square_rank(m.from_square) == (0 if b.turn else 7) and _OUT.search(words):
                    return "credit_out", {"piece": piece}
        if reason in ("free", "attack", "trade", "took_back") and b.is_capture(m):
            return "credit_takes", {"taken": chess.piece_name(b.piece_type_at(m.to_square) or chess.PAWN)}
    return None
