"""Positions with facts that are true, and a way to decide whether any such statement is true.

This is the yardstick for luft/board/claims.py, so it shares no code with it: a statement is a small tuple such as
("attacks", from, to), `holds` decides it with python-chess alone, and `word` puts it into plain English.
"""

from __future__ import annotations

import csv
import random
from dataclasses import dataclass
from pathlib import Path

import chess

from luft.board.model import Fact, Names

HERE = Path(__file__).parent
FOES = (("Rosa", "she", "her", "her"), ("Pekka", "he", "him", "his"), ("The Juggler", "they", "them", "their"), ("Kwame", "he", "him", "his"), ("Ines", "she", "her", "her"))
KIND = {k: chess.piece_name(k) for k in chess.PIECE_TYPES}
TIMES = ("no times", "once", "twice", "three times", "four times", "five times", "six times", "seven times")
NUMBER = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


@dataclass(frozen=True)
class Spot:
    """One position with everything a tutor would know about it."""

    id: str
    before: chess.Board
    move: chess.Move
    now: chess.Board
    line: tuple[chess.Move, ...]  # what happens next, from the puzzle's solution
    names: Names

    @property
    def after(self) -> tuple[chess.Board, ...]:
        out, b = [], self.now.copy(stack=False)
        for m in self.line:
            b.push(m)
            out.append(b.copy(stack=False))
        return tuple(out)


def spots(first: int, last: int) -> list[Spot]:
    """Puzzles first..last of the tuning set. In half of them the student made the mistake, in the others they solve."""
    rows = list(csv.DictReader(open(HERE.parent / "chess" / "dev.csv")))[first:last]
    out = []
    for i, r in enumerate(rows):
        before = chess.Board(r["fen"])
        move, *line = (chess.Move.from_uci(u) for u in r["moves"].split())
        now = before.copy(stack=False)
        now.push(move)
        you = before.turn if i % 2 else now.turn
        names = Names.colours(you) if i % 6 == 0 else Names(you, *FOES[i % len(FOES)])
        out.append(Spot(r["id"], before, move, now, tuple(line), names))
    return out


def turned(board: chess.Board, colour: chess.Color) -> chess.Board | None:
    """The position with `colour` to move, or None when that would leave a king hanging."""
    if board.turn == colour:
        return board
    if board.is_check():
        return None
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    return b


def balance(board: chess.Board, you: chess.Color) -> tuple[int, ...]:
    return tuple(len(board.pieces(k, you)) - len(board.pieces(k, not you)) for k in chess.PIECE_TYPES[:-1])


def holds(s: Spot, claim: tuple) -> bool:
    """Is this statement true? Only python-chess is asked."""
    b, what, x = s.now, claim[0], claim[1:]
    if what == "stands":
        return b.piece_at(x[2]) == chess.Piece(x[1], x[0])
    if what in ("attacks", "defends", "covers"):
        here = b.piece_at(x[0]) == x[2]
        there = b.piece_at(x[1])
        if not here or x[1] not in b.attacks(x[0]):
            return False
        if what == "covers":
            return True
        return there == x[3] and (there.color == x[2].color) == (what == "defends")
    if what == "loose":
        return b.piece_at(x[0]) == x[1] and not b.attackers(x[1].color, x[0])
    if what == "guarded":
        return b.piece_at(x[0]) == x[1] and bool(b.attackers(x[1].color, x[0]))
    if what == "count":
        return b.piece_at(x[0]) == x[1] and (len(b.attackers(not x[1].color, x[0])), len(b.attackers(x[1].color, x[0]))) == x[2:]
    if what in ("takes", "goes"):
        t = turned(b, x[1].color)
        if t is None:
            raise KeyError("nobody can say what is possible while the other king is in check")
        m = chess.Move(x[0], x[2], chess.QUEEN if x[1].piece_type == chess.PAWN and chess.square_rank(x[2]) in (0, 7) else None)
        if b.piece_at(x[0]) != x[1] or m not in t.legal_moves or t.is_capture(m) != (what == "takes"):
            return False
        t = t.copy(stack=False)
        t.push(m)
        return {"": True, "check": t.is_check(), "mate": t.is_checkmate()}[x[3]]
    if what == "hits":  # after moving to x[2] the piece attacks both targets
        t = turned(b, x[1].color)
        m = chess.Move(x[0], x[2])
        if t is None or b.piece_at(x[0]) != x[1] or m not in t.legal_moves:
            return False
        t = t.copy(stack=False)
        t.push(m)
        return all(q in t.attacks(x[2]) and t.piece_at(q) == p and p.color != x[1].color for q, p in x[3])
    if what == "pinned":
        return b.piece_at(x[0]) == x[1] and b.is_pinned(x[1].color, x[0]) and b.piece_at(x[2]) == x[3] and x[2] in b.pin(x[1].color, x[0])
    if what == "material":
        return balance(b, s.names.you) == x[0]
    if what == "number":
        return len(b.pieces(x[1], x[0])) == x[2]
    if what == "open":
        return (not (b.pawns & chess.BB_FILES[x[0]])) == x[1]
    if what == "same":
        a, c = x[1], x[2]
        lined = {"file": chess.square_file(a) == chess.square_file(c), "rank": chess.square_rank(a) == chess.square_rank(c),
                 "diagonal": abs(chess.square_file(a) - chess.square_file(c)) == abs(chess.square_rank(a) - chess.square_rank(c))}
        return lined[x[0]] and b.piece_at(a) == x[3] and b.piece_at(c) == x[4]
    if what == "king moves":
        t = turned(b, x[0])
        return t is not None and sum(m.from_square == t.king(x[0]) and not t.is_castling(m) for m in t.legal_moves) == x[1]
    if what == "check":
        return b.is_check() and b.turn == x[0]
    if what == "turn":
        return b.turn == x[0]
    if what == "moved":
        return (s.move.from_square, s.move.to_square, s.before.piece_at(s.move.from_square), s.before.piece_at(s.move.to_square)) == x
    if what == "used to defend":  # the mover protected this piece before the move and does not any more
        return s.before.piece_at(x[0]) == x[1] and x[2] in s.before.attacks(x[0]) and s.before.piece_at(x[2]) == s.now.piece_at(x[2]) == x[3] and x[3].color == x[1].color \
            and x[0] == s.move.from_square and x[2] not in s.now.attacks(s.move.to_square)
    if what == "rights":
        return b.has_castling_rights(x[0]) == x[1]
    raise ValueError(what)


# ---------------------------------------------------------------- in plain English


def noun(s: Spot, sq: chess.Square, p: chess.Piece) -> str:
    return f"{s.names.owner(p.color)} {KIND[p.piece_type]} on {chess.square_name(sq)}"


def who(s: Spot, colour: chess.Color, have: bool = False) -> str:
    """'you have' / 'Rosa has', or just the name."""
    name = "you" if colour == s.names.you else s.names.foe
    return name + (" have" if name == "you" else " has") if have else name


def _amount(kind: int, n: int) -> str:
    return f"a {KIND[kind]}" if n == 1 else f"{NUMBER[n]} {KIND[kind]}s"


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def material_words(diff: tuple[int, ...]) -> str:
    up = [_amount(k, n) for k, n in zip(chess.PIECE_TYPES, diff, strict=False) if n > 0]
    down = [_amount(k, -n) for k, n in zip(chess.PIECE_TYPES, diff, strict=False) if n < 0]
    if not up and not down:
        return "Material is even"
    if not down:
        return f"You are {_join(up)} up"
    if not up:
        return f"You are {_join(down)} down"
    return f"You have {_join(up)} for {_join(down)}"


def word(s: Spot, claim: tuple, rng: random.Random | None = None) -> str:
    """One plain sentence for a statement. With `rng` one of several wordings."""
    what, x, name = claim[0], claim[1:], chess.square_name
    pick = rng.choice if rng else (lambda options: options[0])
    if what == "stands":
        p, sq = chess.Piece(x[1], x[0]), x[2]
        n = noun(s, sq, p)
        own = n.rsplit(" on ", 1)[0]
        return pick([f"{own} is on {name(sq)}.", f"{own} stands on {name(sq)}.", f"{who(s, x[0], True)} a {KIND[x[1]]} on {name(sq)}.", f"There is a {chess.COLOR_NAMES[x[0]]} {KIND[x[1]]} on {name(sq)}.",
                     f"Look at {n}.", f"What does {n} want?"])
    if what in ("attacks", "defends"):
        a, b = noun(s, x[0], x[2]), noun(s, x[1], x[3])
        return pick([f"{a} attacks {b}.", f"{b} is attacked by {a}.", f"{b} is under attack from {a}.", f"Notice how {a} hits {b}.", *([f"{a} is looking straight at {b}."] if x[2].color != x[3].color else [])] if what == "attacks"
                    else [f"{a} defends {b}.", f"{b} is defended by {a}.", f"{a} protects {b}.", f"{b} is held by {a}.", f"{a} is guarding {b}."])
    if what == "covers":
        a = noun(s, x[0], x[2])
        return pick([f"{a} covers {name(x[1])}.", f"{a} controls the {name(x[1])} square.", f"{name(x[1])} is covered by {a}."])
    if what == "loose":
        a = noun(s, x[0], x[1])
        return pick([f"{a} has no protection.", f"{a} is undefended.", f"Nothing defends {a}.", f"{a} stands there without a single defender.", f"No other piece protects {a}."])
    if what == "guarded":
        a = noun(s, x[0], x[1])
        return pick([f"{a} is defended.", f"{a} is protected.", f"{a} has protection."])
    if what == "count":
        a, at, de = noun(s, x[0], x[1]), x[2], x[3]
        return pick([f"{a} is attacked {TIMES[at]} and defended {TIMES[de]}.", f"{a} has {NUMBER[at]} attacker{'s' * (at != 1)} and {NUMBER[de]} defender{'s' * (de != 1)}.",
                     f"Count on {name(x[0])}: {NUMBER[at]} attacker{'s' * (at != 1)}, {NUMBER[de]} defender{'s' * (de != 1)}."])
    if what == "takes":
        a, end = noun(s, x[0], x[1]), {"": "", "check": " with check", "mate": " with mate"}[x[3]]
        prey = s.now.piece_at(x[2]) or chess.Piece(chess.PAWN, not x[1].color)
        return pick([f"{a} can take {noun(s, x[2], prey)}{end}.", f"{a} can capture on {name(x[2])}{end}.", f"{who(s, x[1].color)} can take on {name(x[2])} with the {KIND[x[1].piece_type]}{end}."])
    if what == "goes":
        a, end = noun(s, x[0], x[1]), {"": "", "check": " with check", "mate": " with mate"}[x[3]]
        return pick([f"{a} can go to {name(x[2])}{end}.", f"{a} can move to {name(x[2])}{end}."])
    if what == "hits":
        both = " and ".join(noun(s, q, p) for q, p in x[3])
        return pick([f"From {name(x[2])}, {noun(s, x[0], x[1])} would attack {both} at the same time.", f"If {noun(s, x[0], x[1])} goes to {name(x[2])}, it attacks {both}."])
    if what == "pinned":
        a, by = noun(s, x[0], x[1]), noun(s, x[2], x[3])
        return pick([f"{a} is pinned to {s.names.owner(x[1].color)} king by {by}.", f"{by} pins {a} to the king.", *([f"{a} cannot leave the line, because {s.names.owner(x[1].color)} king stands behind it."] if holds(s, claim) else [])])
    if what == "material":
        return material_words(x[0]) + "."
    if what == "number":
        return f"{who(s, x[0], True)} {NUMBER[x[2]]} {KIND[x[1]]}{'s' * (x[2] != 1)}."
    if what == "open":
        f = "abcdefgh"[x[0]]
        return f"The {f}-file is open." if x[1] else f"The {f}-file is not open."
    if what == "same":
        return f"{noun(s, x[1], x[3])} and {noun(s, x[2], x[4])} stand on the same {x[0]}."
    if what == "king moves":
        k = s.names.owner(x[0]) + " king"
        return f"{k} has no square to go to." if x[1] == 0 else f"{k} has only one square to go to." if x[1] == 1 else f"{k} has {NUMBER[x[1]]} squares to go to."
    if what == "check":
        return f"{s.names.owner(x[0])} king is in check."
    if what == "turn":
        return f"It is {s.names.owner(x[0])} move."
    if what == "moved":
        frm, to, p, prey = x
        subject = who(s, p.color)
        if frm != s.move.from_square:  # only this wording says where it came from
            return f"{subject} moved the {KIND[p.piece_type]} from {name(frm)} to {name(to)}."
        if prey:
            return pick([f"{subject} took on {name(to)} with the {KIND[p.piece_type]}.", f"{subject} took {s.names.owner(prey.color)} {KIND[prey.piece_type]} on {name(to)} with the {KIND[p.piece_type]}."])
        return pick([f"{subject} moved the {KIND[p.piece_type]} from {name(frm)} to {name(to)}.", f"{subject} played {KIND[p.piece_type]} to {name(to)}."])
    if what == "used to defend":
        return f"On {name(x[0])}, {s.names.owner(x[1].color)} {KIND[x[1].piece_type]} was protecting {noun(s, x[2], x[3])}. Now it is not."
    if what == "rights":
        return f"{who(s, x[0])} can still castle." if x[1] else f"{who(s, x[0])} cannot castle any more."
    raise ValueError(what)


# ---------------------------------------------------------------- true statements about a position


def truths(s: Spot, rng: random.Random) -> list[tuple]:
    """A mixed bag of true statements, the kind a tutor would want to use."""
    b, out = s.now, []
    pieces = b.piece_map()

    def some(options: list, n: int) -> None:
        rng.shuffle(options)
        out.extend(options[:n])

    out.append(("moved", s.move.from_square, s.move.to_square, s.before.piece_at(s.move.from_square), s.before.piece_at(s.move.to_square)))
    pairs = [(a, t) for a in pieces for t in b.attacks(a) if t in pieces]
    some([("attacks", a, t, pieces[a], pieces[t]) for a, t in pairs if pieces[a].color != pieces[t].color], 3)
    some([("defends", a, t, pieces[a], pieces[t]) for a, t in pairs if pieces[a].color == pieces[t].color and pieces[t].piece_type != chess.KING], 2)
    some([("covers", a, t, pieces[a]) for a in pieces for t in b.attacks(a) if t not in pieces and pieces[a].piece_type != chess.PAWN], 1)
    some([("loose", q, p) for q, p in pieces.items() if p.piece_type not in (chess.KING, chess.PAWN) and not b.attackers(p.color, q)], 2)
    some([("count", q, p, len(b.attackers(not p.color, q)), len(b.attackers(p.color, q))) for q, p in pieces.items() if p.piece_type != chess.KING and b.attackers(not p.color, q)], 2)
    for colour in chess.COLORS:
        t = turned(b, colour)
        if t is None:
            continue
        for kind, moves in (("takes", list(t.generate_legal_captures())), ("goes", [m for m in t.legal_moves if not t.is_capture(m) and not t.is_castling(m)])):
            forcing = [(kind, m.from_square, pieces[m.from_square], m.to_square, "check") for m in moves if t.gives_check(m) and not m.promotion]
            some([c for c in forcing if holds(s, (*c[:4], "mate"))], 1)
            some(forcing, 1)
            some([(kind, m.from_square, pieces[m.from_square], m.to_square, "") for m in moves if not m.promotion], 1)
        forks = []
        for m in t.legal_moves:
            if m.promotion or t.is_castling(m) or t.piece_type_at(m.from_square) == chess.KING:
                continue
            a = t.copy(stack=False)
            a.push(m)
            prey = [(q, a.piece_at(q)) for q in a.attacks(m.to_square) if a.piece_at(q) and a.piece_at(q).color != colour and a.piece_type_at(q) != chess.PAWN]
            if len(prey) == 2:
                forks.append(("hits", m.from_square, pieces[m.from_square], m.to_square, tuple(prey)))
        some(forks, 1)
        some([("pinned", q, p, by, pieces[by]) for q, p in pieces.items() if p.color == colour and p.piece_type != chess.KING and b.is_pinned(colour, q)
              for by in b.pin(colour, q) if by in pieces and pieces[by].color != colour and by in b.attackers(not colour, q)], 1)
        n = sum(m.from_square == t.king(colour) and not t.is_castling(m) for m in t.legal_moves)
        if n < 4:
            out.append(("king moves", colour, n))
        if b.has_castling_rights(colour):
            out.append(("rights", colour, True))
        kind = rng.choice((chess.PAWN, chess.ROOK, chess.BISHOP, chess.KNIGHT))
        out.append(("number", colour, kind, len(b.pieces(kind, colour))))
    big = [(q, p) for q, p in pieces.items() if p.piece_type in (chess.ROOK, chess.QUEEN, chess.KING, chess.BISHOP)]
    some([("same", line, q, r, p, o) for q, p in big for r, o in big if q < r for line in ("file", "rank", "diagonal") if holds(s, ("same", line, q, r, p, o))], 1)
    out.append(("material", balance(b, s.names.you)))
    some([("open", f, True) for f in range(8) if not b.pawns & chess.BB_FILES[f]], 1)
    if b.is_check():
        out.append(("check", b.turn))
    held = [("used to defend", s.move.from_square, s.before.piece_at(s.move.from_square), t, s.now.piece_at(t)) for t in s.before.attacks(s.move.from_square) if s.now.piece_at(t)]
    some([c for c in held if holds(s, c)], 1)
    assert all(holds(s, c) for c in out), [c for c in out if not holds(s, c)]
    return out


def as_fact(s: Spot, claim: tuple, i: int) -> Fact:
    text = word(s, claim)
    return Fact(f"f{i}", claim[0], text[0].upper() + text[1:], fen=s.now.fen())


def line_fact(s: Spot, i: int) -> Fact:
    """What happens next, move by move, told by code."""
    board, parts = s.now.copy(stack=False), []
    for m in s.line[:3]:
        p, prey = board.piece_at(m.from_square), board.piece_at(m.to_square)
        what = f"takes {noun(s, m.to_square, prey)}" if prey else f"goes to {chess.square_name(m.to_square)}"
        a = board.copy(stack=False)
        a.push(m)
        parts.append(f"{s.names.owner(p.color)} {KIND[p.piece_type]} {what}{', mate' if a.is_checkmate() else ', check' if a.is_check() else ''}")
        board = a
    text = "; then ".join(parts) + "."
    return Fact(f"f{i}", "line", text[0].upper() + text[1:], reveals=4, fen=s.now.fen(), data={"moves": [m.uci() for m in s.line[:3]]})


# ---------------------------------------------------------------- the same statements, made false


def falsehoods(s: Spot, rng: random.Random, n: int = 40) -> list[tuple]:
    """True statements with one thing changed, kept only when python-chess says the result is false."""
    b, out = s.now, []
    pieces = b.piece_map()
    squares, everything = list(pieces), truths(s, rng)

    def other(p: chess.Piece) -> chess.Piece:
        return rng.choice([chess.Piece(p.piece_type, not p.color), chess.Piece(rng.choice([k for k in chess.PIECE_TYPES if k != p.piece_type]), p.color)])

    def twist(c: tuple) -> tuple:
        what, x = c[0], list(c[1:])
        if what in ("attacks", "defends"):
            way = rng.randrange(6)
            if way == 0:
                return ("defends" if what == "attacks" else "attacks", *x)
            if way == 1:
                t = rng.choice(squares)
                return what, x[0], t, x[2], pieces[t]
            if way == 2:
                a = rng.choice(squares)
                return what, a, x[1], pieces[a], x[3]
            if way == 3:
                return what, rng.randrange(64), *x[1:]
            if way == 4:
                return what, x[0], x[1], other(x[2]), x[3]
            return what, x[0], x[1], x[2], other(x[3])
        if what == "covers":
            return what, x[0], rng.randrange(64), x[2]
        if what in ("loose", "guarded"):
            return rng.choice([("guarded" if what == "loose" else "loose", *x), (what, (q := rng.choice(squares)), pieces[q]), (what, x[0], other(x[1]))])
        if what == "count":
            return what, x[0], x[1], max(0, x[2] + rng.choice((-1, 0, 1))), max(0, x[3] + rng.choice((-1, 1)))
        if what in ("takes", "goes"):
            way = rng.randrange(4)
            if way == 0:
                return what, x[0], x[1], x[2], rng.choice(("check", "mate"))
            if way == 1:
                return what, x[0], x[1], rng.choice([q for q in squares if q != x[2]] if what == "takes" else [q for q in range(64) if q not in pieces]), x[3]
            if way == 2:
                a = rng.choice(squares)
                return what, a, pieces[a], x[2], x[3]
            return what, x[0], other(x[1]), x[2], x[3]
        if what == "hits":
            q = rng.choice([q for q in squares if pieces[q].color != x[1].color and q != x[2]])
            return what, x[0], x[1], x[2], (x[3][0], (q, pieces[q]))
        if what == "pinned":
            q = rng.choice([q for q in squares if pieces[q].color == x[1].color])
            return what, q, pieces[q], x[2], x[3]
        if what == "material":
            k = rng.randrange(5)
            return what, tuple(v + (rng.choice((-1, 1)) if i == k else 0) for i, v in enumerate(x[0]))
        if what == "number":
            return what, x[0], x[1], max(0, x[2] + rng.choice((-1, 1)))
        if what in ("open", "rights"):
            return rng.choice([(what, x[0], not x[1]), (what, rng.randrange(8) if what == "open" else not x[0], x[1])])
        if what == "same":
            q = rng.choice(squares)
            return rng.choice([(what, x[0], x[1], q, x[3], pieces[q]), (what, rng.choice([k for k in ("file", "rank", "diagonal") if k != x[0]]), *x[1:])])
        if what == "king moves":
            return what, x[0], max(0, x[1] + rng.choice((-1, 1, 2)))
        if what in ("check", "turn"):
            return what, not x[0]
        if what == "moved":
            way = rng.randrange(4)
            if way == 0:
                return what, rng.randrange(64), *x[1:]
            if way == 1:
                return what, x[0], rng.randrange(64), *x[2:]
            return what, x[0], x[1], other(x[2]), x[3]
        if what == "used to defend":
            t = rng.choice([q for q in squares if pieces[q].color == x[1].color and q != s.move.to_square])
            return what, x[0], x[1], t, pieces[t]
        return c

    extra = [("check", b.turn), ("turn", b.turn)] + [("pinned", q, p, by, pieces[by]) for q, p in list(pieces.items())[:3] for by in squares[:1]] + [("open", f, not b.pawns & chess.BB_FILES[f]) for f in range(8)]
    extra += [("stands", p.color, p.piece_type, rng.randrange(64)) for p in rng.sample(list(pieces.values()), 4)] + [("stands", (p2 := other(p)).color, p2.piece_type, q) for q, p in rng.sample(list(pieces.items()), 4)]
    for _ in range(n * 20):
        c = rng.choice(everything + extra)
        false = c if c[0] == "stands" else twist(c)
        try:
            if false not in out and not holds(s, false):
                out.append(false)
        except (AttributeError, KeyError, ValueError):
            continue
        if len(out) >= n:
            break
    return out
