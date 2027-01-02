"""Does this text say anything false about the board, and does it give something away?

Everything the tutor is about to say passes through `check`. reading.py turns each sentence into claims ("her bishop on c4
attacks f7"); `_Judge` proves every one of them on the board or finds it among the facts the writer was given. What cannot
be read or proven is sent back with a reason. leaks.py looks for what must stay secret.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.leaks import given_away, moves_in
from luft.board.model import VALUE, Fact, Names
from luft.board.reading import (
    ANSWERS,
    ANY,
    CHESS_WORDS,
    PIECE,
    SQUARE,
    Claim,
    Thing,
    is_general,
    is_idle,
    read,
    sentences,
    spoken,
    word_set,
)

log = logging.getLogger(__name__)

# ---------------------------------------------------------------- the contract


@dataclass(frozen=True)
class Problem:
    kind: str  # false (contradicts the board), unsupported (nothing proves it), leak (gives a secret away)
    sentence: str
    why: str  # one short sentence that can be handed back to the writer


@dataclass(frozen=True)
class Context:
    """What the text may be about. Only `names` is needed; without boards every statement needs a cited fact."""

    names: Names
    now: chess.Board | None = None  # what the student sees
    before: chess.Board | None = None  # the position before the move that led to `now`
    line: tuple[chess.Board, ...] = ()  # the positions along the line that is being shown
    cited: tuple[Fact, ...] = ()  # what the writer was told
    secret: tuple[Fact, ...] = ()  # what must not be given away yet
    played: chess.Move | None = None  # the student's move the talk is about, played on `before`


def check(text: str, ctx: Context) -> list[Problem]:
    """Everything that is wrong with this text. An empty list means it may be said. Never raises."""
    problems = []
    try:
        judge = _Judge(ctx)
        for sentence in sentences(text):
            problems += [Problem(kind, sentence, why) for kind, why in judge.sentence(sentence)]
        problems += _never_moved(text, ctx) + _never_resigned(text, ctx)
        problems += [Problem("leak", sentence, why) for sentence, why in given_away(text, ctx.names, ctx.now, ctx.before, ctx.cited, ctx.secret)]
    except Exception:  # what breaks the check has not been checked, so it may not be said
        log.exception("no verdict on %r", text)
        problems.append(Problem("unsupported", text, "this could not be checked; say it in plainer words"))
    return problems


_YOU_MOVED = re.compile(r"\b(?:before|when|after|since|once|until|now that|by the time) you(?:'ve| have| had)? (?:just |first )?(?:moved|pushed|played|put|brought out|developed|let go of|touched|shifted|advanced) "
                        r"(?:(?:the|your|that|this) (king|queen|rook|bishop|knight|pawn)\b|(it|that one|this one)\b)", re.I)
_ANY_PIECE = re.compile(r"\b(king|queen|rook|bishop|knight|pawn)s?\b", re.I)


def _never_moved(text: str, ctx: Context) -> list[Problem]:
    """"Before you moved it, where could that bishop go?" It was the pawn that they moved."""
    if ctx.before is None or not (move := ctx.played or (_step(ctx.before, ctx.now) if ctx.now else None)) or ctx.before.color_at(move.from_square) != ctx.names.you:
        return []
    piece = chess.piece_name(ctx.before.piece_type_at(move.from_square))
    for m in _YOU_MOVED.finditer(text.replace("\u2019", "'")):
        named = m.group(1) or next((x[-1] for x in (_ANY_PIECE.findall(text[: m.start()]), _ANY_PIECE.findall(text[m.end():])[:1]) if x), piece)
        if named.lower() != piece:
            return [Problem("false", text, f"they did not move the {named.lower()}, it was the {piece}")]
    return []


_RESIGNED = re.compile(r"\b(you|he|she|they|[A-Z]\w+)(?: (?:just|have|has|had|then|only|simply|finally))* (?:resign(?:ed)?|gave up|give up)\b")


def _never_resigned(text: str, ctx: Context) -> list[Problem]:
    """"When he resigned, what did you feel?" It was the student who did."""
    for m in _RESIGNED.finditer(text):
        who = "You" if m[1] in ("you", "You") else ctx.names.foe
        if not any(f"{who} resigned" in f.text for f in ctx.cited):
            return [Problem("unsupported", text, "nothing you were told says who resigned")]
    return []


def _each_of(t: Thing) -> bool:
    """"Both rooks", "all your pieces", and just as well "your knights": what is said has to be true of every one of them."""
    return t.every or t.sort == "piece" and t.colour is not None and not t.some and t.number is None and t.words.endswith(("s", "men"))


def judge_of(ctx: Context) -> _Judge:
    """A judge for single claims, whoever makes them."""
    return _Judge(ctx)


# ---------------------------------------------------------------- positions, and how one follows from another


class _Stage:
    """A position and the move that led to it. What happens in a sentence adds new stages behind the real one."""

    def __init__(self, board: chess.Board, parent: _Stage | None = None, move: chess.Move | None = None):
        self.board, self.parent, self.move = board, parent, move
        self.key = (board.board_fen(), board.turn)

    def play(self, move: chess.Move) -> _Stage:
        board = _to_move(self.board, self.board.color_at(move.from_square)).copy(stack=False)
        board.push(move)
        return _Stage(board, self, move)

    def line(self) -> list[_Stage]:
        return [self, *(self.parent.line() if self.parent else [])]


def _to_move(board: chess.Board, colour: chess.Color | None) -> chess.Board:
    """The same position with `colour` to move. An empty square has no colour and changes nothing."""
    if colour is None or board.turn == colour:
        return board
    board = board.copy(stack=False)
    board.turn, board.ep_square = colour, None
    return board


def _earlier(board: chess.Board) -> chess.Board:
    board = board.copy()
    board.pop()
    return board


def _step(a: chess.Board, b: chess.Board) -> chess.Move | None:
    """The legal move that leads from a to b."""
    for move in a.generate_castling_moves():  # two pieces move at once
        after = a.copy(stack=False)
        after.push(move)
        if after.board_fen() == b.board_fen():
            return move
    mover = a.turn
    if b.turn == mover:
        return None
    gone, new = a.occupied_co[mover] & ~b.occupied_co[mover], b.occupied_co[mover] & ~a.occupied_co[mover]
    if not gone or not new:
        return None
    for move in a.generate_legal_moves(gone, new):
        after = a.copy(stack=False)
        after.push(move)
        if after.board_fen() == b.board_fen():
            return move
    return None


# ---------------------------------------------------------------- is it true?

_OFFICERS = frozenset({chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN})
_SLIDERS = frozenset({chess.BISHOP, chess.ROOK, chess.QUEEN})
_KING = frozenset({chess.KING})
_CENTRE = chess.BB_CENTER | chess.BB_C3 | chess.BB_C4 | chess.BB_C5 | chess.BB_C6 | chess.BB_F3 | chess.BB_F4 | chess.BB_F5 | chess.BB_F6 | chess.BB_D3 | chess.BB_E3 | chess.BB_D6 | chess.BB_E6
_RIM = chess.BB_RANK_1 | chess.BB_RANK_8 | chess.BB_FILE_A | chess.BB_FILE_H

Verdict = tuple[bool | None, str]  # proven, contradicted or neither; and why not
_YES: Verdict = (True, "")


class _Judge:
    """Decides the claims of one text, in order, and remembers what the text has been talking about."""

    square: chess.Bitboard | None = None  # the empty square that was spoken of last

    def __init__(self, ctx: Context):
        self.names, self.you, self.ctx = ctx.names, ctx.names.you, ctx
        self.places: dict[tuple[str, bool], _Stage] = {}  # every position we know of
        self.before, self.now = self._stage(ctx.before), self._stage(ctx.now)
        if self.now and ctx.now.move_stack and not self.before:
            self.before = self._stage(_earlier(ctx.now))
        self.shown = [self._stage(b) for b in ctx.line]  # what is being played out
        self.facts: list[tuple[Fact, _Stage | None]] = []
        self.sayings: set[tuple[str, ...]] = set()  # the sentences of the facts, and the questions that go with them
        for fact in ctx.cited:
            self.facts.append((fact, self._stage(chess.Board(fact.fen)) if fact.fen else self.now))
            for text in (fact.text, *fact.data.get("ask", ()), *fact.data.get("whole", ())):
                self.sayings |= {spoken(s, self.names) for s in sentences(text)}
        starts = [self._start(fact) for fact, _ in self.facts]
        self._link()
        self.known = {(s.parent.key, s.move) for s in [*self.shown, self.now] if s and s.parent and s.move}
        for (fact, stage), start in zip(self.facts, starts, strict=True):
            self._learn(fact, start or stage)
        self.mentions: list[tuple[_Stage, chess.Square, str]] = []  # pieces the text has named, the latest last
        self.open: tuple[_Stage, list[chess.Square]] | None = None  # 'one of your pieces': which one is still open
        self.imagined: _Stage | None = None  # where the moves named in the text lead
        self.fresh = False  # a move was named in this very sentence
        self.last: tuple[Claim, _Stage | None] | None = None
        self.repeating = False
        self.asked = ""  # the sentence before was a question about the board
        self.chess = False  # a chess word has been said

    def _stage(self, board: chess.Board | None) -> _Stage | None:
        if board is None:
            return None
        stage = _Stage(board)
        return self.places.setdefault(stage.key, stage)

    def _start(self, fact: Fact) -> _Stage | None:
        """Facts about a move carry the position before it."""
        for name in ("before", "from"):
            if isinstance(fen := fact.data.get(name), str) and fen.count("/") == 7:
                return self._stage(chess.Board(fen))
        return None

    def _link(self) -> None:
        """Find out which position follows from which."""
        for stage in self.places.values():
            for origin in self.places.values():
                if not stage.parent and stage not in origin.line() and chess.popcount(origin.board.occupied ^ stage.board.occupied) <= 4 and (move := _step(origin.board, stage.board)):
                    stage.parent, stage.move = origin, move

    def _learn(self, fact: Fact, stage: _Stage | None) -> None:
        """The moves a cited fact speaks of. Its proof may hold more than it says, so that is left alone."""
        for name, value in fact.data.items():
            at = stage
            for move in moves_in(value) if name not in ("proof", "ask", "whole") else ():
                if not at or not at.board.piece_at(move.from_square) or not _to_move(at.board, at.board.color_at(move.from_square)).is_legal(move):
                    break
                self.known.add((at.key, move))
                at = self._stage(at.play(move).board)

    # -- one sentence

    def sentence(self, sentence: str) -> list[tuple[str, str]]:
        self.fresh = False
        out: list[tuple[str, str]] = []
        said = spoken(sentence, self.names)
        # "Now it is not." is only the fact's own sentence when the one before it was, too.
        repeated = self.repeating = said in self.sayings and (self.repeating or any(w in PIECE or SQUARE.fullmatch(w) for w in said) or not set(said) & word_set("it this that they them these those"))
        claims = read(sentence, self.names)
        if self.asked and said and (said[0] in ("yes", "no") or not set(said) - ANSWERS):
            verdict, why = self._answer(said[0])
            if verdict is not True:
                return [("false" if verdict is False else "unsupported", why)]
            if not set(said) - ANSWERS:
                self.asked = ""
                return []
        chess_words = bool(CHESS_WORDS.search(" ".join(said)))
        self.asked = sentence.strip() if sentence.rstrip().endswith("?") and chess_words else ""
        idle = not chess_words and not self.mentions
        self.chess = self.chess or chess_words
        for claim in claims:
            verdict, why = self.decide(claim)
            if verdict is True or repeated or (idle and is_idle(claim) and not (self.chess and (claim.what == "tally" or claim.a and claim.a[0].words == "my"))) or (not self.places and is_general(claim)) or self.told(claim, verdict is False):
                continue
            out.append(("false" if verdict is False else "unsupported", why))
        return list(dict.fromkeys(out))[:2]

    def _answer(self, word: str) -> Verdict:
        """'Is the rook on b7 protected? No.': the question, read as a statement, has to be true or false."""
        asks = re.match(r"(?:(?:and|so|now|but|well|then),? )*(?=(?:is|are|do|does|can|could|has|have|was|were|did|will)\b)", self.asked, re.I)
        claims = [c for c in read(f"why {self.asked[asks.end():]}", self.names) if c.what != "exists"] if asks and word in ("yes", "no") else []
        if not claims or word == "no" and len(claims) > 1:
            return None, "answer your own question in a full sentence"
        for claim in claims:
            claim = claim if word == "yes" else replace(claim, no=not claim.no)
            verdict, why = self._aside(claim)
            if verdict is not True and not self.told(claim, verdict is False):
                return verdict, why
        return _YES

    def decide(self, c: Claim) -> Verdict:
        found = self.prove(c)
        if found[0] is not True and self.square and any(t.sort == "it" for t in c.b):  # "Look at d5. Your bishop covers it."
            there = replace(c, b=tuple(Thing("square", where=self.square, words="it") if t.sort == "it" else t for t in c.b))
            found = _YES if self.prove(there)[0] is True else found
        if found[0] is not True and self.open and any(t.sort in ("it", "this") for t in (*c.a, *c.b)):
            # "One of your pieces is attacked, and nothing protects it.": one piece has to fit everything that is said
            stage, squares = self.open
            for square in squares:
                self.mentions.append((stage, square, "b"))
                if self.prove(c)[0] is True:
                    self.open, found = (stage, [s for s in squares if s != square]), _YES
                    break
        if c.what not in ("again", "unread", "remark", "pronoun", "exists", "noted", "turn"):
            self.last = (c, self.imagined if self.imagined and self.fresh else self._stages(c)[0] if self._stages(c) else None)
        return found

    def prove(self, c: Claim) -> Verdict:
        """The board's answer. What has no test of its own can only come from a cited fact."""
        if c.more.get("named"):
            return self._a_move(c)
        if c.what in ("attack", "defend", "guard", "touch", "state", "pin"):
            for side, things in (("a", c.a), ("b", c.b)):
                for i, t in enumerate(things):
                    if t.sort == "piece" and t.words.startswith("both ") and t.words.endswith("s"):
                        return self._both(c, side, i)
        test = getattr(self, "_" + c.what.replace(" ", "_").replace("-", "_"), None)
        return test(c) if test else (None, "nothing you were told says so")

    def told(self, c: Claim, denied: bool = False) -> bool:
        """Was exactly this said in a cited fact? Same statement, same pieces, same side of yes and no.

        When the board denies it, the fact only counts if the board seems to deny the fact as well: facts are true, so
        then it is the test that is too simple.
        """
        if c.what == "again":
            return False
        if c.what in ("unread", "remark"):
            said = re.sub(r"(?: (?:now|here|either|any|more|at|all))+$", "", c.more["words"])  # "it does not hurt you now", any more
            said = said if len(said.split()) > 3 else c.more["words"]
            return any(said in " ".join(spoken(f.text, self.names)) for f, _ in self.facts)
        for fact, stage in self.facts:
            for f in (x for s in sentences(fact.text) for x in read(s, self.names)):
                if f.what == c.what and f.no == c.no and f.n == c.n and _tool(c) & _tool(f) and self._alike(c, f, stage) and not (denied and (c.when == "can" != f.when or self._aside(f)[0] is not False)):
                    return True
        return False

    def _aside(self, c: Claim) -> Verdict:
        """Judge a claim without letting it change what the text is about."""
        kept = self.mentions[:], self.open, self.imagined, self.fresh, self.last
        found = self.prove(c)
        self.mentions, self.open, self.imagined, self.fresh, self.last = kept
        return found

    def _alike(self, c: Claim, f: Claim, stage: _Stage | None) -> bool:
        if c.what == "state" and _MEANING.get(c.more["state"], c.more["state"]) != _MEANING.get(f.more["state"], f.more["state"]):
            return False
        if c.what == "idea":
            return c.a[0].words == f.a[0].words
        if c.what in ("balance", "castle", "castled", "turn"):
            return c.more.get("diff") == f.more.get("diff") and c.more.get("wing") == f.more.get("wing") and [x.colour for x in c.a] == [x.colour for x in f.a]
        if any(c.more.get(k) != f.more.get(k) for k in ("verb", "check", "mate", "free", "to", "from", "at", "line", "how", "where") if c.more.get(k)):
            return False
        return all(self._same(x, y, stage) for x, y in ((c.a, f.a), (c.b, f.b)))

    def _same(self, mine: tuple[Thing, ...], theirs: tuple[Thing, ...], stage: _Stage | None) -> bool:
        if len(mine) > len(theirs):
            return False
        for thing in mine:
            for other in theirs:
                if {thing.sort, other.sort} <= {"side", "who", "them"}:
                    if thing.colour == other.colour:
                        break
                elif thing.sort in ("it", "this") and not self.mentions and other.sort in ("piece", "square"):
                    break  # "It is attacked once.", when a fact says so of some piece
                elif stage and set(self.find(thing, stage)) & set(self.find(other, stage)) and thing.sort not in ("side", "who", "them") and other.sort not in ("side", "who", "them"):
                    break
            else:
                return False
        return True

    # -- which position, which pieces

    def _stages(self, c: Claim) -> list[_Stage]:
        if c.more.get("seen"):
            stages = [self.now, self.before, *self.places.values()]
        elif c.when in ("past", "could have"):
            stages = [self.before, *([self.before.parent] if self.before else [])]
        elif self.imagined and self.fresh:
            stages = [self.imagined]
        elif c.when == "will" and "from" not in c.more:
            stages = [self.imagined, *self.shown, self.now]
        else:
            stages = [self.imagined, self.now]
        return [s for s in stages if s]

    def carry(self, square: chess.Square, start: _Stage, end: _Stage) -> chess.Square | None:
        """Where the piece that stands on `square` in one position stands in another."""
        if start is end:
            return square
        down = end.line()
        for stage in start.line():
            if stage in down:
                for step in reversed(down[:down.index(stage)]):
                    if step.move and step.move.to_square == square and step.move.from_square != square:
                        return None  # taken
                    if step.move and step.move.from_square == square:
                        square = step.move.to_square
                return square
            if stage.move and stage.move.to_square == square:
                square = stage.move.from_square
        return square if start.board.piece_at(square) == end.board.piece_at(square) else None

    def mention(self, stage: _Stage, squares: Iterable[chess.Square], role: str) -> None:
        self.mentions += [(stage, s, role) for s in squares]
        del self.mentions[:-12]

    def recall(self, stage: _Stage, role: str = "", fits: Callable[[chess.Piece], bool] = lambda p: True, named: bool = False) -> list[chess.Square]:
        """What 'it' can be here, the likeliest first: what was named, otherwise the piece that has just moved."""
        out: list[chess.Square] = []
        latest = [m for m in reversed(self.mentions)]
        if role:  # of the last two pieces, the one that played the same part
            latest[:2] = sorted(latest[:2], key=lambda m: m[2] != role)
        for origin, square, _ in latest:
            here = self.carry(square, origin, stage)
            if here is not None and here not in out and (piece := stage.board.piece_at(here)) and fits(piece):
                out.append(here)
        if not out and not named and stage.move and (piece := stage.board.piece_at(stage.move.to_square)) and fits(piece):
            out.append(stage.move.to_square)
        return out

    def find(self, t: Thing, stage: _Stage, role: str = "", fits: Callable[[chess.Piece], bool] = lambda p: True) -> list[chess.Square]:
        """The squares a noun can mean in this position."""
        b = stage.board
        if t.sort == "square":
            return list(chess.scan_forward(t.where))
        if t.sort in ("it", "this"):
            return self.recall(stage, role, fits)[:1]
        if t.sort == "who" and t.words in ("her", "she") and (queen := [s for s in self.recall(stage) if b.piece_type_at(s) == chess.QUEEN]) and (self.names.he != "she" or role):
            return queen[:1]
        if t.sort == "them" and (t.every or t.number or t.words == "they" and not t.colour or len(self.mentions) > 1 and self.names.he != "they"):
            return self.recall(stage)[:t.number or 2]
        if t.sort in ("side", "who", "them"):
            return list(chess.scan_forward(b.occupied_co[t.colour]))
        if t.sort in ("nobody", "somebody"):
            mask = b.occupied if t.colour is None else b.occupied_co[t.colour]
            return [s for s in chess.scan_forward(mask) if self._near(t, s, stage)]
        kinds = t.kinds
        if t.sort == "one":
            spoken = [b.piece_type_at(s) for s in self.recall(stage)] or [k for m in reversed(self.mentions) if (k := m[0].board.piece_type_at(m[1]))]
            if not spoken:
                return []
            kinds = frozenset(spoken[:1])
        elif t.sort != "piece":
            return []
        mask = b.occupied if t.colour is None else b.occupied_co[t.colour]
        found = [s for s in chess.scan_forward(mask & t.where) if b.piece_type_at(s) in kinds and self._near(t, s, stage)]
        if t.other and self.mentions:
            found = [s for s in found if s not in self.recall(stage)[:1]] or found
        if len(found) > 1 and not (t.some or _each_of(t) or t.number or t.where != chess.BB_ALL or t.near or t.other):
            found = self._closest(found, stage)
        return found

    def _closest(self, found: list[chess.Square], stage: _Stage) -> list[chess.Square]:
        """'The knight', when there are two: the one that was named, that a fact is about, or that has just moved."""
        named = [s for s in self.recall(stage, named=True) if s in found]
        if named:
            return named[:1]
        cited = {here for f, origin in self.facts if origin for s in f.squares if (here := self.carry(s, origin, stage)) is not None}
        cited |= {chess.parse_square(q) for f, origin in self.facts if origin is stage for q in SQUARE.findall(f.text)}
        if self.soft:
            return found
        if some := [s for s in found if s in cited]:
            return some
        if stage.move and stage.move.to_square in found:
            return [stage.move.to_square]
        return found

    soft = False  # 'the rook takes': when nobody has named a rook yet, it is the one that can

    def _near(self, t: Thing, s: chess.Square, stage: _Stage) -> bool:
        b = stage.board
        for how, *rest in t.near:
            if how == "state":
                name = rest[0].removeprefix("not ")
                if self._is(name, s, stage)[0] is not (not rest[0].startswith("not ")):
                    return False
            elif how == "place":
                if not any(_placed(b, rest[0], s, o) for x in rest[1] for o in self.find(x, stage)):
                    return False
            else:
                rel, others = rest
                for x in others:
                    pairs = [(s, o) if how == "does" else (o, s) for o in self.find(x, stage, "b", lambda p, rel=rel: self._fits(rel, b.piece_at(s), p))]
                    if not any(_relates(b, rel, p, q, x.sort == "square") for p, q in pairs):
                        return False
        return True

    @staticmethod
    def _fits(rel: str, first: chess.Piece | None, second: chess.Piece) -> bool:
        """Only the other side is attacked, only the own side is defended."""
        return not first or rel not in ("attack", "defend") or (first.color != second.color) == (rel == "attack")

    # -- naming things for the writer

    def name(self, t: Thing | None, square: chess.Square | None = None, stage: _Stage | None = None) -> str:
        if square is not None and stage and stage.board.piece_at(square):
            return words.piece_at(stage.board, square, self.names)
        if t is None or t.sort in ("it", "this", "one", "who", "them"):
            return t.words if t and t.words else "it"
        if t.sort == "side":
            return "you" if t.colour == self.you else self.names.foe
        if t.sort == "square":
            return chess.square_name(next(chess.scan_forward(t.where)))
        kind = chess.piece_name(next(iter(t.kinds))) if len(t.kinds) == 1 else "piece"
        where = f" on {chess.square_name(next(chess.scan_forward(t.where)))}" if chess.popcount(t.where) == 1 else ""
        return f"{self.names.owner(t.colour) if t.colour is not None else 'the'} {kind}{where}"

    def missing(self, t: Thing, stage: _Stage) -> str:
        """Why there is no such piece."""
        kind = chess.piece_name(next(iter(t.kinds))) if len(t.kinds) == 1 else "piece"
        b = stage.board
        if chess.popcount(t.where) == 1:
            square = next(chess.scan_forward(t.where))
            place = chess.square_name(square)
            if not (real := b.piece_at(square)):
                return f"there is no {kind} on {place}"
            if real.piece_type in t.kinds and t.colour is not None and real.color != t.colour:
                return f"the {kind} on {place} is {'yours' if real.color == self.you else self.names.owner(real.color)}, not {'yours' if t.colour == self.you else self.names.owner(t.colour)}"
            if real.piece_type in t.kinds:
                return f"that is not true of {words.piece_at(b, square, self.names)}"
            return f"{words.piece_at(b, square, self.names).removesuffix(' on ' + place)} is on {place}, not a {kind}"
        owner = "" if t.colour is None else "you have" if t.colour == self.you else f"{self.names.foe} has"
        if t.near or t.where != chess.BB_ALL:
            return f"there is no such {kind}"
        return f"{owner} no {kind}" if owner else f"there is no {kind}"

    # -- existence, numbers, material

    def _unread(self, c: Claim) -> Verdict:
        said = c.more["words"].replace(" foe's ", f" {self.names.foe}'s ").replace(" foe ", f" {self.names.foe} ")
        return None, f'nothing you were told says "{said.strip()}"; use plainer words or leave it out'

    def _remark(self, c: Claim) -> Verdict:
        """'It is doing no work at all.' is talk, unless 'it' is a piece that was named."""
        return self._unread(c) if self.mentions else _YES

    def _pronoun(self, c: Claim) -> Verdict:
        return False, f"{self.names.foe} is {self.names.he}, not {c.more['said']}"

    def _exists(self, c: Claim) -> Verdict:
        t = c.a[0]
        if t.sort == "tutor":
            return False, f"the pieces belong to the student and {self.names.foe}, not to you; say whose they are"
        stages = self._stages(c) + ([s for s in (self.now, self.before) if s] if c.more.get("asked") and c.when == "past" else [])
        if not stages:
            return None, "you cannot see a board right now"
        for stage in stages:
            found = self.find(t, stage)
            enough = bool(found) if t.number in (None, 0) or t.some or t.sort == "one" else len(found) == t.number if t.number > 1 else len(found) == 1 if t.only else bool(found)
            if enough != c.no:
                self.mention(stage, found if len(found) <= 3 else [], "a")
                return _YES
        if c.no:
            return False, f"there is one: {self.name(t, found[0], stage)}"
        if t.sort == "one":
            return None, "it is not clear which piece you mean; name it"
        if t.number and found:
            return False, f"the count is wrong: it is {words.number(len(found))}"
        return False, self.missing(t, stages[0])

    def _noted(self, c: Claim) -> Verdict:
        """A square was named: 'it' may be what stands there."""
        self.square = c.a[0].where
        if self.now:
            self.mention(self.now, [s for s in self.find(c.a[0], self.now) if self.now.board.piece_at(s)][:1], "b")
        return _YES

    def _number(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            colour = self._side(c.a[0], stage)
            if colour is None:
                break
            b, kinds = stage.board, c.more["kinds"]
            kinds = _OFFICERS if kinds == ANY else kinds
            n = sum(len(b.pieces(k, colour)) for k in kinds)
            if n == c.n:
                self.mention(stage, [s for k in kinds for s in b.pieces(k, colour)][:4], "a")
                return _YES
            what = chess.piece_name(next(iter(kinds))) if len(kinds) == 1 else "piece"
            return False, f"{'you have' if colour == self.you else self.names.foe + ' has'} {words.number(n)} {what}{'s' * (n != 1)}, not {words.number(c.n)}"
        return None, "it is not clear whose pieces you count"

    def _side(self, t: Thing, stage: _Stage) -> chess.Color | None:
        if t.colour is not None:
            return t.colour
        found = self.find(t, stage)
        return stage.board.color_at(found[0]) if found else None

    def _balance(self, c: Claim) -> Verdict:
        said = {k: n for k, n in c.more["diff"].items() if n}
        for stage in self._stages(c):
            colour = self._side(c.a[0], stage)
            if colour is None:
                break
            real = {k: len(stage.board.pieces(k, colour)) - len(stage.board.pieces(k, not colour)) for k in chess.PIECE_TYPES[:-1]}
            minor = real[chess.KNIGHT] + real[chess.BISHOP]
            exact = {k: n for k, n in real.items() if n}
            rough = {k: n for k, n in {**{k: n for k, n in real.items() if k not in (chess.KNIGHT, chess.BISHOP)}, 0: minor}.items() if n}
            if (said == exact or (said == rough and not {chess.KNIGHT, chess.BISHOP} & said.keys())) != c.no:
                return _YES
            up, down = [_some(k, n) for k, n in exact.items() if n > 0], [_some(k, -n) for k, n in exact.items() if n < 0]
            truth = "material is even" if not exact else f"{'you have' if colour == self.you else self.names.foe + ' has'} {words.join(up) or 'nothing'} for {words.join(down) or 'nothing'}"
            return False, f"the material is wrong: {truth}"
        return None, "nothing you were told says who has more material"

    # -- states

    def _state(self, c: Claim) -> Verdict:
        name, t = c.more["state"], c.a[0]
        if name in _SIDE_STATES and (t.sort in ("side", "who", "them", "this", "it") or t.words == "material"):
            return self._standing(c, name)
        stages = self._stages(c)
        if not stages:
            return None, "you cannot see a board right now"
        if name == "gone":  # it was there a move ago
            return any(s.parent and self.find(t, s.parent) and not self.find(t, s) for s in stages) != c.no, f"{self.name(t)} is still on the board"
        verdict: Verdict = (None, f"nothing proves that {self.name(t)} is {name}")
        for stage in stages:
            verdict = self._all(c, stage, lambda s, stage=stage: self._line_state(name, s, stage) if t.sort == "line" else self._is(name, s, stage))
            # "no longer": it was so before
            if verdict[0] is True and c.more.get("before") and not (self.before and self._all(replace(c, no=not c.no), self.before, lambda s: self._is(name, s, self.before))[0]):
                return False, f"{self.name(t)} was not {name} before either"
            if verdict[0] is True:
                break
        return verdict

    def _all(self, c: Claim, stage: _Stage, test: Callable[[chess.Square], Verdict]) -> Verdict:
        """One statement about every thing in `c.a`, with 'both', 'nothing' and 'not' taken into account."""
        for t in c.a:
            if t.sort == "line":
                if c.what != "state":
                    return None, "say which square you mean"
                truth, why = test(t.where)
                if truth is None or truth == c.no:
                    return (None if truth is None else False), why
                continue
            squares = self.find(t, stage, "" if t.sort == "square" else "b")
            if not squares and t.sort != "nobody":
                return (False, self.missing(t, stage)) if t.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            results = [(s, *test(s)) for s in squares]
            good = [s for s, truth, _ in results if truth is not None and truth != c.no]
            if t.sort == "nobody":
                if any(truth is not False for _, truth, _ in results):
                    return False, f"that is true of {words.piece_at(stage.board, good[0], self.names)}" if good else "that cannot be proven"
                continue
            need = len(squares) if _each_of(t) or t.sort == "them" or (c.no and not t.some) else t.number if t.number and t.number > 1 else 1
            if t.sort == "side":
                need = len(squares)
            exact = t.number is not None and t.number > 1 or t.only
            if len(good) < need or (exact and len(good) != (t.number or 1)):
                bad = next(((s, truth, why) for s, truth, why in results if s not in good), (None, None, "the count is wrong"))
                return (None if bad[1] is None and bad[0] is not None else False), bad[2] or "that is not so"
            self.mention(stage, good[:3], "b")
        return _YES

    def _is(self, name: str, s: chess.Square, stage: _Stage) -> Verdict:
        """Is the piece on this square loose, pinned, trapped ...?"""
        b, piece = stage.board, stage.board.piece_at(s)
        here = chess.square_name(s)
        if name in ("empty", "occupied"):
            return (piece is None) == (name == "empty"), f"there is a piece on {here}" if piece else f"{here} is empty"
        if name == "free":  # a free square, or a piece that can be had for nothing
            name = "empty" if piece is None else "hanging"
        if name == "safe" and piece is None:
            return (None, f"it is not clear for whom {here} is safe")
        if piece is None:
            return False, f"there is no piece on {here}"
        what = words.piece_at(b, s, self.names)
        mine, theirs = b.attackers(piece.color, s), b.attackers(not piece.color, s)
        if name in ("loose", "guarded") and piece.piece_type == chess.KING:
            return None, "a king is not protected by pieces"
        if name == "loose":
            return not mine, f"{what} is defended by {self._pieces(mine, stage)}" if mine else f"nothing defends {what}"
        if name == "guarded":
            return bool(mine), f"nothing defends {what}" if not mine else f"{what} is defended by {self._pieces(mine, stage)}"
        if name in ("attacked", "exposed"):
            return bool(theirs), f"nothing attacks {what}" if not theirs else f"{what} is attacked by {self._pieces(theirs, stage)}"
        takers = [q for q in theirs if self._legal(b, q, s)]
        if name == "hanging":
            if mine:
                cheap = any(VALUE[b.piece_type_at(q)] < VALUE[piece.piece_type] for q in takers)
                return (None if cheap else False), f"{what} is defended by {self._pieces(mine, stage)}"
            return bool(takers), f"nothing can take {what}" if not takers else f"{what} can be taken by {self._pieces(takers, stage)}"
        if name == "safe":
            return (True if not theirs else False if not mine else None), f"{what} is attacked by {self._pieces(theirs, stage)}" if theirs else f"nothing attacks {what}"
        if name == "unsafe":
            return (True if takers and not mine else None if theirs else False), f"nothing attacks {what}" if not theirs else f"{what} is defended by {self._pieces(mine, stage)}"
        if name == "pinned":
            pinned = b.is_pinned(piece.color, s) or bool(self._pinned_to(b, s))
            return pinned, f"{what} is not pinned" if not pinned else f"{what} is pinned"
        if name == "in check":
            return piece.piece_type == chess.KING and bool(theirs), f"{what} is not in check"
        moves = [m for m in _to_move(b, piece.color).generate_legal_moves(chess.BB_SQUARES[s])]
        if name in ("stuck", "blocked"):
            return not moves, f"{what} can still move" if moves else f"{what} cannot move"
        if name == "trapped":
            return self._caught(stage, s, moves), f"{what} still has a safe square"
        if name == "passed":
            ahead = [r for r in range(8) if (r > chess.square_rank(s)) == (piece.color == chess.WHITE) and r != chess.square_rank(s)]
            files = [f for f in range(8) if abs(f - chess.square_file(s)) <= 1]
            free = piece.piece_type == chess.PAWN and not any(b.piece_at(chess.square(f, r)) == chess.Piece(chess.PAWN, not piece.color) for f in files for r in ahead)
            return free, f"{what} is not a passed pawn"
        if name in ("castled", "uncastled"):
            return self._has_castled(b, piece.color, name == "castled")
        cheaper = any(VALUE[b.piece_type_at(q)] < VALUE[piece.piece_type] for q in takers)
        if name == "outnumbered":
            return len(theirs) > len(mine), f"{what} has {words.number(len(theirs))} attackers and {words.number(len(mine))} defenders"
        if name == "underprotected":
            return bool(takers) and (len(theirs) > len(mine) or cheaper), f"{what} is protected well enough"
        if name == "in danger":
            return (True if takers and (not mine or cheaper) else None if theirs else False), f"nothing you were told says that {what} is in danger" if theirs else f"nothing attacks {what}"
        if name == "shut in":
            ahead = [q for q in b.attacks(s) if chess.square_rank(q) - chess.square_rank(s) == (1 if piece.color else -1)]
            return (True if ahead and all(b.color_at(q) == piece.color for q in ahead) else False if any(m.to_square in ahead for m in moves) else None), f"{what} can still step forward"
        if name == "forked":
            return any(len([o for o in b.attacks(q) if (p := b.piece_at(o)) and p.color == piece.color and p.piece_type != chess.PAWN]) > 1 for q in theirs) or None, f"{what} is not forked"
        return None, f"nothing you were told says that {what} is {name}"

    @staticmethod
    def _legal(b: chess.Board, a: chess.Square, to: chess.Square) -> bool:
        crown = chess.QUEEN if b.piece_type_at(a) == chess.PAWN and chess.square_rank(to) in (0, 7) else None
        return _to_move(b, b.color_at(a)).is_legal(chess.Move(a, to, crown))

    def _caught(self, stage: _Stage, s: chess.Square, moves: list[chess.Move]) -> bool | None:
        """No move takes this piece out of danger: wherever it goes, something cheaper or unanswered takes it."""
        for move in moves:
            after = stage.play(move).board
            piece, takers = after.piece_at(move.to_square), after.attackers(after.turn, move.to_square)
            won = VALUE.get(stage.board.piece_type_at(move.to_square), 0)
            lost = [q for q in takers if self._legal(after, q, move.to_square)]
            cheap = any(VALUE[after.piece_type_at(q)] < VALUE[piece.piece_type] - won for q in lost)
            if not lost or won >= VALUE[piece.piece_type] or (after.attackers(piece.color, move.to_square) and not cheap):
                return False
        return True

    def _pieces(self, squares: Iterable[chess.Square], stage: _Stage) -> str:
        return words.join([words.piece_at(stage.board, s, self.names) for s in squares][:3])

    @staticmethod
    def _pinned_to(b: chess.Board, s: chess.Square) -> list[tuple[chess.Square, chess.Square]]:
        """(pinner, what stands behind) when moving away would open the line to the king or to something bigger."""
        piece, out = b.piece_at(s), []
        for q in b.attackers(not piece.color, s):
            if b.piece_type_at(q) not in _SLIDERS:
                continue
            beyond = [o for o in chess.scan_forward(chess.ray(q, s) & b.occupied) if s in chess.SquareSet.between(q, o)]
            if beyond:
                nearest = min(beyond, key=lambda o: chess.square_distance(s, o))
                behind = b.piece_at(nearest)
                if behind.color == piece.color and VALUE[behind.piece_type] > VALUE[piece.piece_type]:
                    out.append((q, nearest))
        return out

    @staticmethod
    def _line_state(name: str, where: chess.Bitboard, stage: _Stage) -> Verdict:
        b = stage.board
        if where in chess.BB_FILES:
            letter = "abcdefgh"[chess.BB_FILES.index(where)]
            pawns = b.pawns & where
            if name in ("open", "closed", "empty", "half-open"):
                truth = {"open": not pawns, "closed": bool(pawns), "empty": not b.occupied & where, "half-open": bool(pawns) and not all(pawns & b.occupied_co[c] for c in chess.COLORS)}[name]
                return truth, f"there {'is a pawn' if chess.popcount(pawns) == 1 else 'are pawns' if pawns else 'is no pawn'} on the {letter}-file"
        elif chess.popcount(where) > 2 and where != chess.BB_ALL and name in ("open", "empty", "closed"):
            squares = list(chess.scan_forward(where))
            inside = where & ~chess.BB_SQUARES[squares[0]] & ~chess.BB_SQUARES[squares[-1]] & b.occupied
            return (not inside) == (name != "closed"), "something stands on that line" if inside else "nothing stands on that line"
        return None, "say which line you mean"

    def _standing(self, c: Claim, name: str) -> Verdict:
        """Who is better. Material and check can be seen; everything else has to come from a cited fact."""
        for stage in self._stages(c):
            b, t = stage.board, c.a[0]
            colour = self._side(t, stage) if t.sort in ("side", "who") else None
            if name == "even" and t.words == "material":
                even = all(len(b.pieces(k, True)) == len(b.pieces(k, False)) for k in chess.PIECE_TYPES)
                return even != c.no, "material is not even" if not even else "material is even"
            if name in ("mated", "stalemated"):
                truth = b.is_checkmate() if name == "mated" else b.is_stalemate()
                return truth != c.no, f"that is not {'mate' if name == 'mated' else 'stalemate'}" if not truth else "that is the end of the game"
            if name in ("castled", "uncastled") and colour is not None:
                truth, why = self._has_castled(b, colour, name == "castled")
                return (None if truth is None else truth != c.no), why
            if name == "in check":
                return self._in_check(replace(c, more={}))
            if t.sort == "it":
                if name in _SIDE_ONLY:
                    return None, f"nothing you were told says who is {name}"
                return self._all(c, stage, lambda s, stage=stage: self._is(name, s, stage))
        return None, f"nothing you were told says who is {name}"

    def _has_castled(self, b: chess.Board, colour: chess.Color, castled: bool) -> Verdict:
        who = self.names.owner(colour)
        king, home = b.king(colour), 0 if colour else 7
        at_home = king is not None and (b.has_castling_rights(colour) or king == chess.square(4, home))
        tucked = king is not None and chess.square_rank(king) == home and chess.square_file(king) in (1, 2, 6, 7) and not at_home
        if at_home:
            return not castled, f"{who} king has not castled"
        return (castled if tucked else None), f"{who} king stands on {chess.square_name(king)}"

    # -- one piece and another

    def _relation(self, c: Claim, rel: str) -> Verdict:
        stages = self._stages(c)
        if not stages:
            return None, "you cannot see a board right now"
        verdict: Verdict = (None, "nothing proves that")
        for stage in stages:
            if "from" in c.more and c.a and c.a[0].sort in ("piece", "it", "one", "who") and (moved := self._go_there(c, stage)):
                stage, c = moved, replace(c, a=(replace(c.a[0], sort="piece", where=c.more["from"], near=()),))
            elif c.when in ("can", "will", "if") and rel in ("attack", "defend", "guard", "touch"):
                verdict = self._pairs(c, rel, stage)
                nobody = c.a[0].sort == "nobody"
                if verdict[0] is True and c.when == "can" and nobody and self._could(replace(c, a=(replace(c.a[0], sort="somebody"),)), rel, stage):
                    return None, "one move can change that; speak only of what attacks it now"
                if verdict[0] is not True and not c.no and not nobody and (reached := self._could(c, rel, stage)):
                    self.imagined, self.fresh = reached, True
                    return _YES
                if verdict[0] is True:
                    return verdict
                continue
            verdict = self._pairs(c, rel, stage)
            if verdict[0] is True:
                if c.more.get("before") and self.before and self._pairs(replace(c, no=not c.no), rel, self.before)[0] is not True:
                    return False, "it was not so before either"
                break
        return verdict

    def _go_there(self, c: Claim, stage: _Stage) -> _Stage | None:
        """'From c7 her knight would attack ...': the position after it has gone there. None when it stands there already."""
        to = next(chess.scan_forward(c.more["from"]))
        who = self.find(replace(c.a[0], where=chess.BB_ALL) if c.a[0].where == c.more["from"] else c.a[0], stage, "a")
        if to in who or not who:
            return None
        for s in who:
            if self._legal(stage.board, s, to):
                piece = stage.board.piece_type_at(s)
                self.imagined, self.fresh = stage.play(chess.Move(s, to, chess.QUEEN if piece == chess.PAWN and chess.square_rank(to) in (0, 7) else None)), True
                self.mention(self.imagined, [to], "a")
                return self.imagined
        return None

    def _could(self, c: Claim, rel: str, stage: _Stage) -> _Stage | None:
        """Is there a move after which it is so? 'Her knight can attack your queen.'"""
        movers = [s for t in c.a for s in self.find(t, stage, "a")]
        for s in movers[:16]:
            board = _to_move(stage.board, stage.board.color_at(s))
            for move in board.generate_legal_moves(chess.BB_SQUARES[s]):
                after = stage.play(move)
                moved = replace(c.a[0], sort="square", where=chess.BB_SQUARES[move.to_square])
                if self._pairs(replace(c, a=(moved,), when="now", more={}), rel, after)[0] is True:
                    return after
        return None

    def _pairs(self, c: Claim, rel: str, stage: _Stage) -> Verdict:
        """Does every `a` do it to every `b`?"""
        b = stage.board
        if c.n is not None or c.only or c.a[0].sort in ("somebody", "nobody") or c.a[0].number and c.a[0].some and c.a[0].number > 1:
            return self._counted(c, rel, stage)
        colours = {x.colour for x in c.b if x.sort == "piece" and x.colour is not None}
        for t in c.a:
            wanted = None if len(colours) != 1 or rel not in ("attack", "defend") else (colours == {True}) == (rel == "defend")
            doers = self.find(t, stage, "a", lambda p, wanted=wanted: wanted is None or p.color == wanted)
            if not doers:
                return (False, self.missing(t, stage)) if t.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            kept = doers
            for x in c.b:
                if x.sort == "somebody":  # "attacks nothing"
                    hits = [s for s in kept if any(_relates(b, rel, s, o, False) for o in b.attacks(s))]
                    if bool(hits) == c.no:
                        return False, f"{self.name(t, kept[0], stage)} does {'' if hits else 'not '}{rel} something"
                    continue
                side = b.color_at(doers[0])
                targets = self.find(x, stage, "b", lambda p, side=side: rel not in ("attack", "defend") or (p.color == side) == (rel == "defend"))
                if x.sort == "side":
                    targets = [s for s in targets if b.piece_type_at(s) == chess.KING]
                if not targets:
                    return (False, self.missing(x, stage)) if x.sort == "piece" else (None, "it is not clear what you mean; name the piece")
                pairs = [(s, o) for s in kept for o in targets if _relates(b, rel, s, o, x.sort == "square")]
                if c.no:
                    if pairs:
                        return False, f"{self.name(t, pairs[0][0], stage)} does {_SAYS[rel]} {self.name(x, pairs[0][1], stage)}"
                    self.mention(stage, doers[:1], "a")
                    self.mention(stage, targets[:1], "b")
                    continue
                need = len(targets) if _each_of(x) else x.number if x.number and x.number > 1 else 1
                hit = {o for _, o in pairs}
                if len(hit) < need or (_each_of(t) or (t.number or 0) > 1) and {s for s, _ in pairs} != set(doers):
                    return False, f"{self.name(t, doers[0], stage)} does not {_SAYS[rel]} {self.name(x, targets[0], stage)}"
                kept = [s for s in kept if any(p == s for p, _ in pairs)]
                if c.more.get("line") and not any(_on_line(c.more["line"].words.split()[-1], s, o) if c.more["line"].where == chess.BB_ALL else chess.BB_SQUARES[s] & c.more["line"].where for s, o in pairs):
                    return False, f"that is not on the {c.more['line'].words}"
                self.mention(stage, kept[:2], "a")
                if x.sort != "square":
                    self.mention(stage, sorted(hit)[:2], "b")
        return _YES

    def _counted(self, c: Claim, rel: str, stage: _Stage) -> Verdict:
        """'attacked twice', 'defended only by the king', 'nothing defends it', 'two of her pieces attack f7'."""
        b, t = stage.board, c.a[0]
        for x in c.b:
            targets = self.find(x, stage, "b")
            if not targets:
                return (False, self.missing(x, stage)) if x.sort == "piece" else (None, "it is not clear which piece you mean; name it")
            verdict: Verdict = (None, "")
            each, fits = _each_of(x), []
            if each and rel in ("defend", "guard"):
                targets = [o for o in targets if b.piece_type_at(o) != chess.KING] or targets
            for o in targets:
                piece, square = b.piece_at(o), x.sort == "square"
                if rel in ("defend", "guard") and piece and piece.piece_type == chess.KING:
                    return None, "a king is not protected by pieces"
                doers = [s for s in chess.scan_forward(b.occupied) if _relates(b, rel, s, o, square)]
                if t.sort not in ("somebody", "nobody"):
                    named = [s for a in c.a for s in self.find(a, stage, "a")]
                    if c.only:
                        good = bool(doers) and set(doers) <= set(named)
                    else:
                        good = len(set(doers) & set(named)) == (t.number or 1)
                else:
                    doers = [s for s in doers if (t.colour is None or b.color_at(s) == t.colour) and self._near(t, s, stage)]
                    good = not doers if t.sort == "nobody" else len(doers) == c.n if c.n is not None else bool(doers)
                what = self.name(x, o if piece else None, stage)
                done = {"attack": "attacked", "defend": "defended", "guard": "guarded"}.get(rel, "reached")
                verdict = (good != c.no), f"{what} is {done} by {self._pieces(doers, stage)}" + (f", that is {words.number(len(doers))}" if len(doers) > 1 else "") if doers else f"{what} is not {done} by anything"
                if verdict[0]:
                    if x.sort == "nobody":  # "nothing of yours is attacked"
                        return False, verdict[1]
                    self.mention(stage, doers[:1], "a")
                    self.mention(stage, [o] if piece else [], "b")
                    fits.append(o)
                    if not each and (x.number or 1) == 1:
                        break
                elif each:
                    return verdict
            if x.sort == "nobody":
                continue
            if not fits:
                return verdict
            if (x.number or 1) > 1 and len(fits) != x.number:
                return False, f"it is {words.number(len(fits))}, not {words.number(x.number)}"
        return _YES

    def _attack(self, c: Claim) -> Verdict:
        return self._relation(c, "attack")

    def _defend(self, c: Claim) -> Verdict:
        return self._relation(c, "defend")

    def _guard(self, c: Claim) -> Verdict:
        return self._relation(c, "guard")

    def _touch(self, c: Claim) -> Verdict:
        return self._relation(c, "touch")

    def _pin(self, c: Claim) -> Verdict:
        """'pinned to your king by her bishop'. A pin is one when something bigger, or the king, stands behind."""
        for stage in self._stages(c):
            b = stage.board
            for x in c.b:
                held = self.find(x, stage, "b")
                if not held:
                    return False, self.missing(x, stage) if x.sort == "piece" else "it is not clear which piece you mean"
                pins = [(q, s, o) for s in held if b.piece_at(s) for q, o in self._pinned_to(b, s)]
                if c.a and c.a[0].sort != "somebody":
                    by = {s for t in c.a for s in self.find(t, stage, "a")}
                    pins = [p for p in pins if p[0] in by]
                if c.more.get("to"):
                    self.soft = True  # "to the king": the one that stands behind
                    to = set(chess.SquareSet(c.more["to"])) if isinstance(c.more["to"], int) else {s for t in c.more["to"] for s in self.find(t, stage, "b")}
                    self.soft = False
                    pins = [p for p in pins if p[2] in to]
                if bool(pins) == c.no:
                    return False, f"{self.name(x, held[0], stage)} is {'' if c.no else 'not '}pinned like that"
                self.mention(stage, [p[1] for p in pins][:1], "b")
            return _YES
        return None, "nothing proves that pin"

    def _fork(self, c: Claim) -> Verdict:
        if len(c.b) < 2 and not (c.b[0].number or 0) > 1 and c.b[0].sort != "them":
            return None, "a fork needs two targets; name them"
        return self._relation(replace(c, what="attack"), "attack")

    def _skewer(self, c: Claim) -> Verdict:
        return None, "nothing you were told says that this is a skewer"

    def _block(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            b = stage.board
            for t in c.a if c.a and c.a[0].sort != "somebody" else ():
                for x in c.b:
                    if x.sort == "line":
                        return (any(chess.BB_SQUARES[s] & x.where for s in self.find(t, stage, "a")) and x.where != chess.BB_ALL) != c.no or None, "nothing proves that"
                    for s in self.find(t, stage, "a"):
                        for o in self.find(x, stage, "b"):
                            piece = b.piece_at(o)
                            ahead = o + (8 if piece.color else -8)
                            if (piece.piece_type == chess.PAWN and s == ahead) or (piece.piece_type in _SLIDERS and s in b.attacks(o) and chess.ray(s, o)):
                                self.mention(stage, [s], "a")
                                self.mention(stage, [o], "b")
                                return (not c.no), "it does stand in the way"
            return c.no, "nothing is blocked there like that"
        return None, "nothing proves that"

    def _aligned(self, c: Claim) -> Verdict:
        line = c.more["line"]
        for stage in self._stages(c):
            groups = [self.find(t, stage) for t in c.a]
            if any(not g for g in groups):
                t = c.a[next(i for i, g in enumerate(groups) if not g)]
                return False, self.missing(t, stage) if t.sort == "piece" else "it is not clear which pieces you mean"
            flat = groups[0] if len(groups) == 1 else None
            pairs = [(flat[0], s) for s in flat[1:]] if flat else [next(((a, s) for a in groups[0] for s in g if a != s and _on_line(line, a, s)), (groups[0][0], g[0])) for g in groups[1:]]
            good = bool(pairs) and all(_on_line(line, a, s) for a, s in pairs)
            if good != c.no:
                self.mention(stage, [s for p in pairs for s in p][:3], "a")
                return _YES
            return False, f"they are {'' if good else 'not '}on the same {line}"
        return None, "nothing proves that"

    def _place(self, c: Claim) -> Verdict:
        how = c.more["how"]
        for stage in self._stages(c):
            b = stage.board

            def test(s: chess.Square, b=b, stage=stage) -> Verdict:
                here = words.piece_at(b, s, self.names) if b.piece_at(s) else chess.square_name(s)
                if how == "on":
                    where = c.more["where"]
                    if c.more.get("own"):
                        where = chess.BB_RANK_1 if b.color_at(s) else chess.BB_RANK_8
                    return bool(chess.BB_SQUARES[s] & where), f"that is wrong: look at {here}"
                if how in ("in-the-corner", "in-the-centre", "on-the-rim"):
                    where = {"in-the-corner": chess.BB_CORNERS, "in-the-centre": _CENTRE, "on-the-rim": _RIM}[how]
                    return bool(chess.BB_SQUARES[s] & where), f"{here} is not {how.replace('-', ' ')}"
                others = [o for x in c.b for o in self.find(x, stage)]
                if how == "between":
                    return (len(c.b) == 2 and any(s in chess.SquareSet.between(o, q) for o in self.find(c.b[0], stage) for q in self.find(c.b[1], stage))), f"{here} is not between them"
                return any(_placed(b, how, s, o) for o in others), f"{here} is not {how.replace('-', ' ')} it"

            if (verdict := self._all(c, stage, test))[0] is True or stage is self._stages(c)[-1]:
                return verdict
        return None, "nothing proves that"

    # -- moves

    def _event(self, c: Claim) -> Verdict:
        """'took your pawn with the knight', 'can go to g4 with check', 'if she takes on c7'."""
        if c.a and c.a[0].words in ("he", "she") and self.names.he in ("he", "she") and c.a[0].words != self.names.he and not self.mentions:
            return False, f"{self.names.foe} is {self.names.he}, not {c.a[0].words}"
        if c.when == "past":
            spots = [(s.parent, s.move) for start in (self.now, *self.shown) if start for s in start.line() if s.parent and s.move]
            for stage, move in spots:
                if self._matches(c, stage, move):
                    self.mention(stage.play(move) if stage is not (self.now and self.now.parent) else self.now, [move.to_square], "a")
                    return (not c.no), "it did happen"
            if c.no:
                return (True if spots else None), "nothing you were told says so"
            return (False if spots else None), self._why(c, spots[0][0], spots[0][1]) if spots else "nothing you were told says that this move was played"
        spots = []
        if c.when == "now" and c.more["verb"] == "go" and not c.b and c.more.keys() & {"check", "mate"} and not c.more.keys() & {"to", "from", "with"}:
            for stage in (s for s in (self.imagined, self.now) if s):
                giving = [s for t in c.a for s in self.find(t, stage, "a") if s in stage.board.checkers()]
                told = [m for m in self._moves(c, stage) if (stage.key, m) in self.known]
                if giving or told:
                    if giving and c.more.get("mate") and not stage.board.is_checkmate():
                        return False, "that is not mate"
                    self.mention(stage, giving[:1], "a")
                    return (not c.no), "it does give check"
            return c.no, "it does not give check; say where it could go to do so"
        if c.a and c.a[0].sort == "nobody":  # "nobody can take back"
            c = replace(c, a=(replace(c.a[0], sort="somebody"), *c.a[1:]), no=not c.no)
        for stage in [self.before] if c.when == "could have" else [self.now, self.before, self.imagined] if c.when == "should" else [self.imagined] if self.imagined and self.fresh and c.no else [self.imagined, self.now]:
            if stage and stage not in spots:
                spots.append(stage)
        if not spots:
            return None, "you cannot see a board right now"
        for stage in spots:
            found = self._moves(c, stage)
            if not found:
                continue
            if c.no:
                return False, f"that can be played: {words.say(stage.board, found[0], self.names)}"
            told = [m for m in found if (stage.key, m) in self.known]
            if c.when == "should" and not told and stage is not spots[-1]:
                continue
            if not told and (c.when == "should" or c.when == "could have" and stage.board.color_at(found[0].from_square) == self.you):
                return None, "nothing you were told says that this is the move to play"
            if (n := next((t.number for t in c.a if t.sort == "piece" and t.number), None)) and len({m.from_square for m in found}) != n:
                return False, f"{words.number(len({m.from_square for m in found}))} pieces can do that"
            if c.when == "must":
                side = stage.board.color_at(found[0].from_square)
                every = list(_to_move(stage.board, side).legal_moves)
                if len(found) < len(every):
                    return False, "there are other moves"
            move = (told or found)[0]
            after = stage.play(move)
            if c.more.get("free") and any(m.to_square == move.to_square for m in after.board.legal_moves):
                return False, f"it can be taken back on {chess.square_name(move.to_square)}"
            self.imagined, self.fresh = after, True
            self.mention(after, [move.to_square], "a")
            return _YES
        # A move that is not possible any more may be the one that was just played or shown, told in the present tense.
        for stage in [s for start in (self.imagined, self.now, *self.shown) if start for s in start.line() if s.parent and s.move]:
            if c.when in ("now", "if") and self._matches(c, stage.parent, stage.move):
                self.mention(stage, [stage.move.to_square], "a")
                return (not c.no), "it did happen"
        for key, move in self.known if c.when in ("now", "if") and not c.no else ():  # a move that a cited fact speaks of
            if key in self.places and self._matches(c, self.places[key], move):
                return _YES
        if c.no:
            return _YES
        return False, self._why(c, spots[0], None)

    def _both(self, c: Claim, side: str, i: int) -> Verdict:
        """'Both of her rooks are loose.': there are two, and it holds for each, not only for the one that was named last."""
        things, verdict = getattr(c, side), (None, "say which two you mean")
        for stage in self._stages(c):
            b, t = stage.board, things[i]
            two = [s for s in chess.SquareSet(b.occupied & t.where) if b.piece_type_at(s) in t.kinds and t.colour in (None, b.color_at(s))]
            if len(two) == 2:
                ones = [replace(t, where=chess.BB_SQUARES[s], words=t.words.removeprefix("both ").removeprefix("of "), number=None, every=False) for s in two]
                each = [self.prove(replace(c, **{side: (*things[:i], one, *things[i + 1:])})) for one in ones]
                verdict = next((v for v in each if v[0] is not True), _YES)
                if verdict[0] is True:
                    break
        return verdict

    def _a_move(self, c: Claim) -> Verdict:
        """'Queen to f3 is the idea you had.': a move that was played, tried, shown or told, whatever is said of it."""
        moves = [(s.parent, s.move) for start in (self.imagined, self.now, *self.shown) if start for s in start.line() if s.parent and s.move]
        moves += [(self.places[key], move) for key, move in self.known if key in self.places]
        return _YES if any(self._matches(c, stage, move) for stage, move in moves) else (None, "nobody has played or shown that move")

    def _moves(self, c: Claim, stage: _Stage) -> list[chess.Move]:
        out = []
        for side in chess.COLORS:
            board = _to_move(stage.board, side)
            out += [m for m in board.legal_moves if self._matches(c, stage, m, board)]
        if not out and not self.soft:
            self.soft = True
            out = self._moves(c, stage)
            self.soft = False
        return out

    def _matches(self, c: Claim, stage: _Stage, move: chess.Move, board: chess.Board | None = None) -> bool:
        """Is this the move the words describe?"""
        more, piece = c.more, stage.board.piece_at(move.from_square)
        if piece is None:
            return False
        board = board or _to_move(stage.board, piece.color)
        to, start = chess.BB_SQUARES[move.to_square], chess.BB_SQUARES[move.from_square]
        if not to & more.get("to", chess.BB_ALL) or not start & more.get("from", chess.BB_ALL) or (board.is_castling(move) and more["verb"] != "castle" and not (c.when == "past" and _KING in (_tool(c), *(t.kinds for t in c.a)))):
            return False
        prey = chess.PAWN if board.is_en_passant(move) else board.piece_type_at(move.to_square)
        if more["verb"] == "take" and prey is None:
            return False
        who = more.get("side", ()) + c.a if more.get("side") else c.a
        for t in who:
            if t.sort in ("side", "who", "them"):
                if t.colour is not None and piece.color != t.colour and not (t.sort != "side" and move.from_square in self.find(t, stage)):
                    return False
            elif t.sort == "tutor" or t.sort not in ("somebody",) and move.from_square not in self.find(t, stage, "a", lambda p: p.color == piece.color):
                return False
        if (tool := more.get("with")) and move.from_square not in self.find(replace(tool, colour=piece.color if tool.colour is None else tool.colour), stage):
            return False
        if move.promotion and move.promotion != chess.QUEEN:
            return False
        for t in c.b if more["verb"] == "take" else ():
            if t.sort == "square":
                continue
            victims = self.find(replace(t, colour=not piece.color) if t.sort == "piece" and t.colour is None else t, stage, "b", lambda p: p.color != piece.color)
            if (move.to_square if not board.is_en_passant(move) else chess.square(chess.square_file(move.to_square), chess.square_rank(move.from_square))) not in victims:
                return False
        if more.get("back") and not (stage.move and stage.parent and stage.move.to_square == move.to_square and stage.parent.board.is_capture(stage.move)):
            return False
        if more.get("check") or more.get("mate"):
            after = board.copy(stack=False)
            after.push(move)
            return after.is_checkmate() if more.get("mate") else after.is_check()
        return True

    def _why(self, c: Claim, stage: _Stage, played: chess.Move | None) -> str:
        """Why this move cannot be, or was not, played."""
        relaxed = {k: v for k, v in c.more.items() if k not in ("check", "mate")}
        if len(relaxed) < len(c.more) and self._moves(replace(c, more=relaxed), stage):
            return f"that move is not {'mate' if c.more.get('mate') else 'check'}"
        if played:
            return f"the move was {words.say(stage.board, played, self.names)}"
        t = c.more.get("with") or next((x for x in c.a if x.sort == "piece"), None)
        if t is not None and not self.find(t, stage):
            return self.missing(t, stage)
        for x in c.b:
            if x.sort == "piece" and not self.find(x, stage):
                return self.missing(x, stage)
        return f"{self.name(t) if t else self.name(c.a[0])} cannot play that move"

    def _castle(self, c: Claim) -> Verdict:
        t = c.a[0]
        for stage in self._stages(c):
            colour = self._side(t, stage)
            if colour is None:
                break
            b = _to_move(stage.board, colour)
            wing = c.more.get("wing")
            legal = [m for m in b.legal_moves if b.is_castling(m) and (not wing or b.is_kingside_castling(m) == (wing == "kingside"))]
            rights = b.has_kingside_castling_rights(colour) if wing == "kingside" else b.has_queenside_castling_rights(colour) if wing else b.has_castling_rights(colour)
            if c.when == "past":
                return self._castled(c)
            if c.when in ("should", "could have"):
                good = any(b.is_castling(m) and key[1] == colour and (not wing or b.is_kingside_castling(m) == (wing == "kingside")) for key, m in self.known if (b := next((s.board for s in self.places.values() if s.key == key), None)))
                return (True if good and not c.no else None), "nothing you were told says that castling is the move to play"
            if c.no:
                return not legal, "castling is possible"
            if legal and c.when == "if":
                self.imagined, self.fresh = stage.play(legal[0]), True
            return bool(legal or (rights and c.more.get("still"))), "castling is not possible" + (" right now" if rights else "")
        return None, "it is not clear who castles"

    def _castled(self, c: Claim) -> Verdict:
        for stage in (s for s in (self.now, *self._stages(c)) if s):
            if (colour := self._side(c.a[0], stage)) is not None:
                truth, why = self._has_castled(stage.board, colour, not c.no)
                return truth, why
        return None, "it is not clear who castled"

    def _checks(self, c: Claim) -> Verdict:
        """'The queen checks the king': it does so now, or its next move can."""
        for stage in self._stages(c):
            b = stage.board
            movers = [s for t in c.a for s in self.find(t, stage, "a")]
            now = [s for s in movers if s in b.checkers()]
            if now and not c.no:
                return (b.is_checkmate() if c.more.get("mate") else True), "that is not mate"
            if c.when not in ("now",) or "to" in c.more:
                return self._event(replace(c, what="event", b=()))
            return c.no and not now, "it does not give check"
        return None, "nothing proves that check"

    def _in_check(self, c: Claim) -> Verdict:
        t = c.a[0]
        verdict: Verdict = (None, "you cannot see a board right now")
        for stage in self._stages(c):
            b = stage.board
            colour = t.colour if t.colour is not None else None
            if t.sort == "piece" and t.kinds != frozenset({chess.KING}):
                return False, f"only a king can be in check, and that is {self.name(t)}"
            truth = b.is_check() and (colour is None or b.turn == colour)
            if truth and c.b:
                truth = bool({s for x in c.b for s in self.find(x, stage, "a")} & set(b.checkers()))
            verdict = truth != c.no, "it is not check" if not truth else "it is check"
            if verdict[0]:
                break
        return verdict

    def _mated(self, c: Claim) -> Verdict:
        stages = self._stages(c)
        return (any(s.board.is_checkmate() for s in stages) != c.no if stages else None), "it is not mate"

    def _stalemated(self, c: Claim) -> Verdict:
        stages = self._stages(c)
        return (any(s.board.is_stalemate() for s in stages) != c.no if stages else None), "it is not stalemate"

    def _turn(self, c: Claim) -> Verdict:
        stages = [s for s in (self.now, self.imagined, self.before) if s]
        if not stages:
            return _YES
        colour = c.a[0].colour
        good = any(s.board.turn == colour for s in stages[:2]) if self.imagined else stages[0].board.turn == colour
        return good != c.no, f"it is {self.names.owner(stages[0].board.turn)} move"

    def _squares(self, c: Claim) -> Verdict:
        """'The king has only one square to go to.'"""
        t = c.a[0]
        for stage in self._stages(c):
            found = self.find(t, stage, "b")
            if t.sort in ("side", "who"):
                return None, "say which piece has that many squares"
            if not found:
                return False, self.missing(t, stage) if t.sort == "piece" else "it is not clear which piece you mean"
            s = found[0]
            b = stage.board
            moves = [m for m in _to_move(b, b.color_at(s)).generate_legal_moves(chess.BB_SQUARES[s]) if not b.is_castling(m)]
            targets = {m.to_square for m in moves}
            self.mention(stage, [s], "b")
            if len(targets) == c.n:
                return _YES
            if b.piece_type_at(s) != chess.KING and c.n == 0 and self._caught(stage, s, moves):
                return _YES
            return False, f"{words.piece_at(b, s, self.names)} has {words.number(len(targets))} square{'s' * (len(targets) != 1)} to go to"
        return None, "nothing proves that"

    def _reach(self, c: Claim) -> Verdict:
        for stage in self._stages(c):
            for s in self.find(c.a[0], stage, "b"):
                for to in self.find(c.b[0], stage):
                    return self._legal(stage.board, s, to) != c.no, f"{words.piece_at(stage.board, s, self.names) if stage.board.piece_at(s) else 'it'} cannot go to {chess.square_name(to)}"
        return None, "it is not clear which piece you mean"

    # -- what the facts point at

    def _pointed(self, things: Iterable[Thing], kinds: tuple[str, ...] = ()) -> bool:
        """Is every one of these pieces what a cited fact is about?"""
        for t in things:
            hit = False
            for fact, stage in self.facts:
                if not stage or (kinds and fact.kind not in kinds):
                    continue
                marked = {*fact.squares, *(a for a, _ in fact.arrows)} if kinds else {*fact.squares, *(s for pair in fact.arrows for s in pair), *map(chess.parse_square, SQUARE.findall(fact.text))}
                hit = hit or any(s in marked for at in (stage, stage.parent) if at for s in self.find(t, at))
            if not hit:
                return False
        return True

    def _about(self, c: Claim) -> Verdict:
        good = self._pointed(c.a)
        if good and self.now:
            self.mention(self.now, [s for t in c.a for s in self.find(t, self.now)][:2], "b")
        return (True if good and not c.no else None), "nothing you were told points at that piece"

    def _doer(self, c: Claim) -> Verdict:
        if all(t.sort != "piece" for t in c.a):  # "That's the one."
            return _YES
        return (True if self._pointed(c.a, ("piece", "answer", "better", "line")) and not c.no else None), "nothing you were told says which piece does it"

    def _kind(self, c: Claim) -> Verdict:
        """'That rook move': one of the moves we know of has to be one."""
        moved = {s.board.piece_type_at(s.move.to_square) for s in self.places.values() if s.move}
        return (True if moved & c.a[0].kinds else None), "nothing you were told speaks of such a move"

    def _danger(self, c: Claim) -> Verdict:
        """In danger is what a fact says is in danger, and what can be taken with profit right now."""
        if not c.no and self._pointed(c.a, ("danger",)):
            return self._about(c)
        verdict: Verdict = (None, "nothing you were told says so")
        for stage in self._stages(c):
            verdict = self._all(c, stage, lambda s, stage=stage: self._is("in danger", s, stage))
            if verdict[0] is True:
                break
        return verdict

    def _over(self, c: Claim) -> Verdict:
        stages = [s for s in (self.imagined, self.now, *self.shown) if s]
        return (any(s.board.is_game_over() for s in stages) != c.no if stages else None), "the game is not over"

    def _prey(self, c: Claim) -> Verdict:
        """'She has nothing to take for free.'"""
        for stage in self._stages(c):
            for side in [c.a[0].colour] if c.a and c.a[0].colour is not None else chess.COLORS:
                board = _to_move(stage.board, side)
                for move in board.generate_legal_captures():
                    after = board.copy(stack=False)
                    after.push(move)
                    cheap = VALUE[board.piece_type_at(move.from_square)] < VALUE.get(board.piece_type_at(move.to_square), 1)
                    if cheap or not any(m.to_square == move.to_square for m in after.legal_moves):
                        return (not c.no), f"{words.say(board, move, self.names)} costs nothing"
            return c.no, "there is nothing to take for free"
        return None, "you cannot see a board right now"

    def _opens(self, c: Claim) -> Verdict:
        """'That opens the line for her rook.'"""
        for stage in [self.imagined, self.now, *self.shown]:
            if stage and stage.parent and stage.move:
                for s in (s for t in c.b for s in self.find(t, stage)):
                    if stage.parent.board.piece_at(s) == stage.board.piece_at(s) and stage.move.from_square in stage.parent.board.attacks(s) and len(stage.board.attacks(s) - stage.parent.board.attacks(s)):
                        self.mention(stage, [s], "a")
                        return (not c.no), "it does open that line"
        return None, "nothing proves that a line was opened"

    def _trade(self, c: Claim) -> Verdict:
        """What went and what came for it, counted on the board: over the last move, over the line that is shown, or over both."""
        ends = [s for s in (self.before, self.now, *(s for s in self.shown[-1:])) if s]
        spans = [(self._start(f), s) for f, s in self.facts if f.kind == "count" and s and self._start(f)] + [(a, b) for i, a in enumerate(ends) for b in ends[i + 1:] if a is not b]
        side = c.a[0].colour if c.a and c.a[0].colour is not None else self.you
        said = [{k: n for k, n in c.more.get(way, {}).items() if n} for way in ("lost", "got")]
        why = "nothing you were told says what is won and lost"
        if c.more.get("either") and self.now:  # "Two knights for a rook.": it may also sum up who has what
            more = {k: len(self.now.board.pieces(k, side)) - len(self.now.board.pieces(k, not side)) for k in chess.PIECE_TYPES[:-1]}
            has = [{k: abs(n) for k, n in more.items() if n * sign > 0} for sign in (1, -1)]
            if (_like(said[0], has[0]) and _like(said[1], has[1])) or (_like(said[0], has[1]) and _like(said[1], has[0])):
                return _YES
        for start, end in spans:
            gone, won = ({k: n for k in chess.PIECE_TYPES[:-1] if (n := len(start.board.pieces(k, colour)) - len(end.board.pieces(k, colour))) > 0} for colour in (side, not side))
            both = {k: min(gone.get(k, 0), won.get(k, 0)) for k in chess.PIECE_TYPES}
            net = [{k: n - both[k] for k, n in part.items() if n > both[k]} for part in (gone, won)]
            fits = [_like(said[0], real[0]) and _like(said[1], real[1]) for real in (net, [gone, won])] + [c.more.get("either", False) and _like(said[0], net[1]) and _like(said[1], net[0])]
            if any(fits) and any(said):
                return (not c.no), "that is what happens"
            who = ("you lose", "and get") if side == self.you else (f"{self.names.foe} loses", "and gets")
            why = f"the count is different: {who[0]} {_list(net[0])} {who[1]} {_list(net[1])}"
        return (None if c.no or not spans else False), why

    # -- ideas and consequences: seen on the board where that is possible, otherwise only when a fact says so

    def _idea(self, c: Claim) -> Verdict:
        name, t = c.a[0].words, c.a[0]
        for stage in self._stages(c):
            b = stage.board
            sides = [x.colour for x in c.b if x.colour is not None] or list(chess.COLORS)
            if name in ("check", "mate", "capture"):
                found = []
                for side in sides:
                    board = _to_move(b, side)
                    for m in board.generate_legal_moves(chess.BB_ALL, t.where):
                        if name == "capture" and board.is_capture(m):
                            found.append(m)
                        elif name != "capture" and board.gives_check(m):
                            after = stage.play(m)
                            if name == "check" or after.board.is_checkmate():
                                found.append(m)
                if name == "check" and b.is_check() and t.where == chess.BB_ALL and not c.b:
                    found.append(None)
                if bool(found) != c.no:
                    return _YES
                return False, f"there is {'no' if not found else 'a'} {name}"
            if name == "pin" and any(b.is_pinned(b.color_at(s), s) for s in chess.scan_forward(b.occupied)) and not c.no:
                return _YES
        return None, f"nothing you were told speaks of a {name}"

    def _win(self, c: Claim) -> Verdict:
        """Winning something takes more than being able to capture it."""
        for stage in self._stages(c):
            for t in c.b:
                for s in self.find(t, stage, "b"):
                    if self._is("hanging", s, stage)[0] and any(m.to_square == s and key == stage.key for key, m in self.known) and not c.no:
                        self.mention(stage, [s], "b")
                        return _YES
        return None, "nothing you were told says that this wins anything"

    def _lose(self, c: Claim) -> Verdict:
        return self._win(c) if not c.no else (None, "nothing you were told says that nothing is lost")

    def _again(self, c: Claim) -> Verdict:
        """'Now it is not.' The statement before, turned around, or said of something else."""
        if not self.last:
            return None, "it is not clear what you mean; say it in full"
        old, stage = self.last
        who, now = c.a, self.now if c.when == "now" else self.before
        if stage is None or now is None:
            return None, "it is not clear what you mean; say it in full"

        def moved(things: tuple[Thing, ...]) -> tuple[Thing, ...]:
            """The same pieces, where they stand now."""
            out = []
            for t in things:
                if t.sort in ("square", "somebody", "nobody", "side", "line"):
                    out.append(t)
                    continue
                here = [q for s in self.find(t, stage) if (q := self.carry(s, stage, now)) is not None]
                out.append(replace(t, sort="piece", where=sum(chess.BB_SQUARES[q] for q in here), near=()) if here else t)
            return tuple(out)

        same = who[0].sort in ("it", "this", "them", "who")
        again = replace(old, a=moved(old.a), b=moved(old.b), no=c.no if c.no else old.no if same or c.more.get("same") else False, when=c.when, more={k: v for k, v in old.more.items() if k not in ("before", "from")})
        if not same:
            again = replace(again, b=who) if old.a and old.a[0].sort == "somebody" else replace(again, a=who)
        return self.prove(again)


_SIDE_ONLY = word_set("winning losing better worse ahead behind")
_SIDE_STATES = _SIDE_ONLY | {"lost", "even", "castled", "uncastled", "in check", "mated", "stalemated"}
_MEANING = {"exposed": "attacked", "lost": "losing"}
_SAYS = {"attack": "attack", "defend": "defend", "guard": "protect", "touch": "reach"}


def _tool(c: Claim) -> frozenset[int]:
    """What a move is made with, if the words say so."""
    return c.more["with"].kinds if "with" in c.more else ANY


def _like(said: dict[int, int], real: dict[int, int]) -> bool:
    """The same pieces; 'a piece' (0) is a knight or a bishop."""
    if 0 in said:
        minor = real.get(chess.KNIGHT, 0) + real.get(chess.BISHOP, 0)
        real = {k: n for k, n in real.items() if k not in (chess.KNIGHT, chess.BISHOP)} | ({0: minor} if minor else {})
    return said == real


def _list(pieces: dict[int, int]) -> str:
    return words.join([_some(k, n) for k, n in pieces.items()]) or "nothing"


def _some(kind: int, n: int) -> str:
    return f"a {chess.piece_name(kind)}" if n == 1 else f"{words.number(n)} {chess.piece_name(kind)}s"


def _on_line(line: str, a: chess.Square, b: chess.Square) -> bool:
    files, ranks = chess.square_file(a) - chess.square_file(b), chess.square_rank(a) - chess.square_rank(b)
    found = {"file": files == 0, "rank": ranks == 0, "diagonal": abs(files) == abs(ranks)}
    return found.get(line, any(found.values()))


def _relates(b: chess.Board, rel: str, p: chess.Square, q: chess.Square, square: bool) -> bool:
    """Does the piece on p attack, protect or simply see what is on q?"""
    one, two = b.piece_at(p), b.piece_at(q)
    if one is None or q not in b.attacks(p):
        return False
    if rel == "touch" or (rel in ("guard",) and (square or two is None or two.color == one.color)):
        return True
    if two is None:
        return square
    if square and rel == "defend":
        return two.color == one.color
    return (two.color != one.color) == (rel == "attack")


def _placed(b: chess.Board, how: str, s: chess.Square, o: chess.Square) -> bool:
    files, ranks = chess.square_file(s) - chess.square_file(o), chess.square_rank(s) - chess.square_rank(o)
    if how == "beside":
        return chess.square_distance(s, o) == 1 and ranks == 0
    if how in ("behind", "in-front-of"):
        piece = b.piece_at(o)
        if not piece:
            return False
        forward = 1 if piece.color else -1
        along = files == 0 and (ranks * forward < 0) == (how == "behind")
        # behind it, seen from an enemy piece that looks down the line
        lines = [q for q in b.attackers(not piece.color, o if how == "behind" else s) if b.piece_type_at(q) in _SLIDERS and (o in chess.SquareSet.between(q, s) if how == "behind" else s in chess.SquareSet.between(q, o))]
        return along or bool(lines)
    if how in ("near", "under", "above", "below", "opposite"):
        return how == "near" and chess.square_distance(s, o) <= 2
    return False
