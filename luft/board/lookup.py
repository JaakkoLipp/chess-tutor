"""Questions that a look at the board settles: whose turn is it, can I castle, what attacks my knight, where can it go, is
that check, what is this opening called?

No engine and no language model. The answer is what anybody can count, so it comes at once and it is true. Whether it would
spoil something the student is about to find is for the caller to decide (luft/scenes/ready.py).
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

import chess

from luft.board import openings, words
from luft.board.facts import refused
from luft.board.model import Names
from luft.board.overlay import weak_squares


@dataclass(frozen=True)
class Look:
    text: str
    squares: tuple[chess.Square, ...] = ()  # to ring
    arrows: tuple[tuple[chess.Square, chess.Square], ...] = ()


Answer = Callable[[re.Match, str, chess.Board, Names], Look | None]
OPENS = re.compile(r"^\W*(?:(?:and|but|so|ok|okay|hey|maren|wait|hm+|um+|uh|well|sorry|oh|now|then|please|tell me|say|remind me)[\s,]+)*"
                   r"(?:who|whose|whos|what|whats|which|where|how|is|are|am|can|could|may|do|does|did|has|have|was|will|would|why)\b", re.I)
QUESTION = re.compile(rf"\?\W*$|{OPENS.pattern}", re.I)
# A question has its verb in front: "what does he want". "Whether he can move the queen away" and "how many pieces he has out" are answers.
INVERTED = re.compile(r"\?|(?:^|[.!,] )\W*(?:(?:so|and|but|ok|okay|wait|hm+|then)\W+)*(?:(?:what|which|why|how|where|who|when|whose)(?:'s|s)?(?: (?!(?:he|she|they|i|we|you|it|my|his|her|their|the|that|this)\b)\w+){0,2}?"
                      r" (?:is|are|was|were|do|does|did|can|could|should|would|will|am|has|have)\b|(?:is|are|do|does|did|can|could|should|would|will|am) (?:i|you|he|she|it|they|we|there|this|that|my|his|her|their)\b)", re.I)


def look_up(text: str, board: chess.Board, names: Names) -> Look | None:
    """The answer to a plain question about this position, or None when it is not one."""
    text = " ".join(text.replace("\u2019", "'").split())
    if not QUESTION.search(text):
        return None
    for pattern, answer in _QUESTIONS:
        if (m := pattern.search(text)) and (found := answer(m, text, board, names)):
            return found
    return None


def about_a_game(text: str) -> bool:
    """Does the question need a position to look at? "Can he take my bishop?" does, "how does a bishop move?" does not."""
    text = " ".join(text.replace("\u2019", "'").split())
    return bool(QUESTION.search(text)) and any(p.search(text) and (f in _GAME_ONLY or _THEIR_PIECE.search(text)) for p, f in _QUESTIONS if f in _GAME_ONLY or f in _WITH_A_PIECE)


# -- whose, which, how many ------------------------------------------------------------------------------------------------


def _turn(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    return Look("It is your move." if board.turn == names.you else f"It is {names.foe}'s move.")


def _move_number(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    return Look(f"This is move {words.number(board.fullmove_number)}." if board.move_stack or board.fullmove_number > 1 else "Nobody has moved yet.")


def _last(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    before = board.copy()
    while before.move_stack and before.turn == board.turn == names.you:  # their last move is the one before it is the student's turn
        move = before.pop()
        if before.turn != names.you:
            return Look(f"{_cap(words.say(before, move, names))}.", (), ((move.from_square, move.to_square),))
    return Look(f"{names.foe} has not moved yet.") if not board.move_stack else None


def _count(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    what, who = m.group("what").lower().rstrip("s"), m.group("who").lower()
    if who in ("we", "there"):
        return Look(f"{_cap(_army(board, names.you, names, what))} {_cap(_army(board, not names.you, names, what))}")
    side = names.you if who == "i" else not names.you
    if re.search(r"\b(?:out|developed|in (?:the game|play)|in the middle)\b", text, re.I) and what == "piece":
        minor = (board.knights | board.bishops) & board.occupied_co[side]
        home = minor & (chess.BB_RANK_1 if side else chess.BB_RANK_8)
        n, left = chess.popcount(minor & ~home), chess.popcount(home)
        subject = "You have" if side == names.you else f"{names.foe} has"
        rest = f", and {words.number(left)} still at home" if left else ""
        return Look(f"{subject} {words.number(n)} of the knights and bishops out{rest}.", tuple(chess.SquareSet(minor & ~home)))
    return Look(_cap(_army(board, side, names, what)))


def _army(board: chess.Board, side: chess.Color, names: Names, what: str = "piece") -> str:
    kinds = [k for k in (5, 4, 3, 2, 1) if what == "piece" or chess.piece_name(k) == what]
    have = Counter({k: len(board.pieces(k, side)) for k in kinds})
    listed = words.join(f"{'a' if n == 1 else words.number(n)} {chess.piece_name(k)}{'' if n == 1 else 's'}" for k in kinds if (n := have[k]))
    return f"{'you have' if side == names.you else f'{names.foe} has'} {listed or f'no {what} left' if what != 'piece' else listed or 'only the king'}."


# -- what may be done --------------------------------------------------------------------------------------------------------


def _castle(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    side = names.you if m.group("who").lower() in ("i", "we") else not names.you
    his, he = ("your", "you") if side == names.you else (names.his, names.foe)
    before = board.copy()
    while before.move_stack:
        move = before.pop()
        if before.turn == side and before.is_castling(move):
            return Look(f"{_cap(he)} {'have' if side == names.you else 'has'} castled already.", (board.king(side),))
    b = _as_if(board, side)
    if b is None:
        return Look("Not out of a check.")
    if can := [move for move in b.legal_moves if b.is_castling(move)]:
        where = "on either side" if len(can) == 2 else "on the kingside" if b.is_kingside_castling(can[0]) else "on the queenside"
        return Look(f"Yes, {where}." if board.turn == side else f"As it stands, yes, {where}.")
    king = b.king(side)
    if king != chess.square(4, 0 if side else 7):
        return Look(f"No. {_cap(his)} king has left its first square.", (king,))
    if not b.has_castling_rights(side):
        return Look(f"Not any more. {_cap(his)} king or the rooks have moved before.", (king,))
    for to, right in ((6, b.has_kingside_castling_rights(side)), (2, b.has_queenside_castling_rights(side))):
        if right and (why := refused(b, king, chess.square(to, chess.square_rank(king)), names)):
            return Look(f"Not yet. {why.text}", tuple(why.squares), tuple(why.arrows))
    return None


def _en_passant(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    if not re.search(r"\b(?:can|may|could|now|here|allowed|possible|legal)\b", text, re.I) or re.search(r"\bwhat(?:'s| is)\b", text, re.I):
        return None
    if board.turn == names.you and (move := next((x for x in board.legal_moves if board.is_en_passant(x)), None)):
        return Look(f"Yes, on {chess.square_name(move.to_square)}. Now, or never again: it is only allowed on the very next move.", (), ((move.from_square, move.to_square),))
    return Look("Not at the moment. It is only possible right after a pawn has gone two squares and stopped next to yours.")


def _check(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"Is queen to d2 check?" """
    move = words.definite(words.moves_in(text, [board], names), board)
    if not move:
        return None
    after = board.copy(stack=False)
    if move not in after.legal_moves:
        after.push(chess.Move.null())
    after.push(move)
    arrow = ((move.from_square, move.to_square),)
    if after.is_checkmate():
        return Look("It is, and it is mate.", (), arrow)
    if after.is_check():
        return Look("Check, yes. Not mate." if re.search(r"\bmate\b|\bcheckmate\b", text, re.I) else "Yes, that is check.", (), arrow)
    return Look("No, that is not check.", (), arrow)


def _block(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"Queen to h5, that's check. Can he block it?" The check can be on the board or in what they say."""
    b = board.copy(stack=False)
    if move := words.definite(words.moves_in(text, [board], names), board) or words.arrival(text, board, names.you):
        if move not in b.legal_moves:
            b.push(chess.Move.null())
        b.push(move)
    if not b.is_check() or b.turn == names.you:
        return None
    king, checkers = b.king(b.turn), b.checkers()
    ways = [x for x in b.legal_moves if x.from_square != king and not (b.is_capture(x) and x.to_square in checkers)]
    drawn = tuple((x.from_square, x.to_square) for x in ways)
    if ways:
        return Look(f"Yes: {words.join((words.say(b, x) for x in ways), 'or')}." if len(ways) <= 4 else f"Yes, in {words.number(len(ways))} ways. I have marked them.", (), drawn)
    return Look("No, nothing can go in between.")


def _in_check(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    side = names.you if m.group("who").lower() in ("i", "my king") else not names.you
    if board.turn != side or not board.is_check():
        return Look("No.")
    return Look(f"Yes, from {words.piece_at(board, next(iter(board.checkers())), names)}.", (board.king(side),), tuple((s, board.king(side)) for s in board.checkers()))


# -- who looks at what -------------------------------------------------------------------------------------------------------

_HIT = r"attack\w*|hit\w*|threaten\w*|aim\w* at|look\w* at|eye\w*|tak(?:e|es|ing)|captur\w*|reach\w*"
_HOLD = r"protect\w*|defend\w*|guard\w*|cover\w*"


def _lookers(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"What attacks my knight on f3?", "Who protects e4?" """
    target, hits = _one(m.group("what"), board, names), not re.match(_HOLD, m.group("verb"), re.I)
    if target is None:
        return None
    owner = board.color_at(target)
    if owner is None:
        return None
    by = [s for s in board.attackers(not owner if hits else owner, target)]
    if not by:
        return Look("Nothing does at the moment.", (target,))
    by.sort(key=lambda s: board.piece_type_at(s))
    return Look(f"{_cap(words.join(words.piece_at(board, s, names) for s in by))} {'does' if len(by) == 1 else 'do'}.", (target,), tuple((s, target) for s in by))


def _can_take(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"Can he take my bishop?" Whether the student should take something is no question for a look at the board."""
    if m.group("who").lower() in ("i", "we", "you", "there"):
        return None
    if m.group("what").lower().rstrip(" ?!.") in ("it", "that", "this"):
        targets = [board.peek().to_square] if board.move_stack and board.turn != names.you else []
    else:
        pieces = words.read_pieces(m.group("what"), board, names.you)
        targets = sorted(pieces[0].squares) if pieces else words.read_squares(m.group("what"))
    b = _as_if(board, not names.you)
    if b is None or not targets or any(board.color_at(s) != names.you or board.piece_type_at(s) == chess.KING for s in targets):
        return None
    that = m.group("who").lower() in ("that", "it", "which", "this")  # "is it the knight on f6 that can take it?"
    taker = re.search(r"\b(queen|rook|bishop|knight|pawn|king)s?\b", text[0 if that else m.start(): m.start("what")], re.I)  # "can his queen take it?"
    if that and not taker:
        return None
    for target in targets:
        by = sorted({x.from_square for x in b.legal_moves if x.to_square == target}, key=lambda s: (b.piece_type_at(s), s))
        fit = [s for s in by if not taker or chess.piece_name(b.piece_type_at(s)) == taker[1].lower()]
        if by:
            pieces = words.join((f"{names.his} {chess.piece_name(b.piece_type_at(s))} on {chess.square_name(s)}" for s in fit or by), "or")
            which = f"the one on {chess.square_name(target)}, " if len(targets) > 1 else ""
            return Look(f"Yes, {which}with {pieces}." if fit else f"Not with the {taker[1].lower()}. {_cap(pieces)} can.", (target,), tuple((s, target) for s in fit or by))
    if len(targets) > 1:
        return Look(f"No, {'neither' if len(targets) == 2 else 'none'} of them.", tuple(targets))
    if tied := next(iter(b.attackers(not names.you, targets[0])), None):
        why = refused(b, tied, targets[0], names)
        return Look(f"No. {why.text}", (targets[0],), tuple(why.arrows)) if why else None
    return Look(f"No, nothing of {names.foe}'s can take it there.", (targets[0],))


def _sees(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"What does his bishop on c5 look at?" """
    a = _one(m.group("what"), board, names)
    if a is None:
        return _each_sees(m.group("what"), board, names)
    if not board.piece_at(a):
        return None
    side, seen = board.color_at(a), board.attacks(a)
    hits = [s for s in seen if board.color_at(s) == (not side)]
    holds = [s for s in seen if board.color_at(s) == side and board.piece_type_at(s) != chess.KING]
    piece = _cap(words.piece_at(board, a, names))
    if not hits and not holds:
        return Look(f"{piece} attacks nothing at the moment, and it protects nothing.", (a,))
    def named(squares: list[chess.Square]) -> str:
        some = sorted(squares, key=lambda s: -board.piece_type_at(s))[:4]
        return words.join(words.piece_at(board, s, names) if board.color_at(s) != side or side == names.you else f"{names.his} {chess.piece_name(board.piece_type_at(s))} on {chess.square_name(s)}" for s in some)

    parts = ([f"attacks {named(hits)}"] if hits else []) + ([f"protects {named(holds)}"] if holds else [])
    return Look(f"{piece} {', and it '.join(parts)}.", (), tuple((a, s) for s in hits or holds))


def _each_sees(said: str, board: chess.Board, names: Names) -> Look | None:
    """"What does his bishop attack?" when he has two of them: whatever those attack that attack something."""
    pieces = words.read_pieces(said, board, names.you)
    squares = sorted(pieces[0].squares) if pieces else []
    if len(squares) < 2 or len({board.piece_at(s) for s in squares}) != 1:
        return None
    side, kind = board.color_at(squares[0]), chess.piece_name(board.piece_type_at(squares[0]))
    hits = {a: [s for s in board.attacks(a) if board.color_at(s) == (not side)] for a in squares}
    if not (hits := {a: found for a, found in hits.items() if found}):
        whose = "your" if side == names.you else names.his
        return Look(f"Neither of {whose} {kind}s attacks anything at the moment." if len(squares) == 2 else f"None of {whose} {kind}s attacks anything at the moment.", tuple(squares))
    if len(hits) > 3:
        return None
    parts = [f"{words.piece_at(board, a, names)} attacks {words.join(words.piece_at(board, s, names) for s in sorted(found, key=lambda s: -board.piece_type_at(s))[:3])}" for a, found in hits.items()]
    return Look(f"{_cap('. '.join([parts[0], *map(_cap, parts[1:])]))}.", (), tuple((a, s) for a, found in hits.items() for s in found))


def _where(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"Where can my knight go?" """
    a = _one(next(g for g in m.groups() if g), board, names)
    if a is None or not board.piece_at(a):
        return None
    b = _as_if(board, board.color_at(a))
    if b is None:
        return None
    to = sorted({x.to_square for x in b.legal_moves if x.from_square == a})
    if not to:
        return Look("Nowhere at the moment.", (a,))
    if len(to) > 5:
        return Look(f"It has {words.number(len(to))} squares. I have marked them.", tuple(to))
    return Look(f"To {words.join((chess.square_name(s) for s in to), 'or')}.", tuple(to))


def _stands(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """"Rosa's bishop, was it still on f8?" It was their own, and they have just moved it to h6."""
    square, kind, n = chess.parse_square(m["sq"].lower()), next(k for k in range(1, 7) if chess.piece_name(k) in m["what"].lower()), m["sq"].lower()
    piece, whose, then, went = chess.piece_name(kind), m["what"].lower().split()[0], board, None
    if (there := board.piece_at(square)) is None or there.piece_type != kind:  # not any more, or never
        for back in range(1, min(6, len(board.move_stack)) + 1):
            before = board.copy()
            for _ in range(back):
                last = before.pop()
            if (stood := before.piece_at(square)) and stood.piece_type == kind:
                there, then, went = stood, before, last.to_square if last.from_square == square else None
                break
        else:
            return Look(f"No {piece} stands on {n}.", (square,))
    yours = there.color == names.you
    slip = whose == "my" and not yours or whose not in ("my", "the", "that") and yours
    owner = "yours" if yours else f"{names.foe}'s"
    if then is board:
        return Look(f"The {piece} on {n} is {owner}." if slip else f"Yes, on {n}.", (square,))
    gone = f"it is on {chess.square_name(went)} now" if went is not None else "it is gone now"
    return Look(f"The {piece} on {n} was {owner}, and {gone}." if slip else f"It was, and {gone}.", (went if went is not None else square,))


def _idle(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    """Their piece with the fewest squares. A piece that has not left home comes before a rook that has to wait."""
    side = names.you
    b = _as_if(board, side)
    if b is None:
        return None
    room = {s: sum(x.from_square == s for x in b.pseudo_legal_moves) for s in chess.SquareSet(board.occupied_co[side] & ~board.pawns & ~board.kings)}
    home = [s for s in chess.SquareSet((board.knights | board.bishops) & board.occupied_co[side] & (chess.BB_RANK_1 if side else chess.BB_RANK_8))]
    if not room:
        return None
    s = min(home or room, key=lambda s: (room[s], s))
    n = room[s]
    can = "has no square to go to" if n == 0 else f"can go to only {words.number(n)} square{'s' if n > 1 else ''}" if n <= 3 else "has not moved yet" if home else f"has {words.number(n)} squares, and the others have more"
    return Look(f"{_cap(words.piece_at(board, s, names))} {can}. That is the one I would look at.", (s,))


def _weak(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    mine = bool(re.search(r"\b(?:my|mine|i|me)\b", text, re.I)) and not re.search(r"\b(?:his|her|their|he|she|they)\b", text, re.I)
    side = names.you if mine else not names.you
    his = "your" if mine else f"{names.foe}'s"
    found = weak_squares(board, side)
    if not found:
        return Look("None that matters at the moment.")
    s = chess.square_name(found[0])
    return Look(f"Look at {s}. No pawn of {'yours' if mine else his} can protect it any more.", (found[0],))


def _centre(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    four = chess.BB_D4 | chess.BB_E4 | chess.BB_D5 | chess.BB_E5
    mine, theirs = ([chess.square_name(s) for s in chess.SquareSet(board.pawns & board.occupied_co[c] & four)] for c in (names.you, not names.you))
    has = lambda who, squares: f"{who} {words.number(len(squares)) if len(squares) > 1 else 'a'} pawn{'s' if len(squares) > 1 else ''} there, on {words.join(squares)}" if squares else f"{who} no pawn there"  # noqa: E731
    return Look(f"{has('You have', mine)}. {has(f'{names.foe} has', theirs)}.", tuple(chess.SquareSet(board.pawns & four)))


def _files(m: re.Match, text: str, board: chess.Board, names: Names) -> Look:
    free = [chess.FILE_NAMES[i] for i, f in enumerate(chess.BB_FILES) if not board.pawns & f]
    return Look(f"{'The' if len(free) == 1 else ''} {words.join(f'{x}-file' for x in free)}{'' if len(free) == 1 else ''}.".strip().replace("The The", "The") if len(free) == 1 else f"There are {words.number(len(free))}: the {words.join(f'{x}-file' for x in free)}." if free else "None yet. There is still a pawn on every file.")


def _opening(m: re.Match, text: str, board: chess.Board, names: Names) -> Look | None:
    if board == chess.Board():
        return Look("None yet. Nobody has moved.")
    found = openings.name(board)
    if not found:
        return Look("I have no name for this one.")
    called = openings.said(found[0])
    return Look(f"This is {called}." if found[1] else f"It began as {called}.")


# -- helpers -----------------------------------------------------------------------------------------------------------------


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _as_if(board: chess.Board, side: chess.Color) -> chess.Board | None:
    """The same position with `side` to move. None when the other side is in check: then nobody gets to pass."""
    if board.turn == side:
        return board
    if board.is_check():
        return None
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    return b


def _one(said: str, board: chess.Board, names: Names) -> chess.Square | None:
    """The one piece or square they mean, or None when it could be several."""
    pieces = words.read_pieces(said, board, names.you)
    if pieces:
        squares = {s for s in pieces[0].squares}
        return squares.pop() if len(squares) == 1 else None
    squares = words.read_squares(said)
    return squares[0] if len(squares) == 1 else None


_OWNER, _MAN = r"(?:my|his|her|their|the|that|\w+'s)", r"(?:king|queen|rook|bishop|knight|pawn)"
_WHO = r"(?P<who>i|we|he|she|they|you|there|my king|his king|her king|their king|the king|[a-z]+)"
_QUESTIONS: tuple[tuple[re.Pattern, Answer], ...] = tuple((re.compile(p, re.I), f) for p, f in (
    (r"\b(?:whose|whos|who's) (?:turn|move|go)\b|\bwho(?:'s| is|s)? (?:to (?:move|play)|next to move|it)\b|\bis it (?:my|your|his|her|their|\w+'s|white|black)(?:'s)? (?:turn|move|go)\b|^\W*(?:so |ok |and )?my (?:turn|move|go)(?: now)?\?|\bam i (?:to move|on)\b|\bwho (?:moves|plays|goes) (?:now|next|first)\b|\bdo i (?:have to )?(?:move|play) now\b", _turn),
    (r"\bhow many moves (?:have|has|did|are|were|is)\b|\b(?:what|which) move (?:are we|is (?:it|this)|number)\b|\bhow long (?:is|has) (?:the|this) game\b", _move_number),
    (r"\b(?:what|which) (?:was|is) (?:his|her|their|the|\w+'s) (?:last|previous|latest) move\b|\bwhat did (?:he|she|they|[a-z]+) (?:just )?(?:play|move|do)(?: (?:last|there|now|just now))?\W*$|\bwhere did (?:he|she|they|[a-z]+) (?:just )?(?:move|go)(?: to)?\W*$", _last),
    (r"\b(?:have|has|hold\w*|control\w*|own\w*|got|won?|(?:how many|whose|which) pawns? (?:are |stand )?in) the (?:cent(?:er|re)|middle)\b", _centre),
    (rf"\bhow many (?P<what>pieces?|pawns?|queens?|rooks?|bishops?|knights?) (?:do|does|did|have|has|are|is) {_WHO}\b", _count),
    (r"\bhow many (?P<what>pieces?|pawns?|queens?|rooks?|bishops?|knights?) (?P<who>i|we|he|she|they|you|(?!of\b|are\b|is\b|that\b|can\b|could\b)[a-z]+) (?:have|has|had|got)\b", _count),
    (rf"\b(?P<what>{_OWNER} {_MAN})\b,? (?:is|was) (?:it|he|she|that)(?: (?:still|really|actually|not))* (?:on|at) (?P<sq>[a-h][1-8])(?: now| still| any ?more)?\W*$", _stands),
    (rf"^\W*(?:(?:and|but|so|wait|hm+|ok|okay) )*(?:is|was|isn't|wasn't) (?P<what>{_OWNER} {_MAN})(?: (?:still|really|actually|not))* (?:on|at) (?P<sq>[a-h][1-8])(?: now| still| any ?more)?\W*$", _stands),
    (rf"\b(?:can|could|may) {_WHO} (?:still |already |now |even )?castle\b", _castle),
    (r"\b(?:am|is|are) (?P<who>i|he|she|they) (?:still )?(?:allowed|able) to castle\b", _castle),
    (r"\ben passant\b", _en_passant),
    (r"\b(?:am|is|are) (?P<who>i|he|she|they|my king|his king|her king|their king|[a-z]+'s king) (?:still |now )?in check\b", _in_check),
    (r"\b(?:can|could) (?:he|she|they|[a-z]+) (?:\w+ )?(?:block|(?:put|get|move|place) (?:something|anything|a piece) (?:in between|in the way|in front))\b", _block),
    (r"\b(?:is|would|does|will|that's|thats|it's|its|that is|it is|gives?)\b.*\b(?:check|mate|checkmate)\b", _check),
    (r"\bwhat(?:'s| is)? (?:this|that|the) opening\b|\b(?:what|which) (?:opening|defen[cs]e|variation|line) (?:is|was|do|did|are|am|have)\b|\bopening\b.*\b(?:called|name)\b|\bname of (?:this|the) opening\b", _opening),
    (rf"\b(?:what|who|which(?: \w+)?|how many(?: \w+)?|(?:is )?anything|does anything|is (?:any|some)(?:thing|body))(?:'s| is| are|s)? (?:\w+ )?(?P<verb>{_HIT}|{_HOLD}) (?P<what>(?:my|his|her|their|the|\w+'s|your) .+|[a-h][1-8])", _lookers),
    (rf"\b(?:can|could|may) {_WHO} (?:\w+ )?(?:just |now |simply |really |still )?(?:take|capture) (?P<what>(?:my|mine|the|our) .+|[a-h][1-8]|it\W*$|that\W*$|this\W*$)", _can_take),
    (r"\b(?:can|could|may) (?P<what>(?:my|mine) [\w ]+?|[a-h][1-8]|it) be (?:taken|captured)\b(?P<who>)", _can_take),
    (rf"\bwhat (?:does|do|is|are) (?P<what>.+?) (?:{_HIT}|{_HOLD}|see\w*|look\w*|do(?:ing)?|control\w*|want(?:s)?)\b(?: (?:there|at|for|now|here))*\W*$", _sees),
    (r"\b(?:where|which squares?|what (?:moves|squares)) (?:can|could|does|may|do) (.+?) (?:go|move|jump|have|reach|get)\b|\bhow (?:many|much) (?:moves|squares|room) (?:does|do|has|have) (.+?)(?: have| got|\W*$)", _where),
    (r"\b(?:worst|laziest|weakest|least active|most passive|most useless) (?:placed )?piece\b|\bwhich (?:one )?of my pieces\b.*\b(?:worst|least|nothing|bad|sleep\w*|lazy|passive)\b|\bwhich piece (?:of mine )?(?:is|does)\b.*\b(?:worst|least|nothing|passive)\b", _idle),
    (r"\bweak(?:est)? (?:squares?|spots?|points?)\b.*|\bwhere (?:is|am|are) (?:he|she|they|i|\w+) (?:weak|weakest)\b|\bholes?\b", _weak),
    (r"\b(?:open|free) files?\b|\bfiles? (?:is|are) (?:open|free)\b", _files),
))

_GAME_ONLY = (_turn, _last, _castle, _in_check, _idle)
_WITH_A_PIECE = (_lookers, _can_take, _sees, _where)
_THEIR_PIECE = re.compile(r"\b(?:my|his|her|their|the|\w+'s) (?:\w+ )?(?:king|queen|rook|bishop|knight|pawn|piece)s?\b|\b[a-h][1-8]\b", re.I)
