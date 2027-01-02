"""Verdicts, lines and positions as small true sentences. Everything the tutor says about a mistake starts here.

A mistake becomes a ladder: each step gives a little more away (see docs/ARCHITECTURE.md). Every fact carries the proof of
what it says in `data["proof"]`, a list of [claim, arguments...] that hold in `fact.fen`, and in `data["ask"]` the
questions a coach could ask at that step. Facts about a move of a line also carry `data["move"]` (UCI) and
`data["before"]` (the position before it); their `fen` is the position after it.
"""

from __future__ import annotations

import re
from collections import Counter

import chess

from luft.board import cause, hints, plans, words
from luft.board.model import MATE_GAIN, VALUE, Fact, Idea, Line, Names, Verdict
from luft.board.motifs import exchange, explanations, find_idea, material, payoff, pins, takers

LONGEST_LINE = 5  # answers after the first move that are still told; more than that nobody follows
_KINDS = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def _name(square: chess.Square) -> str:
    return chess.square_name(square)


def _piece(board: chess.Board, square: chess.Square, names: Names) -> str:
    """'your rook on a8', but only 'your king': there is just one."""
    if board.piece_type_at(square) == chess.KING:
        return f"{names.owner(board.color_at(square))} king"
    return words.piece_at(board, square, names)


def _says(board: chess.Board, move: chess.Move, names: Names) -> str:
    """The move in words, with the name of what it takes: 'Rosa's queen takes your knight on g5, check'."""
    text = words.say(board, move, names)
    if board.piece_type_at(move.to_square):
        text = text.replace(f"takes {_name(move.to_square)}", f"takes {words.piece_at(board, move.to_square, names)}")
    return text


def _pieces(pieces: Counter) -> str:
    """'a rook and two pawns'"""
    return words.join(f"{'a' if pieces[k] == 1 else words.number(pieces[k])} {chess.piece_name(k)}{'s' if pieces[k] > 1 else ''}" for k in _KINDS if pieces[k])


def _verb(names: Names, colour: chess.Color, singular: str, plural: str) -> str:
    return plural if colour == names.you else singular


def _after(board: chess.Board, move: chess.Move) -> chess.Board:
    after = board.copy(stack=False)
    after.push(move)
    return after


def king_steps(board: chess.Board, colour: chess.Color) -> chess.SquareSet:
    """The squares the king could go to if it were its turn: free or capturable, and not covered."""
    king = board.king(colour)
    without = board.occupied & ~chess.BB_SQUARES[king]
    return chess.SquareSet(
        s for s in chess.scan_forward(chess.BB_KING_ATTACKS[king] & ~board.occupied_co[colour])
        if not board.attackers_mask(not colour, s, without) & ~chess.BB_SQUARES[s])


def _ahead(board: chess.Board, colour: chess.Color) -> chess.Bitboard:
    """The squares in front of a king that stands on its own edge of the board, otherwise nothing."""
    king = board.king(colour)
    edge, inward = (0, 1) if colour == chess.WHITE else (7, 6)
    return chess.BB_KING_ATTACKS[king] & chess.BB_RANKS[inward] if chess.square_rank(king) == edge else chess.BB_EMPTY


def shut_in(board: chess.Board, colour: chess.Color) -> bool:
    """The king stands on its own edge and its own pieces fill every square in front of it."""
    ahead = _ahead(board, colour)
    return bool(ahead) and not ahead & ~board.occupied_co[colour]


# ---------------------------------------------------------------- a line and its idea, seen from the student's chair


class Story:
    def __init__(self, board: chess.Board, line: Line, idea: Idea, names: Names, played: bool = False):
        """`played`: this is about a move the student has made, and not only about a position."""
        self.names, self.idea, self.moves, self.played = names, idea, line.moves, played
        self.hunter = board.turn
        self.lost = board.turn != names.you  # the student is the one who suffers
        self.boards = [board.copy(stack=False)]
        for move in line.moves:
            self.boards.append(_after(self.boards[-1], move))
        self.start = self.boards[0]
        # Index of the last move that is told.
        self.end = self._end(min(payoff(board, line, idea), LONGEST_LINE)) if idea.gain else 0

    def _end(self, last: int) -> int:
        """Go on while something is taken back, or the other side takes a piece too. Otherwise the count at the end would
        only be true for a moment."""
        while last + 1 < len(self.moves) and last + 1 < LONGEST_LINE:
            board, answer = self.boards[last + 1], self.moves[last + 1]
            victim = board.piece_type_at(answer.to_square)
            if not victim or (victim == chess.PAWN and answer.to_square != self.moves[last].to_square):
                break
            last += 1
            if last + 1 < len(self.moves) and self.boards[last + 1].is_capture(self.moves[last + 1]):
                last += 1
        while last + 1 < len(self.moves) and self.boards[last].is_capture(self.moves[last]) and self.moves[last + 1].to_square == self.moves[last].to_square:
            last += 1  # however long the line is already: what is taken back counts
        return last

    def origin(self, square: chess.Square, ply: int, since: int = 0) -> chess.Square:
        """Where the piece that stands on `square` after `ply` moves stood at the start, or after `since` moves."""
        for move in reversed(self.moves[since:ply]):
            if move.to_square == square:
                square = move.from_square
        return square

    def hit(self) -> list[chess.Square]:
        """The victims, where they stand at the start. The piece that falls comes last for a guard that is removed."""
        i = self.idea
        at = i.ply if i.id in ("loose", "defender") else i.ply + 1
        return [] if i.id in ("promotion", "quiet") else [self.origin(s, at) for s in i.targets]

    @property
    def guard(self) -> bool:
        """A pin that matters because the pinned piece would otherwise take, or save its king."""
        i, move = self.idea, self.moves[self.idea.ply]
        if i.id != "pin":
            return False
        after = self.boards[i.ply + 1]
        return i.gain >= MATE_GAIN or (move.to_square != i.by and move.to_square in after.attacks(i.targets[0]))

    def flags(self) -> set[str]:
        """What is true here, in the vocabulary of hints.py."""
        i, start, foe = self.idea, self.start, not self.hunter
        first, then = self.moves[0], self.boards[1]
        before, move = self.boards[i.ply], self.moves[i.ply]
        king = start.king(foe)
        out = {
            "lost": self.lost, "played": self.played, "now": i.ply == 0, "mate": i.gain >= MATE_GAIN, "at_once": then.is_checkmate(), "check": then.is_check(),
            "king": bool(i.targets) and self.boards[i.ply + 1].piece_type_at(i.targets[0]) == chess.KING, "two": len(i.targets) == 2,
            "guard": self.guard, "shut_in": shut_in(start, foe), "stuck": not king_steps(start, foe),
        }
        if i.id == "loose":
            sq = i.targets[0]
            theirs, own = before.attackers(self.hunter, sq), before.attackers(foe, sq)
            holds = start.attackers(foe, self.hit()[0])  # what protects it as things stand, and not when it comes to that
            out |= {"alone": not own, "bare": not holds, "held": not own and len(holds) == 1, "line": before.piece_type_at(move.from_square) in (chess.BISHOP, chess.ROOK, chess.QUEEN), "pawn": before.piece_type_at(sq) == chess.PAWN, "outnumbered": len(theirs) > len(own), "several": len(theirs) >= 2,
                    "cheaper": VALUE[before.piece_type_at(move.from_square)] < VALUE[before.piece_type_at(sq)]}
        if i.id == "pin":
            out["standing"] = any(p.pinned == self.hit()[0] and p.king == king for p in pins(start, foe))
        if i.id == "defender":
            out["taken"] = move.to_square == i.targets[0]
        takers = self.takers()
        out["one_taker"] = len(takers) == 1
        out["leaps"] = start.piece_type_at(first.from_square) == chess.KNIGHT
        out["beside"] = chess.square_distance(first.from_square, first.to_square) == 1
        out["far"] = not out["leaps"] and chess.square_distance(first.from_square, first.to_square) > 2
        return {k for k, v in out.items() if v}

    def takers(self) -> set[chess.Square]:
        to = chess.BB_SQUARES[self.moves[0].to_square]
        return {m.from_square for m in self.start.generate_legal_moves(to_mask=to)}

    def words(self) -> dict[str, str]:
        n, start, foe = self.names, self.start, not self.hunter
        theirs, his = n.owner(self.hunter), n.owner(foe)
        first, hit = self.moves[0], self.hit()
        said = [_piece(start, s, n) for s in hit[:3]]
        main = said[-1] if self.idea.id == "defender" else said[0] if said else ""
        king, steps = start.king(foe), len(king_steps(start, foe))
        a, b = first.from_square, first.to_square
        return {
            "H": "you" if self.hunter == n.you else n.foe, "has": "have" if self.hunter == n.you or n.foe == "they" else "has", "V": "you" if foe == n.you else n.foe, "Hs": theirs, "Vs": his,
            "a_move": "one enemy move" if self.lost else "one of your moves", "a_piece": "one enemy piece" if self.lost else "one of your pieces",
            "one": f"one of {his} pieces", "another": f"another of {his} pieces", "foe": n.foe, "he": n.he, "him": n.him, "his": n.his,
            "it": main, "the_it": re.sub(r"^.* (?=\w+ on \w\d$)", "the ", main), "them": words.join(said), "other": next((x for s, x in zip(hit[:3], said, strict=True) if s != king), main), "sq": _name(hit[-1] if self.idea.id == "defender" else hit[0]) if hit else _name(b),
            "doer": words.piece_at(start, a, n), "king": _name(king), "n_squares": "one square" if steps == 1 else f"{words.number(steps)} squares",
            "n_takers": words.number(len(self.takers())), "area": "" if self.idea.id == "quiet" else _area(self.idea.by if self.idea.by is not None else b),
            "way": "diagonal" if chess.square_file(a) != chess.square_file(b) and chess.square_rank(a) != chess.square_rank(b) else
                   "file" if chess.square_file(a) == chess.square_file(b) else "row",
        }


def _area(square: chess.Square) -> str:
    file = chess.square_file(square)
    return "on the queenside" if file < 3 else "in the centre" if file < 5 else "on the kingside"


def _in_area(square: chess.Square) -> list:
    return ["area", _name(square), _area(square).split()[-1]]


# ---------------------------------------------------------------- steps 1 to 3


def _ask(options: tuple[str, ...], flags: set[str], w: dict[str, str], seed: str, said: str = "") -> list[str]:
    """`said` is the sentence in front of the question. What it has named is not named in full a second time."""
    w = w | _short(w, said) if said else w
    return [_cap(hints.fill(q, w)) for q in hints.pick(hints.usable(options, flags), seed, len(options))]


def _short(w: dict[str, str], said: str) -> dict[str, str]:
    """"Your pawn on c7" has just been named, so now it is "that pawn"."""
    out = {}
    for key in ("it", "doer", "better_piece", "them"):
        name = w.get(key, "")
        if " on " in name and name.lower() in said.lower():  # "your king" is short enough
            kinds = re.findall(r"\b(king|queen|rook|bishop|knight|pawn)\b", name)
            out[key] = f"that {kinds[0]}" if len(kinds) == 1 else "them"
    return out


_NAMED = re.compile(r"\b(?:your|his|her|their|the|(?:The )?[A-Z][\w-]*'s) (queen|rook|bishop|knight|pawn) on [a-h][1-8]\b", re.I)


def _shorter(question: str, said: str) -> str:
    """The same for a question that is written out already: "that knight" for the only knight the sentence before it names."""
    named = {m[0].lower(): m[1] for m in _NAMED.finditer(said)}
    once = {full: kind for full, kind in named.items() if list(named.values()).count(kind) == 1}
    return _cap(_NAMED.sub(lambda m: f"that {m[1]}" if m[0].lower() in once else m[0], question))


def aloud(fact: Fact) -> list[str]:
    """Every way to say a hint from step 2 on. A question that names the piece itself needs no sentence in front of it that
    announces the piece."""
    return fact.data.get("whole") or [f"{fact.text} {q}" for q in fact.data["ask"]]


_ANNOUNCES = re.compile(r"^(?:It is about|It starts with|It was a move with) ")


def _on_its_own(questions: list[str], said: str) -> list[str]:
    """Those of the questions that name what the sentence in front of them only announces."""
    names = [m[0].lower() for m in _NAMED.finditer(said)] or [m[0].lower() for m in re.finditer(r"\b(?:your|[A-Z][\w-]*'s) king\b", said)]
    return [q for q in questions if names and all(n in q.lower() for n in names)] if _ANNOUNCES.match(said) else []


def _hints(s: Story) -> list[Fact]:
    """The first three steps. None of them, nor all of them together, may give the move away."""
    i, w, flags, fen = s.idea, s.words(), s.flags(), s.start.fen()
    hit = s.hit()
    tone = "danger" if s.lost else "good"

    def told(options: tuple[str, ...], step: str) -> str:
        return hints.fill(hints.pick(hints.usable(options, flags), fen + step)[0], w)

    def ask(options: tuple[str, ...], step: str, said: str = "") -> list[str]:
        return _ask(options, flags, w, fen + step, said)

    out = [Fact("idea", "idea", told(hints.IDEA[i.id], "1"), 1, fen, tone="idea",
                data={"idea": i.id, "gain": i.gain, "ask": ask(hints.IDEA_ASK[i.id], "1"), "means": ask(hints.MEANING.get(i.id, ()), "1"), "proof": _idea_proof(s, flags)})]
    rings = [start for start in hit if i.id != "defender" or start == hit[-1]]
    if i.id in ("mate", "backrank"):
        rings = [s.start.king(not s.hunter)]
    danger = told(hints.DANGER[i.id], "2")
    out.append(Fact("danger", "danger", danger, 2, fen, tuple(rings), tone=tone,
                    data={"idea": i.id, "ask": ask(hints.DANGER_ASK[i.id], "2", danger), "whole": ask(hints.ONE_BREATH.get(i.id, ()), "2"), "proof": _danger_proof(s, flags, rings)}))
    first = s.moves[0]
    if first.to_square in rings and i.id != "quiet":
        w = w | {"sq": _name(first.to_square)}
        out.append(Fact("who", "piece", told(hints.WHO_HIDDEN, "3"), 3, fen, (first.to_square,), tone=tone,
                        data={"idea": i.id, "ask": _ask(hints.WHO_HIDDEN_ASK, flags, w, fen), "whole": _ask(hints.WHO_HIDDEN_BREATH, flags, w, fen),
                              "proof": [["takers", _name(first.to_square), len(s.takers())], ["from_where", first.uci(), w["way"], [k for k in ("far", "beside", "leaps") if k in flags]]]}))
    else:
        who = told(hints.WHO, "3")
        out.append(Fact("who", "piece", who, 3, fen, (first.from_square,), tone="idea",
                        data={"idea": i.id, "ask": ask(hints.WHO_ASK, "3", who), "whole": ask(hints.WHO_ASK, "3"), "proof": [_on(s.start, first.from_square), ["legal", first.uci()]]}))
    return out


def _on(board: chess.Board, square: chess.Square) -> list:
    return ["piece", _name(square), board.piece_at(square).symbol()]


def _idea_proof(s: Story, flags: set[str]) -> list[list]:
    """Claims about the position after moves of the line start with "after" and the moves that lead there."""
    i, now = s.idea, [m.uci() for m in s.moves[: s.idea.ply]]
    then = now + [s.moves[i.ply].uci()]
    if i.id == "loose":
        sq = _name(i.targets[0])
        out = [["after", now, "legal", then[-1]]]
        out += [["after", now, "no_guard", sq]] if "alone" in flags else []
        out += [["after", now, "cheaper", then[-1]]] if "cheaper" in flags and "alone" not in flags else []
        out += [["after", now, "outnumbered", sq]] if "outnumbered" in flags and "alone" not in flags else []
        return out + _mate_proof(s)
    if i.id == "fork":
        return [["after", then, "attacks", _name(i.by), _name(t)] for t in i.targets]
    if i.id == "pin":
        return [["after", then, "pinned", _name(i.targets[0]), _name(i.by)], *_mate_proof(s)]
    if i.id == "skewer":
        return [["after", then, "behind", _name(i.by), _name(i.targets[0]), _name(i.targets[1])]]
    if i.id in ("mate", "backrank"):
        return _mate_proof(s) + ([["shut_in", chess.COLOR_NAMES[not s.hunter]]] if "shut_in" in flags else [])
    if i.id in ("discovered", "trapped"):
        return [["after", then, "attacks", _name(i.by), _name(i.targets[0])]]
    if i.id == "defender":
        return [["after", now, "guards", _name(i.targets[0]), _name(i.targets[1])]]
    if i.id == "promotion":
        return [["after", now, "legal", then[-1]]]
    return []


def _mate_proof(s: Story) -> list[list]:
    return [["after", [m.uci() for m in s.moves], "mate"]] if s.idea.gain >= MATE_GAIN and s.boards[-1].is_checkmate() else []


def _danger_proof(s: Story, flags: set[str], rings: list[chess.Square]) -> list[list]:
    i, out = s.idea, [_on(s.start, sq) for sq in rings]
    if i.id == "pin" and "standing" in flags:
        out.append(["pinned", _name(rings[0]), None])
    if i.id in ("pin", "skewer") and i.ply == 0:
        out.append(["aligned", _name(rings[0]), _name(rings[1])])
    if i.id == "mate":
        out.append(["king_steps", chess.COLOR_NAMES[not s.hunter], len(king_steps(s.start, not s.hunter))])
    if i.id == "backrank" and "shut_in" in flags:
        out.append(["shut_in", chess.COLOR_NAMES[not s.hunter]])
    if i.id == "promotion":
        out.append(_in_area(i.by))
    return out


# ---------------------------------------------------------------- step 4: the line, move by move


def _why(s: Story, ply: int) -> tuple[str, list[tuple[int, int]], list[int], list[list]]:
    """What the move that carries the idea does: a sentence, arrows, squares to ring, proof. Checked on the board after it."""
    i, n = s.idea, s.names
    after, move = s.boards[ply + 1], s.moves[ply]
    his = n.owner(not s.hunter)
    if i.id == "loose" and i.ply == ply:
        if any(m.to_square == move.to_square for m in after.legal_moves):
            return "", [(move.from_square, move.to_square)], [], []
        who = "you" if s.hunter != n.you else n.foe
        text = "" if after.is_checkmate() else hints.fill(hints.pick(list(hints.NO_RETAKE), after.fen())[0], {"who": who})
        return text, [(move.from_square, move.to_square)], [], [["no_retake", _name(move.to_square)]]
    if i.id == "defender" and ply == i.ply + 1:
        guard, falls = i.targets
        if move.from_square == guard and after.color_at(falls) == (not s.hunter) and falls not in after.attacks(move.to_square):
            return f"It no longer protects {_piece(after, falls, n)}.", [], [falls], [["not_attacks", _name(move.to_square), _name(falls)]]
        return "", [], [], []
    if i.ply != ply:
        return "", [], [], []
    match i.id:
        case "fork":
            rest = [t for t in i.targets if after.piece_type_at(t) != chess.KING]
            said = words.join(_piece(after, t, n) for t in rest[:3])
            text = f"It also attacks {said}." if len(rest) < len(i.targets) else f"It attacks {said} at the same time."
            return text, [(i.by, t) for t in i.targets], list(i.targets), [["attacks", _name(i.by), _name(t)] for t in i.targets]
        case "pin":
            pinned, king = i.targets
            it = _cap(_piece(after, pinned, n))
            proof = [["pinned", _name(pinned), _name(i.by)]]
            if i.gain >= MATE_GAIN:
                return f"{it} cannot help, because {his} king stands behind it.", [(i.by, king)], [pinned], proof
            if s.guard:
                return f"{it} may not take it, because {his} king stands behind it.", [(i.by, king)], [pinned], [*proof, ["attacks", _name(pinned), _name(move.to_square)]]
            return f"{it} may not leave the line, because {his} king stands behind it.", [(i.by, pinned)], [pinned, king], proof
        case "skewer":
            front, back = i.targets
            return (f"{_cap(_piece(after, back, n))} stands right behind {_piece(after, front, n)}.", [(i.by, back)], [front, back],
                    [["behind", _name(i.by), _name(front), _name(back)]])
        case "backrank":
            return f"{_cap(his)} king cannot get away from the edge, because its own pieces are in the way.", [], [i.targets[0]], [["shut_in", chess.COLOR_NAMES[not s.hunter]]]
        case "discovered":
            hit = i.targets[0]
            text = f"That opens the line for {_piece(after, i.by, n)}, " + (
                "and that is where the check comes from." if after.piece_type_at(hit) == chess.KING else f"which now attacks {_piece(after, hit, n)}.")
            return text, [(i.by, hit)], [hit], [["attacks", _name(i.by), _name(hit)]]
        case "trapped":
            hit = i.targets[0]
            return f"{_cap(_piece(after, hit, n))} is attacked and has no safe square.", [(i.by, hit)], [hit], [["attacks", _name(i.by), _name(hit)], ["trapped", _name(hit)]]
        case "defender" if move.to_square == i.targets[0]:
            falls = i.targets[1]
            return (f"The piece it took was protecting {_piece(after, falls, n)}.", [(move.from_square, move.to_square)], [falls],
                    [["before", "guards", _name(i.targets[0]), _name(falls)]])
    return "", [], [], []


def _reply(board: chess.Board, move: chess.Move, names: Names, taken_on: chess.Square | None) -> str:
    """The answer of the side that is being hit, told as part of the story. `taken_on`: where something was just taken."""
    side = board.turn
    who, whose = ("you", "your") if side == names.you else (names.foe, names.his)
    kind = board.piece_type_at(move.from_square)
    piece, to = chess.piece_name(kind), _name(move.to_square)
    after = _after(board, move)
    end = ", mate" if after.is_checkmate() else ", check" if after.is_check() else ""
    if board.is_capture(move) and board.piece_type_at(move.to_square):
        if move.to_square == taken_on:
            return f"{_cap(who)} {_verb(names, side, 'takes', 'take')} back with {whose} {piece}{end}."
        return f"{_cap(who)} {_verb(names, side, 'takes', 'take')} {words.piece_at(board, move.to_square, names)} with {whose} {piece}{end}."
    if kind == chess.KING and not board.is_castling(move):
        return f"{_cap(names.owner(side))} king {'steps away' if board.is_check() else 'goes'} to {to}{end}."
    if board.is_check():
        return f"{_cap(names.owner(side))} {piece} goes in between on {to}{end}."
    return f"{_cap(words.say(board, move, names))}."


def _steps(s: Story, kind: str = "answer", plain: plans.Reason | None = None) -> list[Fact]:
    """One fact for every move of the line that matters. `plain`: why it is strong although nothing falls."""
    out: list[Fact] = []
    for ply in range(s.end + 1):
        board, after, move = s.boards[ply], s.boards[ply + 1], s.moves[ply]
        hunting = ply % 2 == 0
        if hunting:
            text = f"{_cap(_says(board, move, s.names))}."
        else:
            last = s.moves[ply - 1]
            text = _reply(board, move, s.names, last.to_square if s.boards[ply - 1].is_capture(last) else None)
        if s.idea.id == "quiet" and ply == 0 and kind == "answer":
            text = f"{_cap(s.names.owner(s.hunter))} best answer is {_noun(board, move)}." if s.lost else f"There was {_noun(board, move)}."
        why, arrows, rings, proof = _why(s, ply)
        if plain and ply == 0:
            why, arrows, rings, proof = (plain.why, plain.arrows, plain.rings, plain.why_proof) if plain.here else (plain.better, plain.arrows, (), plain.better_proof)
        tone = ("danger" if s.lost else "good") if hunting else ("you" if s.lost else "idea")
        data = {"move": move.uci(), "before": board.fen(), "idea": s.idea.id, "proof": [["before", "legal", move.uci()], *_end_proof(after), *proof]}
        if ply == 0:
            data["ask"] = _ask(hints.AFTER_ASK, set(), {"foe": s.names.foe}, board.fen())
        out.append(Fact(kind if ply == 0 else f"line{ply}", kind if ply == 0 else "line", f"{text} {why}".strip(), 4, after.fen(),
                        tuple(rings), tuple(arrows), tone, data))
    return out


def _noun(board: chess.Board, move: chess.Move) -> str:
    """The move as a thing: "castling kingside", "knight to f3"."""
    return words.say(board, move).replace("castles", "castling")


def _end_proof(after: chess.Board) -> list[list]:
    return [["mate"]] if after.is_checkmate() else [["check"]] if after.is_check() else []


def _tally(before: chess.Board, end: chess.Board, names: Names) -> tuple[Counter, Counter, Counter, list[str]]:
    """What the student has lost and got between these two positions, what both sides have lost, and who has a new queen."""

    def balance(colour: chess.Color) -> tuple[Counter, Counter]:
        gone = Counter({k: chess.popcount(before.pieces_mask(k, colour)) - chess.popcount(end.pieces_mask(k, colour)) for k in _KINDS})
        new = Counter({k: -v for k, v in gone.items() if v < 0})
        gone[chess.PAWN] -= sum(new.values())  # a pawn that became something else is not lost
        return +gone, new

    (mine, my_new), (theirs, their_new) = balance(names.you), balance(not names.you)
    both = mine & theirs
    return mine - both, theirs - both, both, [f"{who} a new {chess.piece_name(max(new))}" for who, new in ((f"{names.foe} has", their_new), ("you have", my_new)) if new]


def _sum(end: chess.Board, lost: Counter, got: Counter, names: Names) -> str:
    says = hints.MATED if end.is_checkmate() else hints.SWAPPED if lost and got else hints.LOST if lost else hints.GOT if got else ()
    return hints.fill(hints.pick(list(says), end.fen())[0], {"lost": _pieces(lost), "got": _pieces(got), "foe": names.foe, "has": "have" if names.foe == "they" else "has"}) if says else ""


def _count(before: chess.Board, s: Story) -> Fact:
    """What the pieces on the board say after the part of the line that is told, compared with `before`."""
    end, names = s.boards[s.end + 1], s.names
    lost, got, both, fresh = _tally(before, end, names)
    last, worth = s.moves[s.end], lambda c: sum(VALUE[k] * n for k, n in c.items())  # noqa: E731
    if end.is_checkmate() and s.end:  # the first move is not mate yet, and the king may still have an answer or two
        text = hints.pick(list(hints.MATED_LATER), end.fen())[0]
    elif not end.is_game_over() and s.boards[s.end].is_capture(last) and exchange(end, last.to_square, end.turn) > 0:  # somebody can still take back: then the sum is not the last word
        again = f"{'You' if end.turn == names.you else names.foe} can take"
        text = f"{again} there once more." if (end.turn == names.you) != s.lost else f"{again} back, but that does not make it good again." if s.lost else f"{again} back, and it was the best move all the same."
    elif s.lost and lost and worth(got) >= worth(lost):  # "you give a knight, and you get a bishop and a pawn" sounds like a bargain
        text = f"You keep {_pieces(got)}, but {_pieces(lost)} of yours goes for that, and there was more to have."
    elif text := _sum(end, lost, got, names):
        pass
    elif fresh:
        text = f"After that {fresh.pop(0)}."
    elif both:
        text = "After that both sides have lost the same."
    else:
        text = "After that nobody has won or lost a piece."
    lost_ids, got_ids = ({chess.piece_name(k): v for k, v in c.items()} for c in (lost, got))
    proof = [["count", before.fen(), lost_ids, got_ids]]
    if not end.is_checkmate():
        text += "".join(f" {_cap(x)}." for x in fresh)
    if s.idea.id == "promotion" and s.idea.ply > s.end:
        pawn = s.origin(s.idea.by, s.idea.ply + 1, s.end + 1)
        text += f" A few moves later {_piece(end, pawn, names)} becomes a {chess.piece_name(s.moves[s.idea.ply].promotion)}."
        proof.append(["after", [m.uci() for m in s.moves[s.end + 1 : s.idea.ply]], "legal", s.moves[s.idea.ply].uci()])
    return Fact("count", "count", text, 4, end.fen(), tone="idea", data={
        "count": True, "mate": end.is_checkmate(), "you": chess.COLOR_NAMES[names.you], "from": before.fen(), "lost": lost_ids, "got": got_ids, "proof": proof})


# ---------------------------------------------------------------- the better move


def _better(v: Verdict, names: Names, story: Story | None, plain: plans.Reason | None = None) -> list[Fact]:
    """The better move and one reason that can be checked on the board. Nothing if there was no better move."""
    board, best = v.board, v.best[0]
    move = best.moves[0]
    if move == v.move:
        return []
    after = _after(board, move)
    ways, arrows, proof = ((plain.better,), plain.arrows, plain.better_proof) if plain and plain.better else _reason(v, names, story, after, move)
    reason = hints.pick(list(ways), after.fen())[0] if ways else ""
    said = _noun(board, move)
    text = f"Better was {said}." if v.kind == "allowed" else f"You could have played {said}."
    return [Fact("better", "better", f"{text} {reason}".strip(), 4, after.fen(), arrows=((move.from_square, move.to_square), *arrows), tone="good", data={
        "move": move.uci(), "before": board.fen(), "win": round(v.win_before), "win_played": round(v.win_after),
        "proof": [["before", "legal", move.uci()], *_end_proof(after), *proof], "ask": _ask(hints.AFTER_ASK, set(), {"foe": names.foe}, board.fen())})]


Why = tuple[tuple[str, ...], list[tuple[int, int]], list[list]]  # the ways to say it, arrows, proof


def _reason(v: Verdict, names: Names, story: Story | None, after: chess.Board, move: chess.Move) -> Why:
    you, foe, to = v.board.turn, not v.board.turn, move.to_square
    if after.is_checkmate():
        return (), [], []
    # 1. It wins something itself.
    best = v.best[0]
    chance = find_idea(v.board.copy(stack=False), best) if move == best.moves[0] else None
    if chance and chance.gain >= 1:
        own = Story(v.board, best, chance, names)
        if chance.gain >= MATE_GAIN:
            n = (len(best.moves) + 1) // 2
            return (f"That is mate in {words.number(n)}.",), [], [["line_mates", [m.uci() for m in best.moves]]]
        if striker := _takes_it(v, names, story, move):
            return striker
        why, arrows, _, proof = _why(own, 0)
        if chance.id == "loose" and chance.ply == 0:
            took = f"{names.owner(foe)} {chess.piece_name(v.board.piece_type_at(to))}"
            if proof:
                return (f"It takes {took}, and nobody can recapture.", f"It takes {took}, and nothing can take back."), [], proof
            if material(own.boards[own.end + 1], you) > material(v.board, you):
                return (f"It takes {took}, and that pays off.",), [], [["line_wins", [m.uci() for m in best.moves[: own.end + 1]]]]
            return (), [], []
        if why:
            return (why,), arrows, proof
    # That nothing can be taken now is only worth a word when something was taken.
    lost = story is not None and story.idea.id != "quiet" and v.kind == "allowed"
    rest = _pressure(after, to, names) or _does(v.board, move, after, names, lost) or (_calm(after, names) if lost else ((), [], []))
    if not lost:
        return rest
    # 2. The blow is gone, or it has lost its force.
    blow, hit = story.moves[0], story.hit()
    piece = _piece(v.board, blow.from_square, names) if v.board.color_at(blow.from_square) == foe else ""
    if striker := _takes_it(v, names, story, move):
        return striker
    if chess.between(blow.from_square, blow.to_square) & chess.BB_SQUARES[to] and piece:
        return ((f"It stands in the way of {piece}.", f"It closes the line of {piece}.", f"It goes in between, and {piece} does not get through."), [(blow.from_square, to)],
                [["between", _name(blow.from_square), _name(to), _name(blow.to_square)]])
    mine = chess.piece_name(after.piece_type_at(to))
    if after.is_check() and (checks := _does(v.board, move, after, names, True)) and ["no_retake", _name(to)] in checks[2]:
        return checks
    if move.from_square in hit and v.board.is_capture(move) and (taken := v.board.piece_type_at(to)) and VALUE[taken] >= 3:
        return ((f"Your {mine} takes a {chess.piece_name(taken)} instead of being taken.", f"The {mine} that was in danger takes a {chess.piece_name(taken)}."), [], [["before", "piece", _name(to), v.board.piece_at(to).symbol()], ["before", "legal", move.uci()]])
    if move.from_square in hit and mine != "king" and not after.is_attacked_by(foe, to):
        return (f"Nothing attacks your {mine} there.", f"On {_name(to)} nothing attacks your {mine}.", f"It takes your {mine} to a square that nothing attacks."), [], [["not_attacked", _name(to)]]
    for victim in hit:
        if after.color_at(victim) == you and after.piece_type_at(victim) != chess.KING and victim in after.attacks(to) and exchange(after, victim, foe) <= 0:
            it = _piece(after, victim, names)
            return (f"It protects {it}.", f"It gives {it} a protector.", f"Now something protects {it}."), [(to, victim)], [["guards", _name(to), _name(victim)]]
    if story.idea.id == "backrank":
        for fresh in king_steps(after, you) - king_steps(v.board, you):
            return (f"It gives your king a square on {_name(fresh)}.", f"Now your king has a way out on {_name(fresh)}."), [], [["king_can", _name(fresh)]]
    landing = blow.to_square
    if landing in after.attacks(to) and not after.piece_at(landing) and piece and not story.start.piece_at(landing):  # a piece of theirs was all it wanted there, otherwise
        return ((f"It covers {_name(landing)}, the square {piece} wants.", f"It covers {_name(landing)}, where {piece} wanted to go."), [(to, landing)],
                [["covers", _name(to), _name(landing)]])
    return rest


def _takes_it(v: Verdict, names: Names, story: Story | None, move: chess.Move) -> Why | None:
    """The piece that would have struck is taken itself."""
    if story is None or story.idea.id == "quiet" or v.kind != "allowed" or story.moves[0].from_square != move.to_square or v.board.color_at(move.to_square) in (None, v.board.turn):
        return None
    blow = story.moves[0]
    piece, aim = _piece(v.board, move.to_square, names), f"{'take on' if story.start.is_capture(blow) else 'go to'} {_name(blow.to_square)}"
    return ((f"It takes {piece}, which was going to {aim}.", f"It takes {piece}, and that is the piece that wanted to {aim}."), [],
            [["before", "piece", _name(move.to_square), v.board.piece_at(move.to_square).symbol()], ["before", "legal", move.uci()]])


def _does(board: chess.Board, move: chess.Move, after: chess.Board, names: Names, lost: bool) -> Why | None:
    """What the move does, if it is neither a threat nor the answer to one: the first thing a person would mention. `lost`:
    something could be taken after the first move, so it is worth a word when nothing can be taken now."""
    you, start, to = board.turn, move.from_square, move.to_square
    foe, kind, name = not you, board.piece_type_at(start), chess.piece_name(after.piece_type_at(to))
    before = None if board.is_check() else _passed(board)
    if after.is_check():
        if after.checkers() == chess.SquareSet.from_square(to) and not any(m.to_square == to for m in after.legal_moves):
            return ((f"It is check, and nothing can take your {name} there.", f"It gives check, and {names.foe} cannot take your {name}.", f"It gives check from a square where your {name} is safe.",
                     f"It is check, and {names.foe} has nothing that takes on {_name(to)}."), [], [["check"], ["no_retake", _name(to)]])
        return (f"It is check, so {names.foe} has to answer that first.", f"With a check, {names.foe} has to deal with your move first."), [], [["check"]]
    if board.is_capture(move):
        if not (taken := board.piece_type_at(to)):
            return None
        took = _piece(board, to, names)
        if not any(m.to_square == to for m in after.legal_moves):
            return (f"It takes {took}, and nobody can recapture.", f"It takes {took}, and nothing can take back."), [], [["no_retake", _name(to)], ["before", "legal", move.uci()]]
        if VALUE[taken] > VALUE[kind]:
            return (f"It takes {took}, which is worth more than your {chess.piece_name(kind)}.",), [], [["before", "lesser", _name(start), _name(to)], ["before", "legal", move.uci()]]
        if taken == kind != chess.PAWN:
            both = chess.piece_name(kind) + "s"
            return (f"If {names.foe} takes back, you have traded {both}.", f"It offers a trade of {both}."), [], [["before", "same_kind", _name(start), _name(to)], ["before", "legal", move.uci()]]
        return None
    if board.is_castling(move):
        return ("It takes your king out of the middle.", "It brings your king out of the middle and a rook into play."), [], [["before", "castles", move.uci()]]
    if before:
        for s in after.attacks(to) & after.occupied_co[you] & ~after.kings:
            if board.piece_at(s) == after.piece_at(s) and exchange(before, s, foe) > 0 >= exchange(after, s, foe):
                it = _piece(after, s, names)
                return (f"It protects {it}.", f"It gives {it} a protector."), [(to, s)], [["guards", _name(to), _name(s)]]
        if kind != chess.KING and exchange(before, start, foe) > 0 and not after.is_attacked_by(foe, to):
            return ((f"It gets your {name} away from {_name(start)}, where it was attacked.", f"Your {name} was attacked on {_name(start)}, and on {_name(to)} nothing attacks it."), [],
                    [["not_attacked", _name(to)], ["before", "attacked", _name(start)]])
    found = _brings(board, move, after, names)
    if not found:
        return None
    ways, proof = found
    if lost and nothing_free(after):  # what it does, and that nothing goes wrong this time
        ends = ("nothing of yours can simply be taken", "nothing of yours hangs", f"{names.foe} cannot win anything by taking")
        ways = tuple(f"{w} {_cap(end)}." if len(w.split()) > 9 or ". " in w else f"{w.removesuffix('.')}, and {end}." for w in ways for end in ends)
        proof = [*proof, ["nothing_free"]]
    return ways, [], proof


def _brings(board: chess.Board, move: chess.Move, after: chess.Board, names: Names) -> tuple[tuple[str, ...], list[list]] | None:
    """Something useful about a quiet move that can be counted on the board."""
    you, start, to = board.turn, move.from_square, move.to_square

    def reach(b: chess.Board, s: chess.Square) -> int:
        return len(b.attacks(s) & ~b.occupied_co[you])

    kind, name, home = board.piece_type_at(start), chess.piece_name(after.piece_type_at(to)), 0 if you else 7
    if kind in (chess.KNIGHT, chess.BISHOP) and chess.square_rank(start) == home != chess.square_rank(to) and chess.square_file(start) in ((1, 6) if kind == chess.KNIGHT else (2, 5)):
        return (f"It brings your {name} into the game.", f"It brings out your {name}.", f"It gets your {name} off its first square.", f"Your {name} joins the others with it."), [["before", "at_home", _name(start)]]
    if kind == chess.PAWN:
        for s in chess.SquareSet(after.occupied_co[you] & (after.bishops | after.rooks | after.queens)):
            if board.piece_at(s) == after.piece_at(s) and reach(board, s) == 0 < reach(after, s):
                it = _piece(after, s, names)
                return (f"It opens the way for {it}.", f"It lets {it} out."), [["before", "reaches", _name(s), 0], ["reaches", _name(s), reach(after, s)]]
        if to in (chess.D4, chess.E4, chess.D5, chess.E5):
            return ("It puts a pawn in the middle of the board.", "It takes a square in the middle with a pawn."), [["piece", _name(to), after.piece_at(to).symbol()]]
        return None
    if kind == chess.KING:
        return None
    if kind == chess.ROOK and chess.square_file(start) != chess.square_file(to) and not after.pawns & chess.BB_FILES[chess.square_file(to)]:
        return ("It puts your rook on a file without pawns.", f"It brings your rook to the {_name(to)[0]}-file, where no pawn is in its way."), [["no_pawns_on", _name(to)]]
    was, now = reach(board, start), reach(after, to)
    if now >= was + 3 and now >= 5:
        return ((f"It gives your {name} more room: {_many(now)} squares, and before it had {_many(was)}.", f"Your {name} can go to {_many(now)} squares from {_name(to)}. Before, it had {_many(was)}."),
                [["reaches", _name(to), now], ["before", "reaches", _name(start), was]])
    return None


def _many(n: int) -> str:
    return words.number(n) if n else "none"


def _pressure(after: chess.Board, to: chess.Square, names: Names) -> Why | None:
    """The piece that has just moved makes a threat: something could now be taken at a profit."""
    you, foe = not after.turn, after.turn
    hits = [s for s in after.attacks(to) & after.occupied_co[foe] if after.piece_type_at(s) != chess.KING and exchange(after, s, you) > 0]
    if not hits:
        return None
    s = max(hits, key=lambda s: exchange(after, s, you))
    own, guards, it = after.attackers(you, s), after.attackers(foe, s), _piece(after, s, names)
    look, arrows = ["attacks", _name(to), _name(s)], [(a, s) for a in own]
    if not guards:
        return (f"It attacks {it}, which nothing protects.",), [(to, s)], [look, ["no_guard", _name(s)]]
    if VALUE[after.piece_type_at(to)] < VALUE[after.piece_type_at(s)]:
        return (f"It attacks {it}, which is worth more.",), [(to, s)], [look, ["lesser", _name(to), _name(s)]]
    if len(own) == 2 and len(guards) == 1:
        other, guard = next(a for a in own if a != to), _piece(after, next(iter(guards)), names)
        if foe != names.you:
            guard = guard.replace(names.owner(foe), names.his, 1)  # the name has just been said
        return (f"It attacks {it} together with {_piece(after, other, names)}, and only {guard} protects it.",), arrows, [look, ["attacks", _name(other), _name(s)], ["outnumbered", _name(s)]]
    if len(own) > len(guards):
        return (f"It attacks {it}, and that is one attacker more than it has protectors." if len(own) == len(guards) + 1 else f"It attacks {it}, and too little protects it.",), arrows, [look, ["outnumbered", _name(s)]]
    return None


def no_way_out(board: chess.Board, names: Names) -> str:
    """Why it is mate: every square next to the king, and what is wrong with it."""
    side = board.turn
    king, whose = board.king(side), "Your" if side == names.you else f"{names.foe}'s"
    bare = board.copy(stack=False)
    bare.remove_piece_at(king)  # a king cannot hide behind itself
    own, by = [], {}
    for s in chess.SquareSet(chess.BB_KING_ATTACKS[king]):
        if board.color_at(s) == side:
            own.append(chess.square_name(s))
        else:
            guard = min(bare.attackers(not side, s), key=lambda a: VALUE[bare.piece_type_at(a)] or 99)
            by.setdefault(guard, []).append(chess.square_name(s))
    other = "your" if side != names.you else f"{names.foe}'s"
    out = [f"{other} {chess.piece_name(board.piece_type_at(a))} on {chess.square_name(a)} covers {words.join(squares)}" for a, squares in by.items()]
    if own:
        out.append(f"{'your' if side == names.you else names.his} own {'piece stands' if len(own) == 1 else 'pieces stand'} on {words.join(own)}")
    check = words.join([f"the {chess.piece_name(board.piece_type_at(a))} on {chess.square_name(a)}" for a in board.checkers()])
    return f"{whose} king on {chess.square_name(king)} is in check from {check}. Where could it go? {_cap('; '.join(out))}. And nothing can take what gives check or step in between."


def point(board: chess.Board, move: chess.Move, names: Names) -> Fact | None:
    """The student's move and the threat it makes, if it makes one."""
    after = _after(board, move)
    found = None if after.is_game_over() else _pressure(after, move.to_square, names)
    if not found:
        return None
    (why, *_), arrows, proof = found
    return Fact("point", "line", f"{_cap(_says(board, move, names))}. {why}", 4, after.fen(), arrows=tuple(arrows), tone="you", data={"move": move.uci(), "before": board.fen(), "proof": proof})


def why_it_holds(v: Verdict, move: chess.Move, names: Names) -> Fact | None:
    """What the student's second move does about the blow, or what it does at all. It stands on the board already, so it is
    not read out again: "That protects your knight on e5." """
    after = _after(v.board, move)
    if after.is_game_over():
        return None
    story = Story(v.board, v.best[0], v.idea, names) if v.kind == "missed" else Story(_after(v.board, v.move), v.reply, v.idea, names) if v.reply.moves else None
    ways, arrows, proof = _reason(v, names, story, after, move)
    if not ways:
        return None
    if proof[0][0] == "nothing_free":
        ways = _still(hints.CALM_NOW, after, names)
    ways = tuple(re.sub(r"^It ", "That ", t) for t in ways)
    return Fact("holds", "line", hints.pick(list(ways), after.fen())[0], 4, after.fen(), arrows=tuple(arrows), tone="good", data={"move": move.uci(), "before": v.board.fen(), "ways": ways, "proof": proof})


def taken_back(v: Verdict, back: chess.Move, line: Line, names: Names, pick=lambda ways: ways[0]) -> Fact | None:
    """"And then I take back." So they can, and what comes of it: what the other side takes next, or who has more when it is
    over. `line`: the best play for the other side after it. None for an even trade with nothing behind it. `pick` chooses the wording."""
    taken = _after(_after(v.board, v.move), v.reply.moves[0])
    after, piece = _after(taken, back), chess.piece_name(taken.piece_type_at(back.from_square))
    move, idea = line.moves[0] if line.moves else None, find_idea(after, line)
    why, arrows, rings, proof = _why(Story(after, line, idea, names), 0) if move and idea.gain >= 1 else ("", [], [], [])
    takes = move and bool(after.piece_type_at(move.to_square))
    if move and idea.gain >= 1 and (takes or why or _after(after, move).is_checkmate()):
        then, end = _says(after, move, names), _after(after, move)
        text = pick((f"Your {piece} can take back, and then {then}.", f"You can take back with the {piece}, and then {then}.", f"If your {piece} takes back, {then}.", f"You take back with the {piece}, and {then}."))
        if takes and move.to_square == back.to_square and exchange(taken, back.to_square, names.you, back.from_square) < 0:  # it only makes it worse, and then nobody does it
            text = pick((f"You could take back with the {piece}, but then {then}. That costs you even more.", f"If your {piece} takes back, {then}, and that is worse.", f"Taking back with the {piece} makes it worse: {then}."))
        text = f"{text} {'' if takes else why}".strip()
        proof = [["before", "legal", back.uci()], *_end_proof(end), *([] if takes else proof)]
    else:
        lost, got, _, _ = _tally(v.board, after, names)
        if sum(VALUE[k] * n for k, n in lost.items()) <= sum(VALUE[k] * n for k, n in got.items()):
            return None
        text, end, move, proof = f"Your {piece} can take back. {_sum(after, lost, got, names)}", after, None, [["before", "legal", back.uci()]]
    return Fact("back", "line", text, 4, end.fen(), tuple(rings), tuple(arrows), "danger", {"move": back.uci(), "before": taken.fen(), "next": move.uci() if move else "", "proof": proof})


def _calm(after: chess.Board, names: Names) -> Why:
    """Nothing more specific to say: is everything protected after the better move?"""
    if not nothing_free(after):
        return (), [], []
    return _still(hints.CALM, after, names), [], [["nothing_free"], ["captures", sum(after.is_capture(m) for m in after.legal_moves)]]


def _still(pool: tuple[str, ...], after: chess.Board, names: Names) -> tuple[str, ...]:
    flags = {"some"} if any(after.is_capture(m) for m in after.legal_moves) else set()
    return tuple(hints.fill(t, {"foe": names.foe, "he": names.he}) for t in hints.usable(pool, flags))


def nothing_free(board: chess.Board) -> bool:
    """No capture of the side to move wins anything. Strict, because it is said without a "probably": something can always
    take back, nothing small takes something big, and no exchange ends well."""
    for m in board.legal_moves:
        if not board.is_capture(m):
            continue
        if board.is_en_passant(m) or VALUE[board.piece_type_at(m.from_square)] < VALUE[board.piece_type_at(m.to_square)]:
            return False
        if exchange(board, m.to_square, board.turn, first=m.from_square) > 0 or not any(r.to_square == m.to_square for r in _after(board, m).legal_moves):
            return False
    return True


# ---------------------------------------------------------------- a mistake


def _played(v: Verdict, names: Names) -> Fact:
    """What the student did, and nothing about what it was worth."""
    board, move = v.board, v.move
    after = _after(board, move)
    piece, a, b = chess.piece_name(board.piece_type_at(move.from_square)), _name(move.from_square), _name(move.to_square)
    end = ", mate" if after.is_checkmate() else ", check" if after.is_check() else ""
    if board.is_castling(move):
        text = f"You castled {'kingside' if board.is_kingside_castling(move) else 'queenside'}{end}."
    elif board.is_en_passant(move):
        text = f"You took a pawn en passant with your pawn from {a}{end}."
    elif board.is_capture(move):
        text = f"You took {words.piece_at(board, move.to_square, names)} with your {piece} from {a}{end}."
    else:
        text = f"You moved your {piece} from {a} to {b}{end}."
    if move.promotion:
        text = text.rstrip(".").removesuffix(end) + f" and got a {chess.piece_name(move.promotion)}{end}."
    return Fact("move", "move", text, 0, after.fen(), arrows=((move.from_square, move.to_square),), tone="you", data={
        "played": move.uci(), "from": board.fen(), "ask": _ask(hints.PLAYED_ASK, set(), {"foe": names.foe}, board.fen()), "proof": [["played", board.fen(), move.uci()]]})


def _time(ms: int, fen: str, names: Names) -> Fact:
    seconds = round(ms / 1000)
    if seconds < 1:
        text = "It took you less than a second."
    elif seconds < 90:
        text = f"It took you {seconds} second{'s' if seconds > 1 else ''}."
    else:
        minutes = round(seconds / 60)
        text = f"It took you about {words.number(minutes)} minute{'s' if minutes > 1 else ''}."
    return Fact("time", "time", text, 0, fen, tone="you", data={"ms": ms, "seconds": seconds, "ask": _ask(hints.PLAYED_ASK, set(), {"foe": names.foe}, fen)})


def _over(v: Verdict, names: Names) -> list[Fact]:
    """The move ended the game, and not the way the student wanted."""
    after = _after(v.board, v.move)
    fen, king = after.fen(), after.king(after.turn)
    ask = [f"What can {names.foe} play now?", f"Does {names.foe} have a legal move left?", "Who is to move, and which moves are there?", "What would you have to leave open so that the game goes on?"]
    if after.is_stalemate():
        texts = ("After this move the game is over, and nobody has won.", f"It is about {names.owner(after.turn)} king and the squares around it.",
                 f"{_cap(names.foe)} is not in check and has no legal move. That is a draw by stalemate.")
    else:
        texts = ("After this move the game is over, and nobody has won.", "It is about the pieces that are left.", "Nobody has enough pieces left to give mate, so it is a draw.")
    proof = [["stalemate"]] if after.is_stalemate() else [["dead_draw"]]
    return [Fact(id_, kind, text, level, fen, (king,) if level == 2 else (), data={"idea": "quiet", "ask": ask, "proof": proof})
            for level, (id_, kind, text) in enumerate(zip(("idea", "danger", "who"), ("idea", "danger", "piece"), texts, strict=True), 1)]


def mistake_facts(verdict: Verdict, names: Names, ms: int | None = None) -> list[Fact]:
    """The hint ladder for one mistake of the student, from harmless (0) to the whole answer (4)."""
    v = verdict
    after = _after(v.board, v.move)
    out = [_played(v, names)]
    if ms is not None:
        out.append(_time(ms, after.fen(), names))
    if v.kind == "missed":
        story = Story(v.board, v.best[0], v.idea, names, played=True)
    elif v.reply.moves:
        story = Story(after, v.reply, v.idea, names, played=True)
    else:
        return [*out, *_over(v, names), *_better(v, names, None)]
    plain = plans.reason(v, names) if v.idea.id == "quiet" else None
    if plain:
        out += _plain_hints(v, plain, story)
    elif v.idea.id == "quiet":
        out += _quiet_hints(v, names, story)
    else:
        out += _hints(story)
    if v.standing and v.reply.moves[0] in _passed(v.board).legal_moves:
        out.append(Fact("standing", "threat", "It was already possible before your move.", 1, after.fen(), data={
            "idea": v.standing.id, "ask": _ask(hints.STANDING_ASK, set(), {"foe": names.foe}, after.fen()), "proof": [["standing", v.board.fen(), v.reply.moves[0].uci()]]}))
    out += _steps(story, plain=plain)
    if v.idea.id != "quiet":
        out.append(_count(v.board, story))
        if v.kind == "allowed":
            out += _cause(v, names)
    return [*out, *_better(v, names, story, plain)]


def _cause(v: Verdict, names: Names) -> list[Fact]:
    """How it became possible (luft/board/cause.py). `data["ways"]`: all the ways to say it."""
    after, blow = _after(v.board, v.move), v.reply.moves[0]
    c = cause.cause(v.board, v.move, blow, v.idea.targets if v.idea.id != "loose" else ())
    if c is None or v.idea.ply and c.kind in ("before", "made", "paired"):  # that the first move of a longer line was possible before does not say that all of it was
        return []
    ways = [hints.fill(t, c.words | {"foe": names.foe}) for t in hints.usable(cause.SAYS[c.kind], {c.words["mover"]})]
    return [Fact("cause", "cause", hints.pick(ways, after.fen())[0], 4, after.fen(), data={"cause": c.kind, "words": c.words, "ways": ways, "before": v.board.fen(), "proof": c.proof})]


def threat_facts(passed: chess.Board, line: Line, idea: Idea, names: Names) -> list[Fact]:
    """What the opponent would do if it were their move, as a hint ladder. `passed`: the position with them to move."""
    story = Story(passed, line, idea, names)
    return [*_hints(story), *_steps(story)]


def _passed(board: chess.Board) -> chess.Board:
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    return passed


def _plain_hints(v: Verdict, plain: plans.Reason, story: Story) -> list[Fact]:
    """No tactic, but a plain reason: the first three steps come from luft/board/plans.py."""
    fen = _after(v.board, v.move).fen() if plain.here else v.board.fen()
    rings = ((), plain.rings, () if plain.id == "which_takes" else (story.moves[0].from_square,))
    asks = [_ask(plain.ask[i], set(), {}, fen) for i in range(3)]
    return [Fact(id_, kind, plain.says[i], i + 1, fen, rings[i], tone="idea", data={
                "idea": "quiet", "plain": plain.id, "gain": 0, "ask": [_shorter(q, plain.says[i]) for q in asks[i]], "whole": _on_its_own(asks[i], plain.says[i]) if i else [],
                "proof": [["worse", v.win_before, v.win_after], *plain.proof[i]]})
            for i, (id_, kind) in enumerate((("idea", "idea"), ("danger", "danger"), ("who", "piece")))]


def _quiet_hints(v: Verdict, names: Names, story: Story) -> list[Fact]:
    """No tactic to find. The question is where a piece would have stood better."""
    move, fen, before = v.best[0].moves[0], story.start.fen(), v.board.fen()
    w = story.words() | {"area": _area(move.to_square), "better_piece": words.piece_at(v.board, move.from_square, names)}
    flags, end = story.flags(), story.boards[-1]
    if abs(material(end, names.you) - material(story.start, names.you)) <= 1:
        flags.add("even")
    text = hints.pick(hints.usable(hints.IDEA["quiet"], flags), fen)[0]
    who = hints.fill(hints.pick(list(hints.WHO_QUIET), fen)[0], w)
    return [
        Fact("idea", "idea", text, 1, fen, data={
            "idea": "quiet", "gain": 0, "ask": _ask(hints.IDEA_ASK["quiet"], flags, w, fen),
            "proof": [["worse", v.win_before, v.win_after], *([["after", [m.uci() for m in story.moves], "even", fen]] if "even" in flags else [])]}),
        Fact("danger", "danger", hints.fill(hints.pick(list(hints.DANGER["quiet"]), fen)[0], w), 2, before, data={
            "idea": "quiet", "ask": _ask(hints.DANGER_ASK["quiet"], flags, w, fen), "whole": _ask(hints.ONE_BREATH["quiet"], flags, w, fen), "proof": [["legal", move.uci()], _in_area(move.to_square)]}),
        Fact("who", "piece", who, 3, before, (move.from_square,), data={
            "idea": "quiet", "ask": _ask(hints.WHO_QUIET_ASK, flags, w, fen, who), "whole": _ask(hints.WHO_QUIET_ASK, flags, w, fen), "proof": [_on(v.board, move.from_square), ["legal", move.uci()]]}),
    ]


# ---------------------------------------------------------------- any line, any position


def line_facts(board: chess.Board, line: Line, names: Names, since: chess.Board | None = None) -> list[Fact]:
    """A line told move by move, up to the point where it has been decided, with an honest count at the end.

    Pass the whole line: it is cut where its idea has paid off. A line in which nothing happens is cut after a few moves,
    and the count says so. `since`: count from this position. A move before the line may have taken something already.
    """
    if not line.moves:
        return []
    found = explanations(board, line)
    idea = found[0].idea if found else Idea("quiet", 0, line.moves[0].to_square)
    story = Story(board, line, idea, names)
    if not found:
        story.end = story._end(min(2, len(line.moves) - 1))
    facts = _steps(story, "line")
    return [*facts, _count(since or board, story)]


def _material(board: chess.Board, names: Names) -> tuple[str, list]:
    """Who has what the other one has not. Pieces, not points: a rook for a knight is not "two pawns ahead"."""
    you, foe = names.you, not names.you
    have = {c: Counter({k: chess.popcount(board.pieces_mask(k, c)) for k in _KINDS}) for c in chess.COLORS}
    mine, theirs = have[you] - have[foe], have[foe] - have[you]
    proof = ["extra", chess.COLOR_NAMES[you], *({chess.piece_name(k): n for k, n in c.items()} for c in (mine, theirs))]
    for a, b in ((chess.BISHOP, chess.KNIGHT), (chess.KNIGHT, chess.BISHOP)):  # "a bishop and three pawns for a knight" is three pawns
        if (n := min(mine[a], theirs[b])) and sum(mine.values()) + sum(theirs.values()) > 2 * n:
            mine, theirs = mine - Counter({a: n}), theirs - Counter({b: n})
    if mine and theirs:
        text = f"You have {_pieces(mine)} for {_pieces(theirs)}." if material(board, you) >= 0 else f"{_cap(names.foe)} has {_pieces(theirs)} for {_pieces(mine)}."
    elif mine or theirs:
        text = f"You are ahead by {_pieces(mine)}." if mine else f"{_cap(names.foe)} is ahead by {_pieces(theirs)}."
    else:
        text = "Both sides have the same material."
    return text, proof


def refused(board: chess.Board, a: chess.Square, b: chess.Square, names: Names) -> Fact | None:
    """Why a piece that moves that way may not go there: a pin, a check, a guarded square, a castling rule. None if it is
    simply no move. `data["because"]` is the reason alone, for the middle of a sentence."""
    piece = board.piece_at(a)
    if not piece or piece.color != board.turn or a == b:
        return None
    me, king, to, mine = board.turn, board.king(board.turn), _name(b), board.turn == names.you
    his, he = ("your", "you") if mine else (names.his, names.he)
    who, owner = f"{_cap(names.owner(me))} {chess.piece_name(piece.piece_type)}", names.owner(me)
    watched = lambda s, on: next(iter(chess.SquareSet(on.attackers_mask(not me, s))), None)  # noqa: E731
    lifted = board.copy(stack=False)
    lifted.remove_piece_at(king)
    text, because, squares, arrows = "", "", (b,), ()
    if piece.piece_type == chess.KING:
        rank = chess.square_rank(a)
        if a == chess.square(4, rank) and rank == (0 if me else 7) and chess.square_rank(b) == rank and abs(chess.square_file(b) - 4) == 2:
            short = chess.square_file(b) == 6
            way = [chess.square(f, rank) for f in ((5, 6) if short else (3, 2))]
            between = [chess.square(f, rank) for f in ((5, 6) if short else (1, 2, 3))]
            if board.is_check():
                because = "nobody may castle out of a check"
                text = "You may not castle out of a check."
            elif not (board.has_kingside_castling_rights(me) if short else board.has_queenside_castling_rights(me)):
                because = f"{his} king or that rook has moved before"
                text = f"{_cap(because)}, so {he} may not castle on that side any more."
            elif blocked := [s for s in between if board.piece_at(s)]:
                because, squares = f"something still stands between {his} king and that rook", tuple(blocked)
                text = f"{_cap(because)}."
            elif (s := next((s for s in way if watched(s, board) is not None), None)) is not None:
                spy = watched(s, board)
                because = f"{his} king would {'land on' if s == b else 'cross'} {_name(s)}, and {_piece(board, spy, names)} looks at that square"
                text, squares, arrows = f"{_cap(because)}. So no castling, for now.", (s,), ((spy, s),)
        elif b in board.attacks(a) and not (board.occupied_co[me] >> b) & 1 and (spy := watched(b, lifted)) is not None:
            because, arrows = f"{_piece(board, spy, names)} looks at that square", ((spy, b),)
            text = f"{who} may not go to {to}: {because}."
    else:
        move = chess.Move(a, b, chess.QUEEN if piece.piece_type == chess.PAWN and chess.square_rank(b) in (0, 7) else None)
        if move in board.pseudo_legal_moves and move not in board.legal_moves:
            if board.is_check():
                spy = next(iter(board.checkers()))
                because = "you are in check, and that does not stop it" if mine else f"{owner} king is in check, and that does not stop it"
                text = f"You are in check from {_piece(board, spy, names)}. That move does not stop it." if mine else f"{_cap(because)}."
                squares, arrows = (king,), ((spy, king),)
            else:
                after = board.copy(stack=False)
                after.push(move)
                spy = next(iter(after.attackers(not me, king)))
                because = f"it stands between {his} king and {_piece(board, spy, names)}"
                text, squares, arrows = f"{who} stands between {his} king and {_piece(board, spy, names)}. It may not leave that line.", (a,), ((spy, king),)
    return Fact("refused", "rule", text, 0, board.fen(), squares, arrows, "danger", {"from": chess.square_name(a), "to": chess.square_name(b), "because": because}) if text else None


def _keepers(board: chess.Board, square: chess.Square, side: chess.Color) -> list[chess.Square]:
    """Who protects this square, the cheapest first. `takers` leaves the king out while the square is attacked, but once one
    lonely piece has taken there, he takes back."""
    king, lonely = board.king(side), len(board.attackers(not side, square)) == 1
    return [*takers(board, square, side), *([king] if king is not None and lonely and square in board.attacks(king) else [])]


def safe_because(board: chess.Board, square: chess.Square, names: Names) -> Fact | None:
    """Why nothing can happen to the student's piece on this square: nobody looks at it, or enough of their own protects it."""
    piece = board.piece_at(square)
    if not piece or piece.color != names.you or piece.piece_type == chess.KING or exchange(board, square, not names.you) > 0:
        return None
    here, theirs = _piece(board, square, names), list(board.attackers(not names.you, square))
    own = _keepers(board, square, names.you)
    if not theirs:
        return Fact("safe", "square", f"Nothing of {names.foe}'s looks at {here}.", 1, board.fen(), (square,))
    if not own:
        return None
    more = f" once and {'twice' if len(own) == 2 else words.number(len(own)) + ' times'} protected" if len(theirs) == 1 and len(own) > 1 else ""
    text = f"{_cap(here)} is attacked{more}." if more else f"{_cap(here)} is attacked, but {_piece(board, own[0], names)} protects it."
    return Fact("safe", "square", text, 1, board.fen(), (square,), ((own[0], square),), "you")


def in_danger(board: chess.Board, square: chess.Square, names: Names) -> Fact | None:
    """What can happen to the student's piece on this square, when something can: who takes it, and that nothing protects it."""
    if exchange(board, square, not names.you) <= 0:
        return None
    a = next(takers(board, square, not names.you))
    bare = not board.attackers_mask(names.you, square)
    return Fact("danger", "danger", f"{_cap(_piece(board, a, names))} attacks {_piece(board, square, names)}{', and nothing protects it' if bare else ', and what protects it is not enough'}.", 3, board.fen(), (square,), ((a, square),), "danger")


def purpose(board: chess.Board, names: Names) -> Fact | None:
    """What the opponent's last move does, as far as a look at the board can tell: what it attacks, what it brings out."""
    if not board.move_stack or board.turn != names.you or board.is_check():
        return None
    move, before = board.peek(), board.copy()
    before.pop()
    kind = board.piece_type_at(move.to_square)
    who = f"{_cap(names.his)} {chess.piece_name(kind)} on {_name(move.to_square)}"
    if before.is_castling(move):
        return Fact("purpose", "move", f"{_cap(names.foe)} has castled. That is about {names.his} own king.", 1, board.fen(), tone="idea")
    hits = [s for s in board.attacks(move.to_square) if board.color_at(s) == names.you and board.piece_type_at(s) != chess.KING and s not in before.attacks(move.from_square)]
    if hits:
        s = max(hits, key=lambda s: (exchange(board, s, not names.you) > 0, VALUE[board.piece_type_at(s)]))
        own = _keepers(board, s, names.you) if exchange(board, s, not names.you) <= 0 else []
        safe = f", and {_piece(board, own[0], names)} protects it" if own else ""
        return Fact("purpose", "move", f"{who} attacks {_piece(board, s, names)} now{safe}.", 1, board.fen(), (s,), ((move.to_square, s),), "danger")
    home = chess.square_rank(move.from_square) == (7 if names.you else 0)
    if kind in (chess.KNIGHT, chess.BISHOP) and home and not before.is_capture(move):
        return Fact("purpose", "move", f"{who} has left its first square. That is all it does for now.", 1, board.fen(), tone="idea")
    return None


def victims(v: Verdict) -> list[list[str]]:
    """The student's pieces that this mistake is about, as [piece, square]. For the memory: it names them again weeks later."""
    if v.kind != "allowed" or v.idea.id in ("quiet", "mate", "backrank", "promotion") or not v.reply.moves:
        return []
    after = _after(v.board, v.move)
    story = Story(after, v.reply, v.idea, Names(v.board.turn))
    return [[chess.piece_name(k), _name(s)] for s in story.hit() if (k := after.piece_type_at(s)) and after.color_at(s) == v.board.turn]


def position_facts(board: chess.Board, names: Names) -> list[Fact]:
    """Simple true things about a position, most useful first: what hangs, what can be taken, checks, the kings, the count."""
    you, foe, fen = names.you, not names.you, board.fen()
    out: list[Fact] = []

    def add(id_: str, kind: str, text: str, reveals: int, squares=(), arrows=(), tone="idea", proof=()) -> None:
        out.append(Fact(id_, kind, text, reveals, fen, tuple(squares), tuple(arrows), tone, {"proof": [list(p) for p in proof]}))

    for side, tone in ((you, "danger"), (foe, "good")):
        for sq in chess.scan_forward(board.occupied_co[side] & ~board.kings & ~board.pawns):
            by = board.attackers(not side, sq)
            if by and not board.attackers_mask(side, sq):
                a = min(by, key=lambda s: VALUE[board.piece_type_at(s)])
                add(f"hangs-{_name(sq)}", "danger", f"{_cap(_piece(board, a, names))} attacks {_piece(board, sq, names)}, and nothing protects it.", 3, (sq,), ((a, sq),), tone,
                    ([["attacks", _name(a), _name(sq)], ["no_guard", _name(sq)]]))
    text, proof = _material(board, names)
    add("material", "count", text, 1, proof=[proof])
    if board.is_check():
        add("check", "danger", f"{_cap(names.owner(board.turn))} king is in check.", 1, (board.king(board.turn),), tone="danger", proof=[["check"]])
    theirs = board if board.turn == foe else None if board.is_check() else _passed(board)
    if theirs is not None:
        checks = [m for m in theirs.legal_moves if theirs.gives_check(m) and m.promotion in (None, chess.QUEEN)]
        if not any(theirs.gives_check(m) for m in theirs.legal_moves):
            add("no-checks", "danger", f"{_cap(names.foe)} cannot give check at the moment.", 1, proof=[["no_checks", chess.COLOR_NAMES[foe]]])
        elif checks:
            who = sorted({m.from_square for m in checks}, key=lambda s: VALUE[board.piece_type_at(s)])[:2]
            said = words.join((f"{names.his} {chess.piece_name(board.piece_type_at(s))} on {_name(s)}" for s in who), "or")
            add("checks", "danger", f"{_cap(names.foe)} could give check with {said}.", 3, who, proof=[["can_check", _name(s)] for s in who])
        if nothing_free(theirs):
            add("safe", "danger", f"{_cap(names.foe)} has nothing to take for free at the moment.", 1, tone="good", proof=[["nothing_free_for", chess.COLOR_NAMES[foe]]])
    for sq in chess.scan_forward(board.occupied_co[you] & ~board.kings & ~board.pawns):
        if not board.attackers_mask(you, sq) and not board.attackers_mask(foe, sq):
            add(f"alone-{_name(sq)}", "danger", f"{_cap(_piece(board, sq, names))} has no protector, but nothing attacks it either.", 2, (sq,), proof=[["no_guard", _name(sq)], ["not_attacked", _name(sq)]])
    steps = king_steps(board, you)
    king = _name(board.king(you))
    if not steps:
        add("king", "king", f"Your king on {king} has no square it could go to.", 2, (board.king(you),), proof=[["king_steps", chess.COLOR_NAMES[you], 0]])
    else:
        n = "one square" if len(steps) == 1 else f"{words.number(len(steps))} squares"
        add("king", "king", f"Your king on {king} has {n} it could go to.", 2, (board.king(you),), proof=[["king_steps", chess.COLOR_NAMES[you], len(steps)]])
    return out
