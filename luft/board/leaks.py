"""Does a text give away what has to stay secret for now?

Secret facts carry the answer: a move, the squares it touches, the piece that makes it, the piece that suffers, the idea
behind it. A text may name none of these, not even in a question. What the writer was told openly is no secret any more.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator

import chess

from luft.board import words
from luft.board.model import Fact, Names
from luft.board.reading import KINDS, SQUARE, plain, sentences, spoken

# How each idea sounds when somebody names it.
_IDEA = {name: re.compile(pattern) for name, pattern in {
    "loose": r"\bundefended|\bhanging|\bloose\b|\bfor-free|\boutnumbered|\bunderprotected",
    "fork": r"\bfork|\b(?:two|both|several)\b.*\btogether\b|\bdouble attack|\battack\w* (?:two|both|several)\b",
    "pin": r"\bpin(?:s|ned|ning)?\b|\btied to\b|\bnot free to move\b",
    "skewer": r"\bskewer",
    "backrank": r"\bback-rank|\bshut-in|\bedge\b",
    "mate": r"\b(?:with-)?mate",
    "discovered": r"\bdiscover|\bstep\w* (?:aside|away)\b|\bopens? (?:the|a) line",
    "trapped": r"\btrap|\bno-squares",
    "defender": r"\boverload|\bprotector\b|\bonly defender",
    "promotion": r"\bpromot|\bnew queen\b|\bbecom\w+ a queen",
}.items()}
_NOUN = re.compile(r"\b(pawn|knight|bishop|rook|queen|king)\b")
_CHESS = re.compile(r"\b(?:pawn|knight|bishop|rook|queen|king|[a-h](?:x[a-h])?[1-8]|castl\w+|tak(?:e|es|ing)|captur\w+|check|with-check)\b")
_ACTION = re.compile(r"\b(?:mov(?:e|es|ed|ing)|play(?:s|ed)?|go(?:es)?|us(?:e|es|ing)|bring|jump|take|takes|could|instead|better|put|develop|different|other)\b")
_FEW = 3  # words that fit this many moves or fewer point at each of them


def moves_in(value) -> list[chess.Move]:
    """Every move that is stored in a fact's data, whatever it looks like."""
    if isinstance(value, chess.Move):
        return [value]
    if isinstance(value, str):
        return [chess.Move.from_uci(value)] if re.fullmatch("[a-h][1-8][a-h][1-8][qrbn]?", value) else []
    if hasattr(value, "moves"):
        value = value.moves
    if isinstance(value, dict):
        value = value.values()
    return [m for v in value for m in moves_in(v)] if isinstance(value, Iterable) else []


def _told_moves(fact: Fact, now: chess.Board | None) -> Iterator[tuple[chess.Board, chess.Move]]:
    """The moves a fact speaks of, each with the position it is played in. A proof is not spoken."""
    fens = [fen for name in ("before", "from") if isinstance(fen := fact.data.get(name), str) and fen.count("/") == 7]
    start = chess.Board(fens[0]) if fens else chess.Board(fact.fen) if fact.fen else now
    if start is None:
        return
    for name, value in fact.data.items():
        board = start.copy(stack=False)
        for move in moves_in(value) if name not in ("proof", "ask", "whole") else ():
            if not board.is_legal(move):
                break
            yield board.copy(stack=False), move
            board.push(move)


def _named(text: str, names: Names) -> set[tuple[chess.Color | None, int]]:
    """The pieces a text speaks of, as (owner, kind). 'The knight' has no owner."""
    out = set()
    for m in _NOUN.finditer(text):
        before = text[:m.start()].split()[-3:]
        owner = next((names.you if w == "your" else {"white's": True, "black's": False}.get(w, not names.you) for w in reversed(before) if w in ("your", "foe's", "her", "his", "their", "white's", "black's")), None)
        out.add((owner, KINDS[m[1]]))
    return out


def _tells(sentence: str, board: chess.Board, move: chess.Move, names: Names) -> bool:
    """Is this move named, in any wording? 'Can she take it?' is no more than a question; 'can the knight take it?' is the answer."""
    kind = board.piece_type_at(move.from_square)
    if kind == chess.PAWN and re.search(rf"(?<!\w)(?:[a-h]x)?{chess.square_name(move.to_square)}(?:=\w)?[+#]", sentence):  # "e6+": only a pawn move is written like that
        return True
    for m in words.read_moves(sentence, board, names):
        said = sentence[slice(*m.span)]
        by_name = kind in {k for _, k in _named(plain(said, names), names)} or re.search(r"\b[KQRBN][a-hx1-8]|[a-h]x[a-h]|[a-h][1-8][+#=]|[O0]-[O0]|[Cc]astl", sentence)
        if by_name and move in m.own_moves and len({(x.from_square, x.to_square) for x in m.own_moves}) <= _FEW:
            return True
    return False


def given_away(text: str, names: Names, now: chess.Board | None, before: chess.Board | None, cited: tuple[Fact, ...], secret: tuple[Fact, ...]) -> list[tuple[str, str]]:
    """The sentences that tell too much, each with the reason. What a cited fact or the last move has shown is not secret."""
    if not secret:
        return []
    told = [t for f in cited for t in (f.text, *f.data.get("ask", ()), *f.data.get("whole", ()))]
    repeats = {spoken(s, names) for t in told for s in sentences(t)}
    openly = " ".join(plain(t, names) for t in told)
    open_squares = {chess.parse_square(q) for q in SQUARE.findall(openly)} | {s for f in cited for s in (*f.squares, *(x for pair in f.arrows for x in pair))}
    open_pieces, open_moves = _named(openly, names), {m for f in cited for _, m in _told_moves(f, now)}
    if now and before:
        changed = [s for s in chess.SQUARES if before.piece_at(s) != now.piece_at(s)]
        open_squares |= set(changed)
        open_pieces |= {(p.color, p.piece_type) for s in changed if (p := now.piece_at(s))}

    moves, squares, pieces, own, ideas = [], set(), set(), set(), set()
    for fact in secret:
        board = chess.Board(fact.fen) if fact.fen else now
        if fact.kind == "idea" and fact.data.get("idea") in _IDEA:
            ideas.add(fact.data["idea"])
        if fact.kind in ("idea", "danger", "piece"):
            squares |= set(fact.squares)
            pieces |= {(p.color, p.piece_type) for s in fact.squares if board and (p := board.piece_at(s))}
        for at, move in _told_moves(fact, now):
            if move in open_moves:
                continue
            squares.add(move.to_square)
            mover = at.piece_at(move.from_square)
            if fact.kind == "answer":
                squares.add(move.from_square)
                pieces.add((mover.color, mover.piece_type))
            if fact.kind == "better":
                own.add((mover.color, mover.piece_type))
            if fact.kind in ("answer", "better"):
                moves.append((at, move))

    out = []
    for sentence in sentences(text):
        if spoken(sentence, names) in repeats:
            continue
        said = plain(sentence, names)
        named = _named(said, names)

        def points(at: set[tuple[bool, int]], named=named) -> str:
            """The secret piece this sentence speaks of, in the words of the writer."""
            for owner, kind in named:
                if any(k == kind and owner in (None, colour) and not {(colour, kind), (None, kind)} & open_pieces for colour, k in at):
                    return chess.piece_name(kind)
            return ""

        square = next((q for q in SQUARE.findall(said) if chess.parse_square(q) in squares - open_squares), "")
        idea = next((i for i in ideas if _IDEA[i].search(said) and not _IDEA[i].search(openly)), "")
        if square:
            out.append((sentence, f"it gives too much away: do not name {square} yet"))
        elif _CHESS.search(said) and any(_tells(sentence, at, move, names) for at, move in moves):
            out.append((sentence, "it gives too much away: do not speak of that move yet"))
        elif piece := points(pieces) or (_ACTION.search(said) and points(own)):
            out.append((sentence, f"it gives too much away: do not point at the {piece} yet"))
        elif idea:
            out.append((sentence, "it gives too much away: do not name the idea yet"))
    return out[:2]
