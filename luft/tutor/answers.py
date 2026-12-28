"""Did the student find it? Code looks at the moves, pieces and squares they name: who strikes, and what is hit. Only when
that does not settle it, the language model compares their words with the true statement. It compares two sentences; it does
not look at the position."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.facts import refused
from luft.board.model import MATE_GAIN, Fact, Names, Verdict
from luft.tutor.listen import RETAKES, Heard
from luft.tutor.llm import LLM

SCHEMA = {"type": "object", "additionalProperties": False, "required": ["their_answer", "match"], "properties": {
    "their_answer": {"type": "string", "description": "what the student says the opponent can do or what is wrong, in five words; empty if they give no answer"},
    "match": {"type": "string", "enum": ["same", "part", "different", "no_answer"]}}}
SYSTEM = """A chess student was asked to find something on the board. You get the TRUE ANSWER and what the student said.
same = the student names the essential thing: the opponent's move, or the piece that gets lost together with how, or the mate.
part = the student is on the right track but only names a part: only the piece in danger, only the attacking piece, or only one of two targets.
different = the student names something else, or says that it cannot happen.
no_answer = the student does not give an answer (asks, complains, does not know).
Judge only whether the two mean the same thing. Casual or misspelled words are fine."""

_DENIES = re.compile(r"\b(?:can ?not|\w+n'?t|not|never|no ?body|nothing|no one|protect\w*|defend\w*|cover\w*|guard\w*|safe)\b", re.I)
_TAG = re.compile(r",?\s*\b\w+n'?t (?:it|he|she|they|i|you)\b(?=\s*(?:$|[.?!,;]))", re.I)  # "can't it?" denies nothing
_FALLS = re.compile(r"\b(?:hang\w*|undefended|unprotected|free|en prise|los(?:e|es|ing|t)|gone|drops?|falls?|tak(?:e|es|en|ing)|captur\w+|eats?|grabs?|wins?)\b", re.I)
_BOTH = re.compile(r"\b(?:fork\w*|both|two (?:pieces|things)|double|at (?:the same time|once))\b", re.I)
_MATE = re.compile(r"\b(?:check)?mat(?:e|es|ed|ing)\b", re.I)
_NAMED = {"pin": r"\bpin\w*", "skewer": r"\bskewer\w*|\bbehind\b|\bx-?ray", "discovered": r"\bdiscover\w*|\bbehind\b|\bopens?\b", "promotion": r"\bpromot\w*|\bqueens?\b", "trapped": r"\btrap\w*|\bnowhere\b|\bstuck\b|\bescape"}

# What a student says who has seen the plain reason (luft/board/plans.py).
_PLAIN = {k: re.compile(v, re.I) for k, v in {
    "castle": r"\bcastl\w*", "trade_when_ahead": r"\b(?:trad|swap|exchang)\w*", "queens_off": r"\b(?:trad|swap|exchang)\w*|\bqueens? off\b|\btake (?:the|her|his|their) queen\b", "traded_behind": r"\b(?:trad|swap|exchang)\w*",
    "at_home": r"\bdevelop\w*|\bbring\w* (?:\w+ ){0,3}out\b|\bstill (?:at home|on (?:its|their))\b|\bget (?:\w+ ){0,3}(?:out|into the game)\b", "centre": r"\bcent(?:er|re)\b|\bmiddle\b", "mate_threat": r"\bmat(?:e|es|ing)\b",
    "king_joins": r"\bking\b.*\b(?:active|middle|cent(?:er|re)|closer|up|help|walk|come)\b", "free_pawn": r"\bpass(?:ed)? pawn\b|\b(?:push|run|advance)\w*\b.*\bpawn\b|\bpawn\b.*\b(?:push|run|walk|promot|advance|queen)\w*"}.items()}


# "Her bishop can just take it", "he takes it with the pawn": they say who does it.
_KIND = r"(?:king|queen|rook|bishop|knight|pawn)"
_THEIR = r"(?:his|her|their|the|that|a|one of (?:his|her|their)|\w+'s)"
_STRIKES = r"(?:tak(?:e|es|ing)|captur(?:e|es|ing)|grab(?:s|bing)?|win(?:s|ning)?|get(?:s|ting)?|eat(?:s|ing)?|snap(?:s|ping)?|hit(?:s|ting)?|attack(?:s|ing)?|fork(?:s|ing)?)"
_LOOKS = r"(?:(?:look|star|point|aim|eye)(?:s|e|es|ing)? (?:\w+ )?(?:at|on)|see(?:s|ing)?|reach(?:es|ing)?|cover(?:s|ing)?|guard(?:s|ing)?|watch(?:es|ing)?|protect(?:s|ing)?|gets? to)"
_HAND = re.compile(rf"\b({_THEIR} {_KIND}s?(?:,? (?:or|and) (?:{_THEIR} )?{_KIND}s?)*)(?:'s|'ll|'d)?(?: (?:on|from|at|along|over) (?:the )?\w+)?(?: (?:\w+ ){{0,3}}?)(?:{_STRIKES}|{_LOOKS})\b|\b{_STRIKES}\b[^.?!;,]*? with ({_THEIR} {_KIND})\b", re.I)

_BELONGS = re.compile(r"(?:his|her|their|one of|(?!that's|it's|what's)\w+'s)\b", re.I)


@dataclass(frozen=True)
class Back:
    """They say that they would take back."""

    square: chess.Square
    kind: chess.PieceType | None  # what they would do it with
    can: tuple[chess.PieceType, ...]  # and what of theirs really can


@dataclass(frozen=True)
class Parts:
    """The parts of the answer that are in their words."""

    targets: frozenset[chess.Square] = frozenset()  # what is hit
    striker: bool = False  # the piece that strikes
    others: tuple[chess.PieceType, ...] = ()  # other pieces of the side that strikes
    stray: str = ""  # a piece they name that has nothing to do with it, in words
    safe: tuple[chess.Square, ...] = ()  # their own pieces that they name and that nothing happens to


@dataclass(frozen=True)
class Answer:
    """What the student said, measured against the truth."""

    verdict: str  # "found", "partly", "other" or "none"
    targets: frozenset[chess.Square] = frozenset()  # the pieces in danger they have named
    striker: bool = False  # they have named the piece that does it
    barred: Fact | None = None  # why a piece they name as well may not do it
    stray: str = ""  # a piece they name that has nothing to do with it, in words
    safe: tuple[chess.Square, ...] = ()  # their own pieces that they name and that nothing happens to
    wrong: str = ""  # they say who does it, and that piece cannot: why not, as a sentence


def scene(v: Verdict) -> tuple[chess.Board, chess.Move | None]:
    """The position the question is about, and the move that is looked for."""
    if v.kind == "missed":
        return v.board, v.best[0].moves[0]
    after = v.board.copy()
    after.push(v.move)
    return after, v.reply.moves[0] if v.reply.moves else None


def by_move(v: Verdict, heard: Heard) -> bool:
    """They name the move, or another way to take on the same square."""
    board, blow = scene(v)
    if blow is None:
        return False
    named = []
    for x in heard.mentions:
        can = [m for m in dict.fromkeys(x.own_moves + x.foe_moves) if m in board.legal_moves]
        if len(can) <= 3:  # "The pawn" can mean a dozen moves. Only words that leave two or three of them name one.
            named += can
    return blow in named or bool(named) and all(m.to_square == blow.to_square for m in named)


def parts(v: Verdict, text: str) -> Parts:
    board, blow = scene(v)
    if blow is None:
        return Parts()
    hit = set(v.idea.targets) | ({blow.to_square} if board.is_capture(blow) else set())
    squares, spoken = set(words.read_squares(text)), words.read_pieces(text, board, v.board.turn)
    targets, striker, others, stray, safe = squares & hit, blow.from_square in squares, [], "", []
    involved = {board.piece_type_at(s) for s in (*hit, blow.from_square)}
    for p in spoken:
        aim = hit & set(p.squares)
        if aim and not (aim <= targets and blow.from_square in p.squares):
            targets |= aim
        elif blow.from_square in p.squares:
            striker = True
        elif not aim:
            if any(board.color_at(s) == board.turn for s in p.squares):
                others.append(p.kind)
            if p.kind not in involved:
                stray = chess.piece_name(p.kind)
            elif len(p.squares) == 1:
                stray = f"{chess.piece_name(p.kind)} on {chess.square_name(p.squares[0])}"
            own = [s for s in p.squares if board.color_at(s) == v.board.turn]
            safe += own if len(own) == 1 else []
    return Parts(frozenset(targets), striker, tuple(others), stray, tuple(safe))


def hands(v: Verdict, heard: Heard) -> set[chess.PieceType]:
    """The pieces that do the taking, in their words. "The knight takes" can be one of their own; then it does not count."""
    mine = {v.board.piece_type_at(m.from_square) for x in heard.mentions for m in x.own_moves}
    said = [m.group(1) or m.group(2) for m in _HAND.finditer(heard.text.replace("\u2019", "'"))]
    kinds = [(chess.PIECE_NAMES.index(k.lower().rstrip("s")), bool(_BELONGS.match(words))) for words in said for k in re.findall(rf"\b{_KIND}s?\b", words, re.I)]
    return {kind for kind, theirs in kinds if theirs or kind not in mine}


def wrong_hand(v: Verdict, said: set[chess.PieceType], names: Names) -> str:
    """"Her bishop just takes it", and it is the rook. The bishop does not even look there. A sentence, or nothing if it fits."""
    board, blow = scene(v)
    if v.kind == "missed" or blow is None or not said or board.piece_type_at(blow.from_square) in said:
        return ""
    for kind in sorted(said, reverse=True):
        theirs = board.pieces(kind, board.turn)
        if any(blow.to_square in board.attacks(s) for s in theirs) or any(m.to_square == blow.to_square and m.from_square in theirs for m in board.legal_moves):
            return ""  # it does look there: then `_barred` knows more, or it is another way to do it
    kind = max(said)
    piece, square, n = chess.piece_name(kind), chess.square_name(blow.to_square), len(board.pieces(kind, board.turn))
    if not board.is_capture(blow):
        return f"It is not the {piece}."
    if n == 0:
        return f"{names.foe} has no {piece} any more."
    return f"{names.foe}'s {piece} does not reach {square}." if n == 1 else f"None of {names.foe}'s {piece}s can take on {square}."


def takes_back(v: Verdict, text: str) -> tuple[Back, str] | None:
    """"If he takes, I take back with the pawn": is there such a pawn? And the rest of what they say."""
    board, blow = scene(v)
    m = RETAKES.search(text := text.replace("\u2019", "'"))
    if not m or v.kind == "missed" or blow is None or not board.is_capture(blow):
        return None
    after = board.copy(stack=False)
    after.push(blow)
    can = dict.fromkeys(after.piece_type_at(x.from_square) for x in after.legal_moves if x.to_square == blow.to_square)
    return Back(blow.to_square, next((chess.PIECE_NAMES.index(g.lower()) for g in m.groups() if g), None), tuple(can)), text[: m.start()] + text[m.end():]


def complete(v: Verdict, text: str, got: Parts, shown: bool = False) -> bool:
    """Is that the whole answer? `shown`: she has already told them which piece it is about."""
    board, blow = scene(v)
    if blow is None:
        return False
    if v.plain:
        return v.plain in _PLAIN and bool(_PLAIN[v.plain].search(text))
    if v.idea.gain >= MATE_GAIN:
        return bool(_MATE.search(text)) and (got.striker or blow.to_square in words.read_squares(text) or v.idea.id == "backrank" and "back" in text.lower())
    if set(v.idea.targets) <= {blow.to_square} and board.is_capture(blow):  # something is simply taken
        return bool(got.targets) and (got.striker or not got.others and bool(_FALLS.search(text))) or shown and got.striker
    if v.idea.id == "fork":
        return got.striker and (len(got.targets) >= 2 or bool(_BOTH.search(text)))
    return got.striker and bool(got.targets) and bool(re.search(_NAMED.get(v.idea.id, r"(?!)"), text, re.I))


def _barred(v: Verdict, kinds: tuple[chess.PieceType, ...], names: Names | None) -> Fact | None:
    """A piece they name looks at the right square, but may not leave its place."""
    board, blow = scene(v)
    if blow is None or names is None:
        return None
    for square in board.attackers(board.turn, blow.to_square):
        if board.piece_type_at(square) in kinds and square != blow.from_square and (why := refused(board, square, blow.to_square, names)):
            return why
    return None


async def assess(llm: LLM, v: Verdict, heard: Heard, truth: list[Fact], *, strict: bool = False, shown: bool = False, names: Names | None = None) -> Answer:
    """`strict`: nobody has asked them yet, so only a clear answer counts. `shown`: she has told them which piece it is about."""
    got, denies = parts(v, heard.text), bool(_DENIES.search(_TAG.sub("", heard.text.replace("\u2019", "'"))))
    barred = None if denies else _barred(v, got.others, names)
    said = set() if denies or names is None else hands(v, heard)
    wrong = wrong_hand(v, said, names) if said else ""
    if said:
        board, blow = scene(v)
        got = replace(got, striker=not wrong and (got.striker or blow is not None and board.piece_type_at(blow.from_square) in said))
    done = lambda verdict: Answer(verdict, got.targets, got.striker, barred, got.stray, got.safe, wrong)  # noqa: E731
    if not denies and not wrong and (by_move(v, heard) or complete(v, heard.text, got, shown)):
        return done("found")
    if wrong:
        return done("partly" if got.targets else "other")
    if heard.intent in ("no_idea", "hint", "tell_me", "simpler", "feeling") and not heard.problem:
        return done("none")
    touched = bool(got.targets or got.striker) and not denies
    answer = await llm.json(SYSTEM, "TRUE ANSWER: " + " ".join(f.text for f in truth[:3]) + f"\nTHE STUDENT SAID: {heard.text}", SCHEMA, max_tokens=80)
    if answer is None:
        return done("partly" if touched else "none")
    result = {"same": "found", "part": "partly", "different": "partly" if touched else "other", "no_answer": "none"}[answer["match"]]
    if result == "found" and strict and not (got.striker and (got.targets or _MATE.search(heard.text) or _BOTH.search(heard.text))):
        result = "partly"
    return done(result)


def by_board(v: Verdict, move: chess.Move) -> bool:
    """The student showed the reply on the board."""
    return bool(v.reply.moves) and move.to_square == v.reply.moves[0].to_square and move.from_square == v.reply.moves[0].from_square
