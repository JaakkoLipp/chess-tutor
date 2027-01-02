"""An independent look at what Maren said in the chess test. Shares no code with luft/board/claims.py, on purpose.

It reads the plain statements people make about a board (a piece on a square, who takes what, check, mate, material) and looks
for a position in which they are true: before the move, after it, or along the line that was shown. It also looks for
anything in a first hint that would give the answer away.
"""

from __future__ import annotations

import re

import chess

PIECE = {"king": 6, "queen": 5, "rook": 4, "bishop": 3, "knight": 2, "pawn": 1}
NAMES = {"rosa": "Rosa", "pekka": "Pekka", "ines": "Ines", "kwame": "Kwame", "anton": "Anton", "leila": "Leila"}
P = "(king|queen|rook|bishop|knight|pawn)"
SQ = "([a-h][1-8])"


def boards(r: dict) -> list[chess.Board]:
    """Every position the talk can be about: before, after, along the reply, and along the better move."""
    before = chess.Board(r["fen"])
    after = before.copy()
    after.push_uci(r["first"])
    out = [before, after]
    b = after.copy()
    for uci in r["reply"]:
        b = b.copy()
        b.push_uci(uci)
        out.append(b)
    b = before.copy()
    for uci in r["best"]:
        b = b.copy()
        b.push_uci(uci)
        out.append(b)
    return out


def _owner(word: str, you: chess.Color, foe: str) -> chess.Color | None:
    word = word.lower()
    if word == "your":
        return you
    if word in ("her", "his", "their", "the opponent's", "your opponent's", f"{foe.lower()}'s"):
        return not you
    return {"white's": chess.WHITE, "black's": chess.BLACK, "white": chess.WHITE, "black": chess.BLACK}.get(word)


def false_statements(text: str, bs: list[chess.Board], you: chess.Color, foe: str) -> list[str]:
    """`bs` are all positions the talk can be about; a statement is fine when it is true in one of them."""
    out = []
    t = text.replace("’", "'")
    whose = rf"(your opponent's|the opponent's|your|her|his|their|white's|black's|white|black|{foe}'s)?"
    # that there is no such piece on a square is a statement as well
    denied = rf"\bno {P}(?: of (yours|hers|his|theirs|{foe}'s))? on {SQ}\b"
    for m in re.finditer(denied, t, re.I):
        kind, sq = PIECE[m.group(1).lower()], chess.parse_square(m.group(3))
        colour = None if not m.group(2) else you if m.group(2).lower() == "yours" else not you
        if all((p := b.piece_at(sq)) and p.piece_type == kind and (colour is None or p.color == colour) for b in bs):
            out.append(f"there is one: {m.group(0)}")
    t = re.sub(denied, " ", t, flags=re.I)
    # a piece on a square
    for m in re.finditer(rf"\b{whose}\s*(?:own |last |other |only )?{P} (?:on|from|at) {SQ}\b", t, re.I):
        colour, kind, sq = _owner(m.group(1) or "", you, foe), PIECE[m.group(2).lower()], chess.parse_square(m.group(3))
        if not any((p := b.piece_at(sq)) and p.piece_type == kind and (colour is None or p.color == colour) for b in bs):
            out.append(f"no {m.group(0)}")
    # somebody takes something on a square
    for m in re.finditer(rf"\btak(?:es|e|ing) {whose}\s*(?:the )?{P} on {SQ}\b", t, re.I):
        kind, sq = PIECE[m.group(2).lower()], chess.parse_square(m.group(3))
        if not any(b.piece_at(sq) and b.piece_at(sq).piece_type == kind and (b.is_attacked_by(True, sq) or b.is_attacked_by(False, sq)) for b in bs):
            out.append(f"nothing takes: {m.group(0)}")
    for m in re.finditer(rf"\b{P} (?:takes|to|goes to|lands on|comes to|jumps to|on) {SQ}\b", t, re.I):
        kind, sq = PIECE[m.group(1).lower()], chess.parse_square(m.group(2))
        here = any((p := b.piece_at(sq)) and p.piece_type == kind for b in bs)
        could = any(mv.to_square == sq and b.piece_type_at(mv.from_square) == kind for b in bs for side in (b, _other(b)) if side for mv in side.legal_moves)
        if not (here or could):
            out.append(f"impossible: {m.group(0)}")
    if m := re.search(r"\bmate in (one|two|three|four|five|\d)\b", t, re.I):
        n = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}.get(m.group(1).lower()) or int(m.group(1))
        if not any(_forced(b.copy(stack=False), n) for b in bs):
            out.append(f"not proven: {m.group(0)}")
    elif re.search(r"\b(?:check)?mate\b", t, re.I) and not re.search(r"\b(?:no|not|isn't|without|stop|avoid|prevents?|against|threat\w*|net)\b", t, re.I) and not any(b.is_checkmate() for b in bs) and not any(_mates(b) for b in bs):
        out.append("no mate anywhere")
    for m in re.finditer(r"\b(?:down|lost|lose|loses|up|win|wins|won) (?:a|the|your|her|his) (?:whole )?(queen|rook|bishop|knight|pawn|piece)\b", t, re.I):
        word = m.group(1).lower()
        if re.search(r"\b(?:nobody|no one|neither|without|not|never)\b", t[: m.start()][-30:], re.I) or m.group(0).lower().startswith("up ") and re.search(r"\bpick(?:s|ed|ing)? $", t[: m.start()], re.I):
            continue  # "when you picked up the knight" is about a hand
        kinds = {2, 3} if word == "piece" else {PIECE[word]}
        gone = {k for k in range(1, 6) for a in bs for b in bs if a.ply() == b.ply() - 1 and any(len(b.pieces(k, c)) < len(a.pieces(k, c)) for c in (True, False))}
        if not kinds & gone:
            out.append(f"nothing like that is taken: {m.group(0)}")
    return out


def _other(b: chess.Board) -> chess.Board | None:
    if b.is_check():
        return None
    c = b.copy(stack=False)
    c.push(chess.Move.null())
    return c


def _mates(b: chess.Board) -> bool:
    for m in b.legal_moves:
        b.push(m)
        mate = b.is_checkmate()
        b.pop()
        if mate:
            return True
    return False


def _forced(b: chess.Board, n: int) -> bool:
    """A proof of mate in n: checks at every move, and in the last two moves quiet moves as well. Every reply is looked at."""
    moves = [m for m in b.legal_moves if n <= 2 or b.gives_check(m)]
    for m in sorted(moves, key=b.gives_check, reverse=True):
        b.push(m)
        replies = [] if n == 1 and not b.is_checkmate() else list(b.legal_moves)
        won = b.is_checkmate()
        if not won and n > 1 and replies:
            won = True
            for r in replies:
                b.push(r)
                won = _forced(b, n - 1)
                b.pop()
                if not won:
                    break
        b.pop()
        if won:
            return True
    return False


def leaks(text: str, r: dict) -> list[str]:
    """Does a first hint contain the punishing move or the better one, in whole or in telling parts?"""
    out, t = [], text.lower().replace("’", "'")
    before = chess.Board(r["fen"])
    after = before.copy()
    after.push_uci(r["first"])
    for board, uci, what in ((after, r["reply"][0] if r["reply"] else None, "the reply"), (after, r["second"], "the reply"), (before, r["best"][0], "the better move")):
        if not uci:
            continue
        move = chess.Move.from_uci(uci)
        kind = chess.piece_name(board.piece_type_at(move.from_square) or 1)
        to, start = chess.square_name(move.to_square), chess.square_name(move.from_square)
        if to in t:
            out.append(f"names {to}, the square of {what}")
        if start in t and start != r["first"][2:4]:
            out.append(f"names {start}, where {what} starts")
        foe = NAMES[r["foe"]].lower()
        owner = rf"(?:her|his|their|{foe}'s|the opponent's|your opponent's|enemy)" if what == "the reply" else "your"
        if what == "the reply" and re.search(rf"\b{owner} {kind}\b", t) or re.search(rf"\b{kind} (?:takes|to|check|could take|can take)\b", t):
            out.append(f"names the {kind} that plays {what}")
    return out


def look(r: dict) -> dict:
    first = next((s for s in r["said"] if s["act"] == "hint1"), None)
    return {"leaks": [(first["text"], why) for why in leaks(first["text"], r)] if first else [], "false": [(s["act"], s["text"], why) for s in (*r["said"], *r["alarm_said"]) for why in false_statements(s["text"], boards(r), chess.Board(r["fen"]).turn, NAMES[r["foe"]])]}
