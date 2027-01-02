"""Why a move without a tactic was still the weaker one.

A good part of all mistakes loses nothing at once: a piece gets chased, half the army is still at home, a trade was there and
nobody took it. This module looks for the plain reason. Each one is something you can see on the board or in the engine's
line, and it says no more than that. When there is none, `reason` returns None and the tutor claims less.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import NamedTuple

import chess

from luft.board import words
from luft.board.model import VALUE, Names, Verdict
from luft.board.motifs import exchange, material

_HOME = {c: tuple((s, chess.Board().piece_type_at(s)) for s in chess.SquareSet(chess.BB_RANKS[0 if c else 7] & (chess.Board().knights | chess.Board().bishops))) for c in chess.COLORS}
OPENING = 18  # moves; later than that nobody speaks of pieces that are still at home
LEAD = 2  # pawns ahead or behind before a trade is a question of its own
FEW = 13  # what one side may have besides pawns, so that the king can walk about


@dataclass(frozen=True)
class Reason:
    """The three steps of the hint ladder and the sentence that goes with the answer. Proofs are claims as in facts.py."""

    id: str
    weight: float
    says: tuple[str, str, str]
    ask: tuple[tuple[str, ...], tuple[str, ...], tuple[str, ...]]
    why: str = ""  # said with the opponent's answer
    better: str = ""  # said with the better move
    rings: tuple[chess.Square, ...] = ()
    arrows: tuple[tuple[chess.Square, chess.Square], ...] = ()
    here: bool = True  # the three steps are about the position after the move, otherwise about the one before it
    proof: tuple[list, list, list] = ([], [], [])
    why_proof: list = field(default_factory=list)
    better_proof: list = field(default_factory=list)


def at_home(board: chess.Board, side: chess.Color) -> list[chess.Square]:
    """Knights and bishops that stand where they started."""
    return [s for s, kind in _HOME[side] if board.piece_type_at(s) == kind and board.color_at(s) == side]


def is_passed(board: chess.Board, square: chess.Square) -> bool:
    """No pawn of the other side stands in front of this one, or could take it on its way."""
    side = board.color_at(square)
    file, rank = chess.square_file(square), chess.square_rank(square)
    return not any(abs(chess.square_file(p) - file) <= 1 and (chess.square_rank(p) > rank if side else chess.square_rank(p) < rank) for p in board.pieces(chess.PAWN, not side))


def out_of_reach(board: chess.Board, square: chess.Square) -> bool:
    """No pawn of the other side can ever attack the piece that stands here."""
    foe = not board.color_at(square)
    file, rank = chess.square_file(square), chess.square_rank(square)
    return not any(abs(chess.square_file(p) - file) == 1 and (chess.square_rank(p) < rank if foe else chess.square_rank(p) > rank) for p in board.pieces(chess.PAWN, foe))


class Step(NamedTuple):
    """One rung of the ladder: what she says, the questions that can go with it, and what it rests on."""

    says: str
    asks: tuple[str, ...]
    proof: list


def _army(board: chess.Board, side: chess.Color) -> int:
    """What a side has besides its king and pawns."""
    return sum(VALUE[k] * len(board.pieces(k, side)) for k in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN))


def _middle(square: chess.Square) -> int:
    """Steps to the nearest of the four squares in the middle."""
    return min(chess.square_distance(square, c) for c in (chess.D4, chess.E4, chess.D5, chess.E5))


class _Look:
    """The mistake from every side a reason may need."""

    def __init__(self, v: Verdict, names: Names):
        self.v, self.names, self.you, self.foe = v, names, v.board.turn, not v.board.turn
        self.before = v.board.copy(stack=False)
        self.after = self._play(self.before, v.move)
        self.line = v.reply.moves
        self.blow = self.line[0]
        self.then = self._play(self.after, self.blow)
        self.best = v.best[0].moves
        self.better = self._play(self.before, self.best[0])

    @staticmethod
    def _play(board: chess.Board, *moves: chess.Move) -> chess.Board:
        board = board.copy(stack=False)
        for m in moves:
            board.push(m)
        return board

    def mine(self, board: chess.Board, square: chess.Square) -> str:
        """'your knight on b1', but only 'your king'."""
        return f"{self.names.owner(self.you)} king" if board.piece_type_at(square) == chess.KING else words.piece_at(board, square, self.names)

    @property
    def aims(self) -> list[chess.Square]:
        """What their own move attacks, and what would have to do something about it. A capture has its point in itself."""
        to, b = self.v.move.to_square, self.after
        if self.before.is_capture(self.v.move):
            return []
        return [s for s in b.attacks(to) & b.occupied_co[self.foe] if b.piece_type_at(s) != chess.KING and (VALUE[b.piece_type_at(s)] > VALUE[b.piece_type_at(to)] or not b.attackers(self.foe, s))]

    @property
    def doer(self) -> str:
        return words.piece_at(self.after, self.blow.from_square, self.names)

    @property
    def starts(self) -> tuple[str, list]:
        """Step 3 for a reason that lies in the opponent's answer."""
        return f"It starts with {self.doer}.", [_on(self.after, self.blow.from_square), ["legal", self.blow.uci()]]

    @property
    def was(self) -> tuple[str, list]:
        """Step 3 for a reason that lies in the better move."""
        move = self.best[0]
        return f"It was a move with {self.mine(self.before, move.from_square)}.", [_on(self.before, move.from_square), ["legal", move.uci()]]

    def ask_doer(self) -> tuple[str, ...]:
        it = self.doer
        return (f"Go through the squares {it} can reach in one move. From which one does it bother you most?", f"Where can {it} go, and what would it attack from there?")

    def ask_mine(self) -> tuple[str, ...]:
        it, foe = self.mine(self.before, self.best[0].from_square), self.names.foe
        return (f"Go through the squares {it} can reach. What would it attack or protect from each of them?", f"Where could {it} go, and what would {foe} have to do about it?")


def _on(board: chess.Board, square: chess.Square) -> list:
    return ["piece", chess.square_name(square), board.piece_at(square).symbol()]


def _area(square: chess.Square) -> str:
    file = chess.square_file(square)
    return "on the queenside" if file < 3 else "in the centre" if file < 5 else "on the kingside"


# ---------------------------------------------------------------- reasons in the opponent's answer


def _chased(look: _Look) -> Iterator[Reason]:
    """The answer attacks a piece that then has to move: they get something done, and the student runs."""
    b, to, n = look.then, look.blow.to_square, look.names
    if b.is_check():
        return
    was = _turned(look.after, look.foe)
    for s in {m.from_square for m in look.line[1:4:2]}:  # what the student moves in their next two turns
        kind = b.piece_type_at(s)
        if kind in (None, chess.PAWN, chess.KING) or b.color_at(s) != look.you or exchange(b, s, look.foe) <= 0 or exchange(was, s, look.foe) > 0:
            continue
        fresh = [a for a in b.attackers(look.foe, s) if a == to or a not in look.after.attackers(look.foe, s)]
        by = next((a for a in fresh if VALUE[b.piece_type_at(a)] < VALUE[kind] or not b.attackers(look.you, s)), None)
        if by is None:
            continue
        it, name, at = look.mine(b, s), chess.square_name(s), chess.square_name(by)
        brings = look.blow.from_square in [x for x, _ in _HOME[look.foe]]
        who, who_proof = look.starts
        yield Reason(
            "chased", 1.2 if brings or kind == chess.QUEEN else 1.0,
            (f"After this move {n.foe} can attack one of your pieces, and you have to spend a move on it.", f"It is about {it}.", who),
            (("Which of your pieces stands where something smaller could attack it?", "Which of your pieces would have to run if it were attacked?", f"What could {n.foe} attack with the next move?",
              f"Which move would help {n.foe} and bother you at the same time?", "Which of your pieces stands far in front?"),
             (f"What could attack {it}, and from where?", f"Who could come out and attack {it} at the same time?", f"Where would {it} go if it were attacked?", f"Is {it} well placed?"),
             look.ask_doer()),
            why=(f"It attacks {it}" if by == to else f"It opens the line from {words.piece_at(b, by, n)} to {it}") + ", so you have to spend a move on it" + (f", and {n.foe} has brought out a piece at the same time." if brings else "."),
            rings=(s,), arrows=((by, s),),
            proof=([["after", [look.blow.uci()], "attacks", at, name]], [_on(look.after, s)], who_proof),
            why_proof=[["attacks", at, name], ["lesser", at, name] if VALUE[b.piece_type_at(by)] < VALUE[kind] else ["no_guard", name]])


def _mate_threat(look: _Look) -> Iterator[Reason]:
    """The answer threatens mate at once. It can be stopped, but it has to be stopped."""
    if look.then.is_check():
        return
    mate = _mate_in_one(_turned(look.then, look.foe))
    if mate is None or _mate_in_one(_turned(look.after, look.foe)):
        return
    n, king, on = look.names, look.after.king(look.you), chess.square_name(mate.to_square)
    who, who_proof = look.starts
    yield Reason(
        "mate_threat", 1.4, (f"After this move {n.foe} can threaten mate, and you have to spend your next move on stopping it.", "It is about your king.", who),
        ((f"What would {n.foe} play with two moves in a row?", "What is the worst thing that could be threatened next?", "Which part of your camp is thinly guarded?", "How safe is your king where it stands?"),
         ("Which squares next to your king does only the king itself protect?", f"Which of {n.owner(look.foe)} pieces look towards your king?", "Who could help your king if it got serious?", "Which line towards your king is open?"), look.ask_doer()),
        why=f"It threatens mate on {on}.", rings=(king,),
        proof=([["after", [look.blow.uci()], "could_mate", mate.uci()]], [_on(look.after, king)], who_proof), why_proof=[["could_mate", mate.uci()]])


def _mate_in_one(board: chess.Board) -> chess.Move | None:
    for m in board.legal_moves:
        board.push(m)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            return m
    return None


def _only_king(board: chess.Board) -> bool:
    """Nothing can be put in between and nothing can take the piece that gives check: the king has to move itself."""
    return all(board.piece_type_at(m.from_square) == chess.KING for m in board.legal_moves)


def _king_moves(look: _Look) -> Iterator[Reason]:
    """A check that takes castling away, or one check after another."""
    if not look.then.is_check() or len(look.line) < 2:
        return
    n, king = look.names, look.after.king(look.you)
    who, who_proof = look.starts
    steps = look.then.piece_type_at(look.line[1].from_square) == chess.KING
    ask = ((f"Which checks does {n.foe} have?", "How safe is your king where it stands?", f"What would {n.foe} play with two moves in a row?", "Where would your king go after a check?"),
           ("Which lines lead to your king?", f"Which of {n.owner(look.foe)} pieces can get at your king?", "If there is a check, what could you put in between, and would it hold?", "If there is a check, where does your king go?"), look.ask_doer())
    about = ("It is about your king.", [_on(look.after, king)])
    if steps and look.after.has_castling_rights(look.you):
        forced, side = _only_king(look.then), chess.COLOR_NAMES[look.you]
        yield Reason("cannot_castle", 1.2, ("After this move there is a check that can cost you castling.", about[0], who), ask,
                     why="Your king has to move, and after that it cannot castle any more." if forced else "The best answer is a step with your king, and after that it cannot castle any more.", rings=(king,),
                     proof=([["castling", side], ["after", [look.blow.uci()], "steps_cost", look.line[1].uci()]], about[1], who_proof),
                     why_proof=[["check"], ["only_king"] if forced else ["king_step", look.line[1].uci()], ["steps_cost", look.line[1].uci()]])
    board, checks, told = look.after, 0, []
    for ply, m in enumerate(look.line[:6]):
        board = look._play(board, m)
        told.append(m.uci())
        checks += ply % 2 == 0 and board.is_check()
    if checks >= 2:
        yield Reason("hunted", 1.1, ("After this move your king gets one check after another, and you have no time for anything else.", about[0], who), ask, why="And it will not be the last check.", rings=(king,),
                     proof=([["checks", told, checks]], about[1], who_proof), why_proof=[["check"]])


def _strong_square(look: _Look) -> Iterator[Reason]:
    """A knight that settles on the student's side of the board, where no pawn can ever chase it."""
    to, n = look.blow.to_square, look.names
    rank = chess.square_rank(to) if look.foe else 7 - chess.square_rank(to)
    if look.then.piece_type_at(to) != chess.KNIGHT or not 3 < rank < 6 or not out_of_reach(look.then, to) or not 1 <= chess.square_file(to) <= 6:
        return
    if look.then.is_attacked_by(look.you, to) and exchange(look.then, to, look.you) >= 0:
        return
    who, who_proof = look.starts
    area = _area(to)
    yield Reason(
        "strong_square", 0.9, (f"After this move {n.foe} can put a piece on a square on your side of the board where no pawn of yours can chase it away.", f"It is a square {area}.", who),
        (("Which squares on your side of the board can none of your pawns guard?", f"Where would {n.foe} like to put a piece and leave it there?", "Which square did your pawns leave behind?", f"Which of {n.owner(look.foe)} pieces is looking for a better place?"),
         (f"Which squares {area} can your pawns not guard any more?", f"Who could settle {area}, and who could chase it away?", "Which of your pieces keeps an eye on that part of the board?", f"What would you put {area}, if it were your turn there?"),
         look.ask_doer()),
        why="None of your pawns can chase it away from there.", rings=(to,),
        proof=([["after", [look.blow.uci()], "out_of_reach", chess.square_name(to)]], [["area", chess.square_name(to), area.split()[-1]]], who_proof), why_proof=[["out_of_reach", chess.square_name(to)]])


def _free_road_foe(look: _Look) -> Iterator[Reason]:
    """The opponent sets a passed pawn in motion."""
    m, n = look.blow, look.names
    if look.after.piece_type_at(m.from_square) != chess.PAWN or m.promotion or not is_passed(look.then, m.to_square):
        return
    left = 7 - chess.square_rank(m.to_square) if look.foe else chess.square_rank(m.to_square)
    if left > 4:
        return
    who, who_proof = look.starts
    yield Reason(
        "their_free_pawn", 0.9, (f"{n.foe} can push a pawn that your pawns can no longer stop.", f"It is about {look.doer}.", who),
        (("Where is the road to the last row open?", "Who has the shortest way to the last row?", "What could still be done to hold it up?", "Which of your pieces is close enough to stop it?"),
         (f"What stands in front of {look.doer}?", f"How many steps does {look.doer} need?", "Which of your pieces can get in front of it, and how fast?", "Can your king still catch it?"), look.ask_doer()),
        why=f"None of your pawns can stop it, and it has {words.number(left)} step{'s' if left > 1 else ''} to go.",
        proof=([["after", [m.uci()], "passed", chess.square_name(m.to_square)]], [_on(look.after, m.from_square)], who_proof), why_proof=[["passed", chess.square_name(m.to_square)], ["steps", chess.square_name(m.to_square), left]])


def _emptier(look: _Look) -> Iterator[Reason]:
    """An even trade by the side that has less."""
    m, n, behind = look.v.move, look.names, -material(look.before, look.you)
    prey = look.before.piece_type_at(m.to_square)
    if behind < LEAD or prey in (None, chess.PAWN) or look.blow.to_square != m.to_square or VALUE[prey] != VALUE[look.before.piece_type_at(m.from_square)]:
        return
    was, was_proof = look.was
    swap = _swap(look.before, m)
    yield Reason(
        "traded_behind", 1.1, (f"{n.foe} has more on the board than you. Then every even trade helps {n.him}: with fewer pieces left, the extra one counts more.", f"It is about the trade: {swap}.", was),
        (("Who is happier when pieces come off the board: the one with more, or the one with less?", "What are your chances made of when you are behind?", "What did the trade do for you?", f"What would {n.foe} have thought of that trade?"),
         ("Which of the two pieces was doing more?", "Who of you needs the pieces more?", "What could your piece still have done?", f"What does {n.foe} have to fear now?"), look.ask_mine()),
        why="Each side has lost the same, and the one who had more is happier with that.",
        proof=([["behind_by", chess.COLOR_NAMES[look.you], behind]], [["legal", m.uci()]], was_proof), why_proof=[["even_since", look.before.fen()]], here=False)


# ---------------------------------------------------------------- reasons in the better move


def _swap(board: chess.Board, move: chess.Move) -> str:
    a, b = (chess.piece_name(board.piece_type_at(s)) for s in (move.from_square, move.to_square))
    return f"{a}s" if a == b else f"a {a} for a {b}"


def _simplify(look: _Look) -> Iterator[Reason]:
    """The student was ahead, and there was an even trade."""
    m, n, ahead = look.best[0], look.names, material(look.before, look.you)
    prey = look.before.piece_type_at(m.to_square)
    if ahead < LEAD or prey in (None, chess.PAWN) or len(look.best) < 2 or look.best[1].to_square != m.to_square or VALUE[prey] != VALUE[look.before.piece_type_at(m.from_square)]:
        return
    was, was_proof = look.was
    played = look.v.move
    if look.before.piece_type_at(played.to_square) and VALUE[look.before.piece_type_at(played.to_square)] == VALUE[look.before.piece_type_at(played.from_square)]:
        return  # they did trade, only not these two
    swap = _swap(look.before, m)
    yield Reason(
        "trade_when_ahead", 1.3, ("You have more on the board than " + n.foe + ". Then even trades help you: with fewer pieces left, your extra one counts more.", f"It is about a trade {_area(m.to_square)}.", was),
        (("Who is happier when pieces come off the board: the one with more, or the one with less?", "What do you want to do with a lead?", f"Which of your pieces could you swap for one of {n.owner(look.foe)} of the same kind?", "What would this look like with half of the pieces gone?"),
         ("Which trades were there?", "Which of your pieces could take something of its own size?", f"Which of {n.owner(look.foe)} pieces would you like to see gone?", "What is left if you take and get taken back?"), look.ask_mine()),
        better=f"It trades {swap}, and with more on the board than {n.foe} you want fewer pieces to be left.",
        proof=([["behind_by", chess.COLOR_NAMES[look.foe], ahead]], [["area", chess.square_name(m.to_square), _area(m.to_square).split()[-1]]], was_proof),
        better_proof=[["before", "behind_by", chess.COLOR_NAMES[look.foe], ahead]], here=False)


def _queens_off(look: _Look) -> Iterator[Reason]:
    """The student's king stands in the open, and the queens could have come off."""
    m, n, king = look.best[0], look.names, look.before.king(look.you)
    home = chess.square_file(king) in (2, 3, 4, 5) or 0 < chess.square_rank(king) < 7
    if not home or look.before.has_castling_rights(look.you) or look.before.piece_type_at(m.from_square) != chess.QUEEN or look.before.piece_type_at(m.to_square) != chess.QUEEN or len(look.best) < 2 or look.best[1].to_square != m.to_square:
        return
    was, was_proof = look.was
    yield Reason(
        "queens_off", 1.2, ("Your king stands in the open while the big pieces are still on the board. The right trade makes it safer.", f"It is about your king on {chess.square_name(king)}, and about a trade that makes it safer.", was),
        (("How safe is your king where it stands?", f"Which of {n.owner(look.foe)} pieces does your king fear most?", "What would have to disappear from the board for your king to sleep well?", "Who is happier here when pieces come off the board?"),
         ("Which piece gives most of the checks?", "What could you swap?", "Which trade would your king like?", f"What is left of the danger if {n.foe} has no big pieces to attack with?"), look.ask_mine()),
        better="It trades queens, and without them your king has much less to fear.", rings=(king,),
        proof=([["cannot_castle", chess.COLOR_NAMES[look.you]]], [_on(look.before, king)], was_proof), better_proof=[["before", "cannot_castle", chess.COLOR_NAMES[look.you]], ["before", "piece", chess.square_name(m.to_square), look.before.piece_at(m.to_square).symbol()]], here=False)


def _busy(look: _Look) -> Iterator[Reason]:
    """The better move is a check that costs them castling, or attacks something that has to run."""
    m, n, b = look.best[0], look.names, look.better
    if len(look.best) < 2 or b.is_game_over():
        return
    was, was_proof = look.was
    ask = (("Which checks and which attacks did you have before you moved?", f"Which of your moves would {n.foe} have had to answer?", f"What could you have done that {n.foe} cannot just ignore?", f"Which of {n.owner(look.foe)} pieces stands badly?"),)
    if b.is_check() and look.before.has_castling_rights(look.foe) and b.piece_type_at(look.best[1].from_square) == chess.KING:
        king, whose, forced = b.king(look.foe), n.owner(look.foe), _only_king(b)
        yield Reason("their_king", 1.1, (f"You had a check that could cost {n.foe} the right to castle.", f"It is about {whose} king.", was),
                     (("Which checks did you have before you moved?", f"Go through your checks one by one. What does {n.foe} do against each of them?", f"How safe is {whose} king where it stands?", f"Which way to {whose} king was open?"),
                      (f"What can {n.foe} do after a check?", f"If you give check, can {n.foe} put something in between, and at what price?", f"Where could {whose} king go after a check?", "Which of your pieces can give check in one move?"), look.ask_mine()),
                     better=f"{whose[:1].upper()}{whose[1:]} king has to move, and after that it cannot castle any more." if forced else f"The best answer is a step with {whose} king, and after that it cannot castle any more.", rings=(king,),
                     proof=([["after", [m.uci()], "check"]], [_on(look.before, king)], was_proof),
                     better_proof=[["check"], ["only_king"] if forced else ["king_step", look.best[1].uci()], ["steps_cost", look.best[1].uci()]], here=False)
        return
    already = _turned(look.before, look.you)
    hits = [s for s in b.attacks(m.to_square) & b.occupied_co[look.foe] if b.piece_type_at(s) not in (chess.KING, chess.PAWN) and exchange(b, s, look.you) > 0 and exchange(already, s, look.you) <= 0
            and (VALUE[b.piece_type_at(m.to_square)] < VALUE[b.piece_type_at(s)] or not b.attackers(look.foe, s))]
    if hits and look.best[1].from_square in hits:
        s = look.best[1].from_square
        it, brings = words.piece_at(b, s, n), m.from_square in at_home(look.before, look.you)
        hit = ["attacks", chess.square_name(m.to_square), chess.square_name(s)]
        one = Step(f"You had a move that attacks one of {n.owner(look.foe)} pieces, so that {n.foe} has to spend a move on it.", *ask, [["after", [m.uci()], *hit]])
        two = Step(f"It is about {it}.", (f"What could attack {it}?", f"What does {it} do there, and who looks after it?", f"Where could {it} go if you attacked it?", f"Which of your pieces is smaller than {it} and close by?"), [_on(look.before, s)])
        if look.aims:
            one, two = _from_their_aim(look, s, two)
        yield Reason("their_piece", 1.15 if brings else 1.0, (one.says, two.says, was), (one.asks, two.asks, look.ask_mine()),
                     better=f"It attacks {it}, and {n.foe} has to spend a move on that" + (", while you have brought out a piece." if brings else "."), rings=(s,), arrows=((m.to_square, s),),
                     proof=(one.proof, two.proof, was_proof), better_proof=[hit, *([["before", "at_home", chess.square_name(m.from_square)]] if brings else [])], here=False)


def _from_their_aim(look: _Look, s: chess.Square, two: Step) -> tuple[Step, Step]:
    """Their move was an attack as well, so "which move would he have had to answer?" is no question for them. The first two
    steps start from what they went for. `s` is what the better move attacks, `two` the second step as it would be otherwise."""
    m, n, b, to = look.best[0], look.names, look.after, look.v.move.to_square
    t = m.to_square if m.to_square in look.aims else s if s in look.aims else max(look.aims, key=lambda x: VALUE[b.piece_type_at(x)])
    whose, kind = n.owner(look.foe), chess.piece_name(b.piece_type_at(t))
    that = "a pawn" if kind == "pawn" else f"{whose} {kind}"
    proof = [["after", [look.v.move.uci()], "attacks", chess.square_name(to), chess.square_name(t)]]
    if t == m.to_square:  # it could have been taken
        return Step("Your move only gets ready to take something. You could have taken it at once.", ("Go through your captures one by one, as they were before you moved. Which of them wins something?", "Look at your captures first. Which ones were there?"), [*proof, ["legal", m.uci()]]), two
    if t == s:
        return (Step(f"Attacking {that} was a good aim. Another of your pieces does it better.", (f"Your move attacks {that}. What else of yours could have attacked it?", f"You went for {that}. Which of your other pieces could do that?",
                                                                                             f"There is another way to attack {that}. Which one?", f"Who else of yours could go for {that}?"), proof), _way_there(look, s, words.piece_at(b, s, n)))
    return Step(f"Your move attacks {that}. An attack on something else was better.", (f"Your move attacks {that}. What else could you have attacked?", f"You went for {that}. What else of {whose} could you have gone for?",
                                                                          f"What else was there to attack, besides {that}?", f"Say {n.foe} deals with that attack. Which other one did you have?"), proof), two


def _way_there(look: _Look, s: chess.Square, it: str) -> Step:
    """How the better move gets at the piece they had gone for themselves: along which line, or with what kind of piece."""
    m, b = look.best[0], look.better
    to, kind = m.to_square, b.piece_type_at(m.to_square)
    at = chess.square_name(to), chess.square_name(s)
    proof = [["after", [m.uci()], "attacks", *at]]
    if kind in (chess.KNIGHT, chess.PAWN, chess.KING):
        name = chess.piece_name(kind)
        return Step(f"A {name} can do it.", (f"Which {name} could get at {it}?", f"From which squares does a {name} attack {it}?", f"Where would a {name} have to stand to attack {it}?", f"Go through your moves with a {name}. Which of them touches {it}?"),
                    [*proof, ["after", [m.uci()], "piece", at[0], b.piece_at(to).symbol()]])
    if chess.square_file(to) != chess.square_file(s) and chess.square_rank(to) != chess.square_rank(s):
        return Step(f"There was a way to get at {it} along a diagonal.", ("Which of your pieces moves along diagonals, and where would it have to go?", f"Which diagonals lead to {it}?", f"Look along the diagonals, away from {it}. Which square there could you use?", f"From which corner of the board is {it} easy to reach?"), [*proof, ["same_diagonal", *at]])
    along, same = (f"the {chess.FILE_NAMES[chess.square_file(s)]}-file", "same_file") if chess.square_file(to) == chess.square_file(s) else ("the row it stands on", "same_rank")
    return Step(f"There was a way to get at {it} along {along}.", (f"Which of your pieces could use {along}?", f"Which of your pieces could get to {along} in one move?", f"Look along {along}, away from {it}. Which square there could you use?", f"What stands between {it} and the ends of {along}?"), [*proof, [same, *at]])


def _which_takes(look: _Look) -> Iterator[Reason]:
    """Two pieces could take there, and it was the other one's turn."""
    m, played, n = look.best[0], look.v.move, look.names
    if m.to_square != played.to_square or not look.before.piece_at(m.to_square) or m.from_square == played.from_square:
        return
    on, file = chess.square_name(m.to_square), chess.square_file(m.to_square)
    can = len({x.from_square for x in look.before.generate_legal_moves(to_mask=chess.BB_SQUARES[m.to_square])})
    doubled = look.before.piece_type_at(played.from_square) == chess.PAWN and len(look.after.pieces(chess.PAWN, look.you) & chess.BB_FILES[file]) > 1
    side = chess.COLOR_NAMES[look.you]
    if doubled:
        better, proof = f"The way you took gives you two pawns on the {chess.FILE_NAMES[file]}-file, one behind the other.", [["doubled", played.uci(), chess.FILE_NAMES[file]]]
    elif look.before.has_castling_rights(look.you) and not look.after.has_castling_rights(look.you):
        better, proof = "The way you took costs you castling.", [["before", "castling", side], ["costs_castling", played.uci()]]
    elif m.from_square in at_home(look.before, look.you):
        better, proof = "It brings that piece into the game at the same time.", [["before", "at_home", chess.square_name(m.from_square)]]
    else:
        better, proof = "", []
    yield Reason(
        "which_takes", 1.25, ("You had more than one way to take there, and it makes a difference which one.", f"It is about who takes on {on}.", f"{words.number(can).capitalize()} of your pieces could take there."),
        (("Who else could have taken?", "What did the piece you took with do before?", "Which of your pieces would you like to see on that square?", "What does taking this way leave behind?"),
         ("What changes in your pawns when you take this way?" if doubled else "Which of the two is needed where it stood?", f"Which of your pieces would be happier on {on}?", "What does each way of taking open, and for whom?", f"What would {n.foe} prefer?"),
         ("Which of them was needed where it stood?", "Which of them was doing nothing so far?", "What does each of them leave behind?", "Which way of taking would you have liked least if you were " + n.foe + "?")),
        better=better, rings=(m.to_square,), proof=([["legal", m.uci()], ["legal", played.uci()]], [["legal", m.uci()]], [["takers", on, can]]), better_proof=proof, here=False)


def _centre(look: _Look) -> Iterator[Reason]:
    """In the opening: a pawn could have taken its share of the middle."""
    m, n = look.best[0], look.names
    if look.before.fullmove_number > 12 or look.before.piece_type_at(m.from_square) != chess.PAWN or look.before.is_capture(m) or m.to_square not in (chess.D4, chess.E4, chess.D5, chess.E5) or (look.before.piece_type_at(look.v.move.from_square) == chess.PAWN and _middle(look.v.move.to_square) == 0):
        return
    was, was_proof = look.was
    yield Reason(
        "centre", 0.85, ("This move does nothing for the middle of the board. Whoever holds the middle has more room for everything else.", "It is about the four squares in the middle.", was),
        (("Who has more to say in the middle of the board?", "What does this move do for the middle?", "Which of your moves would have claimed some space?", f"What does {n.foe} do if you leave the middle alone?"),
         ("Who controls those squares at the moment?", "What could you put there?", f"What would {n.foe} have to do if you moved forward there?", "Which of your pieces would be glad if the middle opened up?"), look.ask_mine()),
        better="It takes its share of the middle, and the pieces behind it get room.",
        proof=([["to_middle", m.uci()]], [["to_middle", m.uci()]], was_proof), better_proof=[["to_middle", m.uci()]], here=False)


def _castle(look: _Look) -> Iterator[Reason]:
    m = look.best[0]
    if not look.before.is_castling(m):
        return
    king = look.before.king(look.you)
    yield Reason(
        "castle", 1.15, ("Your king still stands in the middle, where it is easiest to attack.", "It is about bringing your king to a safer place.", "It was a move with your king."),
        (("How safe is your king where it stands?", "How long do you want your king to stay there?", "What would have to happen before the middle opens up?", "Which of your pieces has waited longest?"),
         ("What stands between your king and a safe place?", "Which move gets your king away and does something else as well?", "Which side of the board is safer for your king?", "What do you still need before you can castle?"),
         ("Which moves does your king have?", "How do you get your king out of the middle in one move?", "Which move brings two of your pieces to better places at once?", "What is your king waiting for?")),
        better="Your king gets out of the middle, and your rook gets into the game.", rings=(king,),
        proof=([_on(look.before, king), ["castling", chess.COLOR_NAMES[look.you]]], [_on(look.before, king)], [["legal", m.uci()]]), better_proof=[["before", "castling", chess.COLOR_NAMES[look.you]]], here=False)


def _develop(look: _Look) -> Iterator[Reason]:
    """Half the army is still at home, and the move did nothing about it."""
    m, n = look.best[0], look.names
    home, theirs = at_home(look.before, look.you), at_home(look.before, look.foe)
    if look.before.fullmove_number > OPENING or m.from_square not in home or look.v.move.from_square in home or look.before.is_castling(look.v.move):
        return
    if len(home) < 2 and len(home) <= len(theirs):
        return
    was, was_proof = look.was
    still = words.join(look.mine(look.before, s) for s in home)
    count = words.number(len(home))
    more = f" and {n.foe} has only {words.number(len(theirs)) if theirs else 'none'}" if len(home) > len(theirs) else ""
    yield Reason(
        "at_home", 1.05, ("Some of your pieces still stand where they started, and this move does not change that." if len(home) > 1 else "One of your pieces still stands where it started, and this move does not change that.",
                          f"Still at home: {still}.", was),
        (("Which of your pieces have not moved yet?", "If you had two moves in a row, what would you bring out?", "Who has more pieces in the game, you or " + n.foe + "?", "What did this move do for the pieces behind it?", "Which of your pieces is only watching?"),
         ("Which of them could join in first, and where would it stand well?", "Which of them has a good square waiting?", "What is in the way of the others?", "Which one would you bring out if you wanted to castle soon?"), look.ask_mine()),
        better=f"It brings out a piece. You have {count} at home{more}." if len(home) > 1 else "It brings out the last piece that was still at home.", rings=tuple(home),
        proof=([["home", chess.COLOR_NAMES[look.you], len(home)]], [_on(look.before, s) for s in home], was_proof),
        better_proof=[["before", "home", chess.COLOR_NAMES[look.you], len(home)], ["before", "home", chess.COLOR_NAMES[look.foe], len(theirs)]], here=False)


def _free_road(look: _Look) -> Iterator[Reason]:
    """A passed pawn of the student that should have walked."""
    m, n = look.best[0], look.names
    if look.before.piece_type_at(m.from_square) != chess.PAWN or m.promotion or not is_passed(look.before, m.from_square) or not is_passed(look.better, m.to_square):
        return
    left = 7 - chess.square_rank(m.to_square) if look.you else chess.square_rank(m.to_square)
    if left > 4:
        return
    was, was_proof = look.was
    it = look.mine(look.before, m.from_square)
    yield Reason(
        "free_pawn", 1.1, (f"You have a pawn that {n.owner(look.foe)} pawns can no longer stop, and this move leaves it standing.", f"It is about {it}.", was),
        (("Where is the road to the last row open?", "Who has the shortest way to the last row?", f"What does {n.foe} have to stop at all costs?", "Which of your pieces gets stronger with every step?"),
         (f"What stands in the way of {it}?", f"How many steps does {it} need?", f"Which of {n.owner(look.foe)} pieces can still stop it?", f"What happens if {it} just walks?"), look.ask_mine()),
        better=f"None of {n.owner(look.foe)} pawns can stop it, and it has {words.number(left)} step{'s' if left > 1 else ''} to go." if left else "", rings=(m.from_square,),
        proof=([["passed", chess.square_name(m.from_square)]], [_on(look.before, m.from_square)], was_proof), better_proof=[["passed", chess.square_name(m.to_square)], ["steps", chess.square_name(m.to_square), left]], here=False)


def _king_joins(look: _Look) -> Iterator[Reason]:
    """With few pieces left the king has to come out."""
    m, n = look.best[0], look.names
    b = look.before
    if b.piece_type_at(m.from_square) != chess.KING or b.is_castling(m) or b.is_check() or b.queens or max(_army(b, look.you), _army(b, look.foe)) > FEW or _middle(m.to_square) >= _middle(m.from_square):
        return
    if b.piece_type_at(look.v.move.from_square) == chess.KING and _middle(look.v.move.to_square) < _middle(m.from_square):
        return
    was, was_proof = look.was
    yield Reason(
        "king_joins", 0.95, ("With so few pieces left on the board, a king can fight as well.", "It is about your king.", was),
        (("Which of your pieces is doing the least at the moment?", "What does a king have to fear when most pieces are gone?", f"Where does {n.owner(look.foe)} king stand, and where does yours?", "Who gets to the middle first?"),
         ("Where could your king help?", "Which pawns could your king attack or protect?", "How many steps is it to the middle?", f"What would {n.foe} like your king to do?"), look.ask_mine()),
        better="Your king comes closer to the middle, where it can help.", rings=(m.from_square,),
        proof=([["few", FEW]], [_on(b, m.from_square)], was_proof), better_proof=[["closer", chess.square_name(m.from_square), chess.square_name(m.to_square)]], here=False)


def _turned(board: chess.Board, side: chess.Color) -> chess.Board:
    board = board.copy(stack=False)
    board.turn, board.ep_square = side, None
    return board


_FINDERS = (_mate_threat, _chased, _king_moves, _strong_square, _free_road_foe, _emptier, _simplify, _queens_off, _which_takes, _busy, _castle, _develop, _centre, _free_road, _king_joins)


def reasons(v: Verdict, names: Names) -> list[Reason]:
    """Every plain reason that holds, the one that explains most first."""
    if not v.reply.moves or v.best[0].moves[0] == v.move:
        return []
    look = _Look(v, names)
    return sorted((r for find in _FINDERS for r in find(look)), key=lambda r: -r.weight)


def reason(v: Verdict, names: Names) -> Reason | None:
    return next(iter(reasons(v, names)), None)
