"""Is it true what the student says about the board?

The judge that reads Maren's sentences reads theirs, too, with "my" and "I" turned round. Only what a look at the board can
settle counts: who attacks, protects or pins what, what is safe, what can be taken. Plans, wishes and lines are not hearsay.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.claims import Context, judge_of
from luft.board.facts import in_danger, safe_because
from luft.board.model import Names
from luft.board.motifs import exchange
from luft.board.reading import Claim, Thing, read, sentences

SETTLED = {"attack", "defend", "guard", "state", "pin", "fork", "event"}  # what the board can settle by itself
STATES = re.compile(r"\b(?:un)?(?:protected|defended|guarded|covered|attacked|safe|hanging|loose|free|trapped|pinned|in check)\b")
_TURN = [(re.compile(p, re.I), r) for p, r in (
    (r"\bi'?m\b", "you are"), (r"\bi'?ve\b", "you have"), (r"\bmy\b", "your"), (r"\bmine\b", "yours"), (r"\bme\b", "you"), (r"\bi\b", "you"), (r"\bam\b", "are"),
    (r"\b(?:ain'?t|isnt)\b", "isn't"), (r"\bcant\b", "can't"), (r"\bdoesnt\b", "doesn't"), (r"\bit's\b", "it is"), (r"\bthe (king|queen|rook|bishop|knight|pawn)'s\b", r"the \1 is"), (r"\bnothing's\b", "nothing is"), (r"\bnobody's\b", "nobody is"))]
# Lines, wishes and what they did or thought: not a statement about the position in front of them.
_NOT_NOW = re.compile(r"\b(?:if|when|once|would|could|might|may|maybe|perhaps|was|were|had|did|will|then|after|before|thought|think|guess|hope|suppose|wish|want\w*|should|unless|until|instead|not sure|looked|checked|saw|counted|"
                      r"played|moved|took|gone|lost|won|(?:don't|can't|do not|cannot|didn't) (?:\w+ )?see|going to|gonna|next|"
                      r"can(?: (?:just|simply|also|always|easily|still|of course))+ not|(?:doesn't|don't|does not|do not) (?:have|need) to)\b|\b(?:i|you)'(?:d|ll)\b", re.I)  # "he can just not move it" is a choice
# For "the bishop on g2" it is enough to know that they speak of this very position, and not of one before it or after it.
_LATER = re.compile(r"\b(?:if|when|once|unless|until|would|could|might|will|then|after\w*|before|earlier|ago|used to|stood|had|got|gone|lost|traded|swapped|took|moved|played|went|going to|gonna|came|next|should|instead|thought|imagine|suppose|wish|want\w*|say)\b|'(?:d|ll)\b", re.I)
_BYGONE = re.compile(r"\b(?:was|were|had|got|gone|lost|traded|swapped|took|earlier|ago|used to|(?:has|have|been) (?:\w+ )?(?:taken|captured)|no|without|neither|nor|promot\w*|get|new|another)\b|'ve\b", re.I)
_LEAD = re.compile(r"^(?:(?:well|but|and|so|hm+|um+|uh+|oh|ah|ok(?:ay)?|yes|yeah|no|look|because|cause|cos|right|wait|now|also|honestly|sorry|actually|i mean|like|i see(?: that)?|surely)\b[\s,.:\u2013\u2014-]*)+", re.I)
_TAIL = re.compile(r"(?:[\s,]+(?:though|tho|right|no|yes|yeah|(?:or )?(?:is|does|can|has|do|are)(?:n'?t)? (?:it|he|she|they)|can't (?:it|he|she)|too|as well|now|anyway|already|here|or not|huh|just))+$", re.I)
_ASKS = re.compile(r"^(is|are|does|do|can|has|have)(n't)?\b", re.I)
_POINTS = re.compile(r"\b(?:it|this|that|these|those|they|them|there|one|him|her(?! (?:own |last |other )?(?:king|queen|rook|bishop|knight|pawn|piece)s?\b))\b", re.I)
_ON_IT = re.compile(r"\b((?:tak|attack|protect|defend|guard|cover|hit|reach|captur|threaten)\w*) it\b", re.I)
# "I think he wants my e4 pawn." If something of his looks at it, they are right.
_AIMS = re.compile(r"^(?:(?:i (?:think|guess|suppose|bet|believe)|maybe|perhaps|probably|it (?:seems|looks like))(?: that)? )*(he|she|they|(?!nothing|nobody|no\b|none)\w+)(?:'s| is| are)? (?:probably |now |just |really |also )*"
                   r"(?:wants?|after|going for|goes after|aiming (?:at|for)|eyeing|has (?:his|her|their) eye on|threatens?|threatening|looking at)(?: to (?:take|win|get|attack|capture|have))? (my .+)$", re.I)
# "Nothing's actually pointing at my rook": the same as "nothing attacks it".
_NOBODY_LOOKS = re.compile(r"^(?:there(?:'s| is) )?(nothing|nobody|no one|no piece)(?:'s| is)? (?:\w+ ){0,2}?(?:pointing|looking|aiming|aimed|staring|eyeing)(?: at)? ", re.I)
# "My knight's just sitting there with nobody guarding it."
_WITH_NOBODY = re.compile(r"^((?:my|his|her|their|the) (?:king|queen|rook|bishop|knight|pawn)(?: on [a-h][1-8])?)(?:'s| is)? (?:\w+ ){0,4}?(?:with|and) (?:nobody|no one|nothing) (?:is |there )?(?:guard|protect|defend|cover|look|watch)ing (?:after |over )?(?:it|him|her)\b.*$", re.I)
_NAMES_ONE = re.compile(r"\b(?:king|queen|rook|bishop|knight|pawn)\b", re.I)
_PIECE_ON = re.compile(r"\b(?:your|his|her|their|the|\w+'s) (?:king|queen|rook|bishop|knight|pawn) on [a-h][1-8]\b", re.I)

_TAKEN_BACK = re.compile(r"^\W*(?:(?:oh|um+|uh+|wait|hang on|hold on|sorry|actually|well)\W+)*(?:no|nope|scratch that|i mean|not that one|that's wrong|or rather)\b\W+\w", re.I)
_BACK_TO_FRONT = re.compile(r"\b((?:my|your|his|her|their|the|that|this|\w+'s) )([a-h][1-8])[- ](king|queen|rook|bishop|knight|pawn)\b", re.I)  # "my f3 pawn"
_WHERE = re.compile(r"(?:\b(my|your|his|her|their|the|that|this|\w+'s) )?\b(king|queen|rook|bishop|knight|pawn) (?:on|at) ([a-h][1-8])\b", re.I)

# "His king's just sitting there on g8": said of now, so it is no slip of somebody who is a move ahead.
_SITS = re.compile(r"\b(king|queen|rook|bishop|knight|pawn)(?:'s| is| sits| stands)(?: (?:just|still|only|now|right|sitting|standing|stuck|there|over|out|up|alone|already|also|always|parked|hiding|waiting|all))* (on|at) ([a-h][1-8])\b", re.I)

_AND = re.compile(r",?\s+(?:and|but|so|while|because)\s+", re.I)


@dataclass(frozen=True)
class Hearsay:
    said: str  # their sentence, as one would say it to them
    true: bool
    fact: str  # when it is not true: what is, as a sentence. For "is my bishop safe?" always
    asked: bool  # a question that wants a yes or a no
    mine: bool  # it is about what their own pieces do
    his: bool  # it is about what the other side can do
    board: chess.Board  # the position on which it was decided
    meant: str = ""  # the right square with the wrong name for the piece on it, or the other way round: what they say, put right
    ghost: tuple[chess.PieceType, chess.Square | None] | None = None  # the piece they see that is not there, and where they see it
    not_theirs: tuple[chess.PieceType, chess.Square] | None = None  # the piece they take for one of their own, or for one of the other side's
    whole: bool = False  # it is about all their pieces, or none of them
    reach: bool = False  # a piece takes something in their words, and on the board it cannot get there
    empty: chess.Square | None = None  # they see something on this square, and nothing stands there


def weigh(text: str, boards: Sequence[chess.Board], names: Names, before: str = "") -> Hearsay | None:
    """What they say that the board can settle: the first thing that is not so, or that they ask about, and otherwise the first
    thing that is. A yes to one half must not sound like a yes to the other. It is true if it holds in one of the positions; the
    first position is the one they most likely mean. `before` is what Maren has just said, for "it"."""
    so = None
    for found in _weighed(text, boards, names, before) if boards else ():  # none in the lobby, with no game open
        if found.asked or not found.true:
            return found
        so = so or found
    return so


def _weighed(text: str, boards: Sequence[chess.Board], names: Names, before: str) -> Iterator[Hearsay]:
    """One thing after the other."""
    spoken_of = {(x := m.group(0)).lower(): re.sub(r"^(?:Your|His|Her|Their|The)\b", lambda w: w.group(0).lower(), x) for m in _PIECE_ON.finditer(before)}
    raws = sentences(_BACK_TO_FRONT.sub(r"\1\3 on \2", text.replace("\u2019", "'")))
    for raw, following in zip(raws, [*raws[1:], ""], strict=True):
        if _TAKEN_BACK.match(following):  # "the knight on a7... no, the knight can take my queen"
            continue
        for part in re.split(r";|\s+[\u2013\u2014-]\s+|,\s+(?:but|and|so)\s+|(?<!nothing)(?<!anything)(?<!all)\s+but\s+", raw):
            said = _TAIL.sub("", _LEAD.sub("", part.strip(" ,?!.\u2026"))).strip(" ,")
            if (aim := _AIMS.match(said)) and _NAMES_ONE.search(aim[2]):
                said = f"{aim[1]} attacks {aim[2]}"
            said = _NOBODY_LOOKS.sub(r"\1 attacks ", said)
            said = _WITH_NOBODY.sub(r"nothing protects \1", said)
            sits = next((c for c in _AND.split(said) if _SITS.search(c) and not _LATER.search(c)), "")  # "his king's sitting on g8 and I've got my queen there": the first half is about now
            if nothing := _empty(said, boards, names):
                yield nothing
                continue
            if ghost := (_ghost(sits, boards, names) if sits else None if _LATER.search(_COULD_TAKE.sub("can", said)) else _ghost(said, boards, names)) or _gone(said, boards, names) or _never_pinned(said, boards, names):
                yield replace(ghost, asked=ghost.asked or raw.rstrip().endswith("?"))
                continue
            if same := _same_side(said, boards, names):
                yield replace(same, asked=same.asked or raw.rstrip().endswith("?"))
                continue
            if far := _out_of_reach(said, boards, names) or _no_such_check(said, boards, names):
                yield replace(far, asked=raw.rstrip().endswith("?"))
                continue
            if _TAKES_BACK.search(said):
                continue  # "nobody can take back" is about the board after the capture, and not about this one
            if len(said.split()) < 3 or _NOT_NOW.search(said):
                continue
            for pattern, word in _TURN:
                said = pattern.sub(word, said)
            if len(spoken_of) == 1 and not _NAMES_ONE.search(text[: text.find(part)]):  # "nobody can take it": the piece she has just spoken of
                said = _ON_IT.sub(rf"\1 {next(iter(spoken_of.values()))}", said, count=1)
            if safe := _safe(said, boards, names) or _uncovered(said, boards[0], names) or _all_of_them(said, boards[0], names):
                yield replace(safe, asked=safe.asked or safe.whole and raw.rstrip().endswith("?"))
                continue
            if _POINTS.search(said):
                continue  # nobody can tell for certain what that is
            asks = _ASKS.match(said)
            claims = [c for c in read(f"why {said}?" if asks else f"{said}.", names) if c.what != "exists"]
            if asks and asks.group(2):  # "isn't his knight pinned?" says that it is
                claims = [replace(c, no=False) for c in claims]
            if not claims or len(claims) > 2 or not all(_settled(c) for c in claims):
                continue
            real = [b for b in boards if all(_there(t, b, names) for c in claims for t in (*c.a, *c.b))] or boards[:1]
            found = [(f, b) for b in real if (f := _settle(claims, b, names))]
            if found:
                (true, fact), board = next((x for x in found if x[0][0]), found[0])
                if aim and not true:
                    continue  # it may be a plan of his for later, and who knows
                mine = any(t.colour == names.you for c in claims for t in _readings(c, board, names)[0].a if t.sort in ("piece", "side", "who"))
                his = any(c.what in ("event", "attack") or c.what == "state" and "protected" not in c.more.get("state", "") for c in claims) and not mine
                yield Hearsay(_sentence(said), true, fact, bool(asks), mine, his, board)


_MINE = r"(?:pieces|pawns|men)"
_EVERY = re.compile(rf"^(?:are |is |aren't |isn't )?(?:(?:all (?:of )?|every one of |each of )your (?:other )?(?P<a>{_MINE})|your (?:other )?(?P<b>{_MINE})|everything(?: of yours| you have)?)(?: (?:is|are|looks?|seems?))?(?: (?:all|both|well|still|now|quite|pretty|perfectly))*"
                    r" (?P<how>protected|defended|guarded|covered|safe)(?: by (?:each other|something|another piece))?$", re.I)
_NONE = re.compile(rf"^(?:is )?(?:nothing of yours|none of your (?P<a>{_MINE})|no (?:piece|pawn) of yours|not one of your (?P<b>{_MINE}))(?: (?:is|are|looks?|seems?))?(?: (?:just|really|actually|even))*"
                   r" (?P<how>hanging|loose|unprotected|undefended|unguarded|attacked|in danger|free)$", re.I)


def _all_of_them(said: str, board: chess.Board, names: Names) -> Hearsay | None:
    """"My pieces are all defended", "nothing of mine is hanging": one piece for which it is not so is enough."""
    m = _EVERY.match(said) or _NONE.match(said)
    if not m:
        return None
    how, foe = m["how"].lower(), not names.you
    kinds = {chess.PAWN} if "pawn" in said.lower() else set(range(1, 6))
    mine = [s for s in chess.SquareSet(board.occupied_co[names.you]) if board.piece_type_at(s) in kinds]
    if how in ("protected", "defended", "guarded", "covered", "loose", "unprotected", "undefended", "unguarded"):
        bad = [s for s in mine if not board.is_attacked_by(names.you, s)]
    elif how == "attacked":
        bad = [s for s in mine if board.is_attacked_by(foe, s)]
    else:
        bad = [s for s in mine if exchange(board, s, foe) > 0]
    fact = "" if not bad else "Not all of them are." if _EVERY.match(said) else "One of them is." if len(bad) == 1 else "Some of them are."
    return Hearsay(_sentence(said), not bad, fact, False, True, False, board, whole=True)


def ahead(boards: Sequence[chess.Board], mentions: Sequence) -> list[chess.Board]:
    """The positions after the moves they name. "Her queen comes to a5. And she hits the knight." is about that one."""
    out = []
    for b in boards:
        for move in [m for x in mentions for m in (*x.own_moves, *x.foe_moves)][:4]:
            if move in b.legal_moves:
                out.append(b.copy(stack=False))
                out[-1].push(move)
    return out[:4]


def _ghost(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """A piece they see that is not there. If one could get there with a single move, they may be a move ahead, and she is silent."""
    sits = {m.group(3).lower() for m in _SITS.finditer(said)}
    said, blocks = _SITS.sub(r"\1 \2 \3", said), bool(_BLOCKS.search(said))
    for m in _WHERE.finditer(said):
        whose, kind, square = (m.group(1) or "the").lower(), chess.PIECE_NAMES.index(m.group(2).lower()), chess.parse_square(m.group(3).lower())
        colour = names.you if whose == "my" else None if whose in ("the", "that", "this", "your") else not names.you
        there = [b.piece_at(square) for b in boards]
        if any(p and p.piece_type == kind and colour in (None, p.color) for p in there):
            continue
        if m.group(3).lower() not in sits and any(_can_get(b, side, kind, square) for b in boards for side in ((not names.you,) if blocks else chess.COLORS) if colour in (None, side)):
            continue
        p, piece, on, meant, other = there[0], chess.piece_name(kind), chess.square_name(square), "", None
        if blocks and not any(there):
            return Hearsay(_sentence(said), False, f"There is nothing on {on}.", False, False, True, boards[0], empty=square)
        if p and re.search(rf"^\W*(?:was|were|is|are|'s|it's)\b(?: \w+)? (?:an?|my|your|his|her|their) (?:\w+ )?{chess.piece_name(p.piece_type)}\b", said[m.end():], re.I):
            continue  # "the knight on a7 was actually a pawn": they have put it right themselves
        if p is None:
            fact = f"There is no {piece} on {on}."
            if len(real := [s for c in chess.COLORS if colour in (None, c) for s in boards[0].pieces(kind, c)]) == 1:  # it can only be that one
                fact = f"{'Your' if boards[0].color_at(real[0]) == names.you else names.foe + chr(39) + 's'} {piece} is on {chess.square_name(real[0])}, not on {on}."
                meant = said.replace(m.group(0), m.group(0)[:-2] + chess.square_name(real[0]))
            elif len(real) == 2 and len({boards[0].color_at(s) for s in real}) == 1:
                fact = f"{'Your' if boards[0].color_at(real[0]) == names.you else names.foe + chr(39) + 's'} {piece}s are on {chess.square_name(real[0])} and {chess.square_name(real[1])}, not on {on}."
        elif p.piece_type == kind:
            fact, other = f"The {piece} on {on} is {'yours' if p.color == names.you else names.foe + chr(39) + 's'}.", (kind, square)
        else:
            fact = f"{'Your' if p.color == names.you else names.foe + chr(39) + 's'} {chess.piece_name(p.piece_type)} is on {on}, not a {piece}."
            if colour in (None, p.color):
                meant = said.replace(m.group(0), re.sub(rf"\b{m.group(2)}\b", chess.piece_name(p.piece_type), m.group(0)))
        return Hearsay(_sentence(said), False, fact, bool(_ASKS.match(said)), colour == names.you, colour != names.you, boards[0], meant, None if other else (kind, square), other)
    return None


_BLOCKS = re.compile(r"\b(?:block(?:s|ing)|(?:is|stands|sits|sitting|standing|'s) in (?:the|its|my|his|her) way|stopping (?:it|me|my))\b", re.I)
_STANDS_THERE = re.compile(r"^(?:the |that )?([a-h][1-8])(?:'s| is) (?:just |already |still |always )*(?:sitting|standing|in (?:the|its|my) way|blocking|stopping|occupied|taken|there)\b", re.I)


def _empty(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"e6 is just sitting there, blocking it." They mean a piece on e6, and the square is empty."""
    m = _STANDS_THERE.match(said)
    if not m or any(b.piece_at(chess.parse_square(m[1].lower())) for b in boards[:2]):  # the ones after that are what comes of a move they name
        return None
    return Hearsay(_sentence(said), False, f"There is nothing on {m[1].lower()}.", False, False, True, boards[0], empty=chess.parse_square(m[1].lower()))


_COULD_TAKE = re.compile(r"\bcould(?= (?:\w+ )?(?:take|capture|grab|win|attack|hit)\b)", re.I)  # "the king could take that pawn on f7": that is about now
_WAS_PINNED = re.compile(r"\b(my|his|her|their|the|that|\w+'s) (?:\w+ )?(queen|rook|bishop|knight|pawn)(?: on ([a-h][1-8]))? (?:was|were) (?:\w+ )?pinned\b(?: (?:to|against|on) (?:the|my|his|her|their|its|\w+'s) (king|queen|rook)\b)?", re.I)


def _never_pinned(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"But the bishop was pinned to the king." Was it, here or a few moves earlier?"""
    if not (m := _WAS_PINNED.search(said)) or re.search(r"\b(?:if|when|once|thought|think|as if|like)\b", said, re.I):
        return None
    whose, kind, on = m.group(1).lower(), chess.PIECE_NAMES.index(m.group(2).lower()), m.group(3)
    sides = chess.COLORS if whose in ("the", "that") else (names.you,) if whose == "my" else (not names.you,)
    seen = list(boards)
    for b in boards:
        b = b.copy()
        for _ in range(min(6, len(b.move_stack))):
            b.pop()
            seen.append(b.copy(stack=False))
    behind = (chess.PIECE_NAMES.index(m.group(4).lower()),) if m.group(4) else (chess.KING, chess.QUEEN, chess.ROOK)
    for b in seen:
        for side in sides:
            for s in b.pieces(kind, side):
                if on in (None, chess.square_name(s)) and any(_in_front(b, s, t) for k in behind if k != kind for t in b.pieces(k, side)):
                    return None  # it was, or one could call it that
    piece = m.group(2).lower()
    to = f" to a {m.group(4).lower()}" if m.group(4) else ""
    fact = f"Your {piece} was not pinned{to}." if sides == (names.you,) else f"{names.foe}'s {piece} was not pinned{to}." if len(sides) == 1 else f"No {piece} was pinned{to or ' there'}."
    return Hearsay(_sentence(said), False, fact, False, False, False, boards[0])


def _in_front(b: chess.Board, square: chess.Square, behind: chess.Square) -> bool:
    """Does the piece on `square` stand between the one behind it and a bishop, rook or queen of the other side?"""
    without = b.copy(stack=False)
    piece = without.remove_piece_at(square)
    now, then = b.attackers(not piece.color, behind), without.attackers(not piece.color, behind)
    return bool(then & ~now)


_ANY = re.compile(r"\b(my|his|her|their|the|\w+'s) (?:own |last |other |only )?(queen|rook|bishop|knight|pawn)s?\b", re.I)


def _gone(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"Maybe my knight?", and they have no knight any more. That is so in every position they can mean, also a move from now."""
    if _BYGONE.search(said):
        return None
    for m in _ANY.finditer(said):
        whose, kind = m.group(1).lower(), chess.PIECE_NAMES.index(m.group(2).lower())
        if whose.endswith("'s") and whose[:-2] != names.foe.lower().removeprefix("the "):
            continue
        sides = chess.COLORS if whose == "the" else (names.you,) if whose == "my" else (not names.you,)
        if any(b.pieces(kind, c) for b in boards for c in sides):
            continue
        piece = m.group(2).lower()
        fact = f"There is no {piece} on the board any more." if len(sides) == 2 else f"You have no {piece} any more." if sides[0] == names.you else f"{names.foe} has no {piece} any more."
        return Hearsay(_sentence(said), False, fact, bool(_ASKS.match(said)), sides[0] == names.you, sides[0] != names.you, boards[0], ghost=(kind, None))
    return None


_TAKES = re.compile(r"\b(?:(my|your|his|her|their|the|\w+'s) )?(king|queen|rook|bishop|knight|pawn) (?:on|at|from) ([a-h][1-8]) (?:(?:is|can|could|would|might|just|now|simply|also) )*(?:tak(?:e|es|ing)|captur(?:e|es|ing)|attack(?:s|ing)?|hit(?:s|ting)?) "
                    r"(?:(?:on|at) )?(?:(?:the |my |your |his |her |their |\w+'s )?(?:king|queen|rook|bishop|knight|pawn) (?:on|at) )?([a-h][1-8])\b", re.I)
_IF = re.compile(r"\b(?:if|when|once|after|then|unless|until|before|was|were|had|used to)\b", re.I)


def _same_side(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"The bishop on g4 takes the knight on f6." Both of them are the student's. Is there one of the other side that does it?"""
    if not (m := _TAKES.search(said)) or _IF.search(said):
        return None
    whose, kind, a, b = (m.group(1) or "the").lower(), chess.PIECE_NAMES.index(m.group(2).lower()), *(chess.parse_square(g.lower()) for g in m.groups()[2:])
    seen = [x for x in boards if x.piece_at(a) and x.piece_at(b)]
    if not seen or any(x.color_at(a) != x.color_at(b) for x in seen):
        return None
    board = seen[0]
    side, square = board.color_at(a), chess.square_name(a)
    mine = side == names.you
    if whose == "my" and not mine and any(_can_get(x, names.you, kind, a) for x in boards):
        return None  # "my pawn on e4 takes his knight": it gets to e4 by taking there, and they are a move ahead
    fact, meant = f"Both of those are {'yours' if mine else names.foe + chr(39) + 's'}.", ""
    other = [s for s in board.attackers(not side, b) if board.piece_type_at(s) == kind]
    if len(other) == 1 and board.piece_type_at(a) == kind and whose != ("my" if mine else "his"):
        real = chess.square_name(other[0])
        fact = f"The {m.group(2).lower()} on {square} is {'yours' if mine else names.foe + chr(39) + 's'}. {names.foe + chr(39) + 's' if mine else 'Yours'} is on {real}."
        meant = said[: m.start(3)] + real + said[m.end(3):]
    return Hearsay(_sentence(said), False, fact, bool(_ASKS.match(said)), mine, not mine, board, meant)


_KIND = r"(king|queen|rook|bishop|knight|pawn)"
_THEY_TAKE = re.compile(rf"^(?:(?:the|that|his|her|their|\w+'s) )?{_KIND}(?: (?:on|at|from) ([a-h][1-8]))? (?:(?:just|simply|now|can|could|even|also) )*(?:takes?|captures?|grabs?|snaps? up|eats?|wins?) my {_KIND}(?: (?:on|at) ([a-h][1-8]))?$", re.I)


def _out_of_reach(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"The pawn takes my knight on f6." No pawn of the other side can get to f6. Only when it is wrong in every position."""
    if _IF.search(said) or not (m := _THEY_TAKE.match(said)) or not boards:
        return None
    kind, hit = chess.PIECE_NAMES.index(m[1].lower()), chess.PIECE_NAMES.index(m[3].lower())
    board, foe = boards[0], not names.you
    targets = [s for s in board.pieces(hit, names.you) if not m[4] or chess.square_name(s) == m[4].lower()]
    takers = [s for s in board.pieces(kind, foe) if not m[2] or chess.square_name(s) == m[2].lower()]
    if len(targets) != 1 or not takers or any(b.piece_type_at(targets[0]) == hit and set(b.attackers(foe, targets[0])) & set(b.pieces(kind, foe)) for b in boards):
        return None
    whose, square = names.foe + chr(39) + "s", chess.square_name(targets[0])
    who = f"The {m[1].lower()} on {m[2].lower()} cannot" if m[2] else f"None of {whose} {m[1].lower()}s can" if len(takers) > 1 else f"{whose} {m[1].lower()} cannot"
    return Hearsay(_sentence(said), False, f"{who} take on {square}.", False, False, True, board, reach=True)


_CHECK_BY = re.compile(r"\b(?:(my|his|her|their|\w+'s) )?(?:\w+ )?(queen|rook|bishop|knight|pawn) checks?\b", re.I)


def _no_such_check(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"Isn't there just the plain knight check?" Can a knight give check here at all?"""
    if not (m := _CHECK_BY.search(said)) or _IF.search(said):
        return None
    whose, kind = (m.group(1) or "").lower(), chess.PIECE_NAMES.index(m.group(2).lower())
    if whose.endswith("'s") and whose[:-2] != names.foe.lower().removeprefix("the "):
        return None
    for b in boards:
        for side in (names.you,) if whose == "my" else (not names.you,) if whose else chess.COLORS:
            turned = b.copy(stack=False)
            turned.turn = side
            if not turned.was_into_check() and any(turned.piece_type_at(x.from_square) == kind and turned.gives_check(x) for x in turned.legal_moves):
                return None
    piece = m.group(2).lower()
    fact = f"You have no check with a {piece}." if whose == "my" else f"{names.foe} has no check with a {piece}."
    return Hearsay(_sentence(said), False, fact, False, whose == "my", whose != "my", boards[0], reach=True)


def _can_get(board: chess.Board, side: chess.Color, kind: chess.PieceType, square: chess.Square) -> bool:
    board = board.copy(stack=False)
    board.turn = side
    return any(m.to_square == square and board.piece_type_at(m.from_square) == kind for m in board.pseudo_legal_moves)


_SAFE = re.compile(r"^(?:is |so )?your (king|queen|rook|bishop|knight|pawn)(?: on ([a-h][1-8]))?(?: (?:is|really|still|now|completely))* (safe|ok|okay|in danger|hanging|loose)$", re.I)


def king(b: chess.Board, square: chess.Square, names: Names) -> str:
    """How a king stands: in the middle or not, and how many pawns it has in front of it. No promise that it is safe."""
    you, file = names.you, chess.square_file(square)
    if b.has_castling_rights(you):
        return "No check at the moment, but your king still stands in the middle, where it is easiest to attack. It is safer once you have castled."
    ahead = chess.square_rank(square) + (1 if you else -1)
    front = sum(b.piece_at(chess.square(f, rank)) == chess.Piece(chess.PAWN, you) for f in range(max(0, file - 1), min(7, file + 1) + 1) for rank in (ahead, ahead + (1 if you else -1)) if 0 <= rank <= 7)
    pawns = "no pawn" if not front else "one pawn" if front == 1 else f"{words.number(front)} pawns"
    return f"No check at the moment. Your king has {pawns} of its own close in front of it" + (", and that is a good wall." if front >= 3 else ", and that is not much.") + f" Before each move, go through the checks {names.foe} can give."


def _safe(said: str, boards: Sequence[chess.Board], names: Names) -> Hearsay | None:
    """"Is my bishop safe?" The answer is who looks at it and who protects it, and not a promise."""
    m = _SAFE.match(said)
    if not m:
        return None
    kind = chess.PIECE_NAMES.index(m.group(1).lower())
    for b in boards:
        squares = [s for s in b.pieces(kind, names.you) if not m.group(2) or chess.square_name(s) == m.group(2).lower()]
        squares = [s for s in squares if b.is_attacked_by(not names.you, s)] if len(squares) > 1 else squares  # nobody worries about the other one
        if len(squares) != 1:
            continue
        if kind == chess.KING and not b.is_check():
            return Hearsay(_sentence(said), True, king(b, squares[0], names), False, False, True, b)
        bad, good = in_danger(b, squares[0], names), safe_because(b, squares[0], names)
        if found := bad or good:
            return Hearsay(_sentence(said), (m.group(3).lower() in ("safe", "ok", "okay")) == (bad is None), found.text, bool(_ASKS.match(said)), False, True, b)
        return None
    return None


_TAKES_BACK = re.compile(r"\b(?:nobody|no one|nothing|none|no piece|not|n't|cannot)\b.{0,30}\b(?:take|takes|capture|captures) (?:it |him |her )?back\b|\b(?:nobody|no one|nothing|none|not|n't|cannot)\b.{0,30}\brecapture", re.I)
_UNCOVERED = re.compile(r"^(?:nothing|no piece|none) of (?:yours|your pieces) (?:covers|protects|guards|defends|is covering|is protecting|is guarding|protect|cover|guard|defend) (?:your \w+ on )?([a-h][1-8])$", re.I)


def _uncovered(said: str, board: chess.Board, names: Names) -> Hearsay | None:
    """"Nothing of mine covers d2." That is about their own pieces, and not about a king of the other side next to it."""
    if not (m := _UNCOVERED.match(said.rstrip("."))):
        return None
    square = chess.parse_square(m[1].lower())
    by = [f"your {chess.piece_name(board.piece_type_at(s))} on {chess.square_name(s)}" for s in board.attackers(names.you, square)]
    fact = f"{_sentence(words.join(by))[:-1]} {'looks' if len(by) == 1 else 'look'} at {m[1]}." if by else f"Nothing of yours covers {m[1]}."
    return Hearsay(_sentence(said), not by, fact, False, True, False, board)


_KIND = r"my (king|queen|rook|bishop|knight|horse|pawn)(?: on ([a-h][1-8]))?"
_KEPT = r"(?:protect|defend|guard|cover)"
_HAD_NONE = re.compile(rf"\b{_KIND} (?:(?:was|is|wasn't|isn't) (?:\w+ ){{0,2}}?(?:un{_KEPT}\w*)|(?:was|is) not (?:\w+ )?{_KEPT}\w*|(?:wasn't|isn't) (?:\w+ )?{_KEPT}\w*|had (?:no|not a) (?:{_KEPT}\w*|protection))"
                       rf"|\b(?:nothing|nobody|no one) (?:was |is |had been )?{_KEPT}\w* {_KIND}", re.I)


def had_protector(text: str, before: chess.Board, names: Names) -> str:
    """"My knight on b2 was not protected, so I moved it." It was. That belief is why the move was played, so it is worth a word."""
    for m in _HAD_NONE.finditer(text.replace("\u2019", "'")):
        kind, square = (m[1] or m[3]).lower().replace("horse", "knight"), m[2] or m[4]
        on = [s for s in before.pieces(chess.PIECE_NAMES.index(kind), names.you) if not square or chess.square_name(s) == square.lower()]
        if len(on) == 1 and (by := before.attackers(names.you, on[0])):
            who = words.join([f"your {chess.piece_name(before.piece_type_at(s))} on {chess.square_name(s)}" for s in by])
            return f"Your {kind} on {chess.square_name(on[0])} did have a protector: {who}." if len(by) == 1 else f"Your {kind} on {chess.square_name(on[0])} did have protectors: {who}."
    return ""


def _there(t: Thing, board: chess.Board, names: Names) -> bool:
    """Is there such a piece on this board?"""
    if t.sort != "piece":
        return True
    return any(p.piece_type in t.kinds and (t.colour is None or p.color == t.colour) for s, p in board.piece_map().items() if chess.BB_SQUARES[s] & t.where)


def _settled(c: Claim) -> bool:
    return (c.what in SETTLED and c.when in ("now", "can") and (c.what != "event" or c.when == "can") and (c.what != "state" or bool(STATES.search(c.more.get("state", ""))))
            and not (c.what == "defend" and any(t.sort == "square" for t in c.b)) and all(t.sort in ("piece", "square", "side", "who", "nobody", "somebody") and not t.general for t in (*c.a, *c.b)))


def _sentence(s: str) -> str:
    return f"{s[:1].upper()}{s[1:].rstrip('.')}."


def _settle(claims: list[Claim], board: chess.Board, names: Names) -> tuple[bool, str] | None:
    """(True, "") or (False, what is so instead) or None when the board cannot tell."""
    for claim in claims:
        found = [(one, *judge_of(Context(names, now=board)).decide(one)) for one in _readings(claim, board, names)]
        good, bad = [f for f in found if f[1]], [f for f in found if f[1] is False]
        never = claim.no or any(t.sort == "nobody" for t in claim.a)
        if good and (not bad or claim.what in ("attack", "event", "fork", "pin") and not never):  # some knight of theirs hits the queen, and that is all they say
            continue
        if len(good) + len(bad) < len(found) or good and not never:
            return None  # one bishop is protected and the other is not: which one do they mean?
        return next(((False, fact) for one, _, why in bad if (fact := _fact(one, why, names))), None)
    return True, ""


def _readings(c: Claim, board: chess.Board, names: Names) -> list[Claim]:
    """"The knight hits the queen": which knight, whose queen? One claim for every pair of pieces they can mean."""

    def options(things: tuple[Thing, ...]) -> list[tuple[Thing, ...]]:
        if c.what == "fork" and things is c.b and c.a and c.a[0].colour is not None:
            return [tuple(replace(t, colour=not c.a[0].colour) if t.colour is None else t for t in things)]
        if len(things) != 1 or things[0].sort != "piece" or len(things[0].kinds) != 1:
            return [things]
        t = things[0]
        return [(replace(t, where=chess.BB_SQUARES[s], colour=p.color),) for s, p in sorted(board.piece_map().items())
                if p.piece_type in t.kinds and (t.colour is None or p.color == t.colour) and chess.BB_SQUARES[s] & t.where] or [things]

    pairs = [replace(c, a=a, b=b) for a in options(c.a) for b in options(c.b)]
    if c.what in ("attack", "fork", "pin", "event", "defend"):  # friends protect each other, the others do not
        friends = c.what == "defend"
        fit = [p for p in pairs if not (p.a and p.b and None not in (x := p.a[0].colour, y := p.b[0].colour) and (x == y) != friends)]
        pairs = fit or pairs
    return pairs


def _fact(c: Claim, why: str, names: Names) -> str:
    """The judge's reason as a sentence to the student. Empty when it is only a note to the writer."""
    who = c.a[0].sort if c.a else ""
    if why.startswith("that can be played: "):
        return f"{'Somebody can' if who == 'nobody' else 'It can' if who == 'piece' else 'There is a way'}: {why.split(': ', 1)[1]}."
    if c.what == "attack" and who in ("side", "who") and " does not attack " in why:
        return f"Nothing of {'yours' if c.a[0].colour == names.you else names.foe + chr(39) + 's'} attacks {why.split(' does not attack ', 1)[1]}."
    why = re.sub(r" like that$", "", why).replace("is not defended by anything", "has no protection")
    if re.search(r"\b(?:you mean|name (?:it|the piece)|nothing you were told|there is no|not clear|that is|cannot be proven|they are|before either|use plainer|pieces can do|it can be|other moves|there is one|cannot play)\b", why):
        return ""
    return _sentence(why)
