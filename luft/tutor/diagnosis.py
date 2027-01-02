"""What went wrong in the student's head? Code decides, from three witnesses: the words, the board and the clock.

Four families, as the student asked for: a missed threat, a wrong calculation, a bad plan, a rushed move. The words weigh
most, the board narrows it down, the clock comes last: thinking long does not mean thinking well. When two families are
close, there is a question that tells them apart. The finer error inside the family gives the habit that would have
caught it; the list comes from references/human-coaching.md.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path

import chess

from luft.board import hints, words
from luft.board.model import VALUE, Fact, Verdict
from luft.tutor.listen import Heard

_ALL = json.loads(Path(__file__).with_name("thinking_errors.json").read_text())["families"]
FAMILIES = tuple(f["id"] for f in _ALL)
ERRORS: dict[str, dict] = {e["id"]: e | {"family": f["id"]} for f in _ALL for e in f["errors"]}


UNSURE = 1.2  # with a smaller lead than this between two families, one more question is worth it


@dataclass
class Diagnosis:
    """Every witness adds weight to one or more of the twenty errors. A family is as strong as its strongest error."""

    scores: dict[str, float] = field(default_factory=lambda: dict.fromkeys(ERRORS, 0.0))
    why: list[tuple[str, float, str]] = field(default_factory=list)
    signs: set[str] = field(default_factory=set)  # the errors that the board points to
    thought: bool = False  # they have said something about how they thought, not only what they wanted
    habit: str = ""  # a habit that fits this very position better than the general one
    heard: set[str] = field(default_factory=set)  # the kinds of reason they have given so far
    hoped: str = ""  # what they expected the other side to play, in their words

    def add(self, error: str, weight: float, why: str) -> None:
        self.scores[error] += weight
        self.why.append((error, weight, why))

    @property
    def error(self) -> str:
        """The likeliest one. Whoever overlooks a threat was busy with something of their own, so all kinds of words speak for that
        one; when they have named a particular reason and the board bears it out, that says more."""
        top = max(self.scores, key=self.scores.get)
        named = [e for k in self.heard if (e := CONFIRMS.get(k)) in self.signs and ERRORS[e]["family"] == "missed_threat"]
        return max(named, key=self.scores.get) if named and top == "saw_only_own_attack" else top

    @property
    def ranked(self) -> list[tuple[str, float]]:
        """The four families, the most likely first."""
        best = {f: max(s for e, s in self.scores.items() if ERRORS[e]["family"] == f) for f in FAMILIES}
        return sorted(best.items(), key=lambda x: -x[1])

    @property
    def family(self) -> str:
        return ERRORS[self.error]["family"]

    @property
    def lead(self) -> float:
        """How far ahead the first family is."""
        first, second = self.ranked[:2]
        return first[1] - second[1]

    @property
    def theirs(self) -> bool:
        """Have they named the error in so many words? Then the finding is theirs, and not mine."""
        return any(WITNESS[kind].get(self.error, 0) >= 2.8 for kind in self.heard)

    @property
    def clear(self) -> bool:
        """Is it worth deciding yet? A close race is not clear, and neither is a wish that nothing on the board backs up."""
        return self.lead >= UNSURE and (self.thought or self.error in self.signs) and (self.error in self.signs or self.error not in CHECKABLE)


# -- the board and the clock ----------------------------------------------------------------------------------------------


def signs(v: Verdict, setback: bool = False) -> set[str]:
    """Which of the finer errors fit what stood on the board."""
    b, m = v.board, v.move
    after = b.copy()
    after.push(m)
    reply = v.reply.moves[0] if v.reply.moves and v.kind == "allowed" else None
    piece, takes = b.piece_type_at(m.from_square), b.is_capture(m)
    last = b.peek() if b.move_stack else None
    quiet = v.idea.id == "quiet"
    out: set[str] = set()
    hit = set(v.idea.targets) or ({reply.to_square} if reply else set())

    if reply and not quiet:
        if any(s != m.to_square and s in b.attacks(m.from_square) and s not in after.attacks(m.to_square) for s in hit | {reply.to_square}):
            out.add("moved_the_guard")
        if last and (reply.from_square == last.to_square or not _could(b, reply)):
            out.add("ignored_last_move")
        if after.piece_type_at(reply.from_square) in (chess.BISHOP, chess.ROOK, chess.QUEEN) and chess.square_distance(reply.from_square, reply.to_square) >= 4:
            out.add("missed_far_piece")
        if takes and reply.to_square != m.to_square and any(x.to_square == m.to_square for x in after.legal_moves):
            out.add("missed_in_between")
        if takes and reply.to_square == m.to_square:
            out |= {"miscounted_exchange", "stopped_early"}
    if takes:
        worth = VALUE[b.piece_type_at(m.to_square) or chess.PAWN]
        if last and last.to_square == m.to_square and took(b):
            out.add("automatic_recapture")
        elif not after.is_attacked_by(b.turn, m.to_square) or worth <= VALUE[piece]:
            out.add("grabbed_material")
        if worth == VALUE[piece] and quiet:
            out.add("traded_without_reason")
    king = b.king(b.turn)
    central = king is not None and chess.square_file(king) in (3, 4) and chess.square_file(m.from_square) in (2, 3, 4)  # a king that has not castled does not miss its d-pawn
    if piece == chess.PAWN and king is not None and chess.square_distance(m.from_square, king) <= 2 and chess.square_rank(king) in (0, 7) and not central:
        out.add("weakened_own_king")
    if piece == chess.QUEEN and _at_home(b) >= 3 and _camp(m.to_square, b.turn) >= 4:
        out.add("attacked_alone")
    if quiet and not takes and any(VALUE[after.piece_type_at(s)] > VALUE[piece] or not after.is_attacked_by(not b.turn, s) for s in after.attacks(m.to_square) & after.occupied_co[not b.turn] if s != after.king(not b.turn)):
        out.add("one_move_threat")
    if v.kind == "missed" and last and v.best[0].moves[0].to_square == last.to_square:
        out.add("ignored_last_move")  # the piece that has just arrived could be taken
    if v.win_before >= 85:
        out.add("relaxed_when_winning")
    if setback:
        out.add("rushed_after_setback")
    return out


def took(b: chess.Board) -> bool:
    """Was the last move a capture?"""
    earlier = b.copy()
    last = earlier.pop()
    return earlier.is_capture(last)


def _could(b: chess.Board, reply: chess.Move) -> bool:
    """Could the other side have made this move already before their last one? For a capture it is enough that the piece looked at the square."""
    earlier = b.copy()
    earlier.pop()
    same = earlier.piece_at(reply.from_square) == b.piece_at(reply.from_square)
    return reply in earlier.pseudo_legal_moves or same and b.piece_at(reply.from_square) is not None and reply.to_square in earlier.attacks(reply.from_square)


def _at_home(b: chess.Board) -> int:
    rank = chess.BB_RANK_1 if b.turn else chess.BB_RANK_8
    return chess.popcount((b.knights | b.bishops) & b.occupied_co[b.turn] & rank)


def _camp(square: chess.Square, side: chess.Color) -> int:
    rank = chess.square_rank(square)
    return rank if side else 7 - rank


# What these say about the board must be true of this board, whatever the student's words suggest.
CHECKABLE = {"automatic_recapture", "grabbed_material", "relaxed_when_winning", "rushed_after_setback", "weakened_own_king", "traded_without_reason", "moved_the_guard",
             "missed_far_piece", "missed_in_between", "ignored_last_move"}


# Walking past a chance has fewer explanations than walking into a blow.
PASSED_BY = {"first_idea_only", "ignored_last_move", "automatic_recapture", "answered_wrong_threat", "saw_only_own_attack", "stopped_early", "miscounted_exchange", "no_aim", "relaxed_when_winning", "rushed_after_setback", "lost_track_of_board"}


def from_board(d: Diagnosis, v: Verdict, ms: int | None, usual_ms: int | None = None, setback: bool = False) -> None:
    """What the position and the clock suggest before the student has said anything. Weak on purpose: words weigh more."""
    d.signs = signs(v, setback)
    for e in d.signs:
        d.add(e, 0.9, "the board fits")
    for e in CHECKABLE - d.signs:
        d.add(e, -1.5, "the board does not fit")
    if v.kind == "missed" and v.idea.id != "quiet":
        d.add("first_idea_only", 0.7, "there was something better at hand")
        for e in set(ERRORS) - PASSED_BY:
            d.add(e, -4.0, "does not explain a missed chance")
        if v.board.is_check():
            taken = v.best[0].moves[0].to_square in v.board.checkers()
            d.habit = "A check has three kinds of answer: take the piece, put something in between, or move the king. Look at all three" + (", and at taking first." if taken else ".")
    if v.idea.id == "quiet":
        d.add("no_aim", 0.8, "no tactic, the move just makes the position worse")
    elif v.kind == "allowed":
        d.add("saw_only_own_attack", 0.7 if v.standing else 0.5, "the threat was already there" if v.standing else "the reply is a direct blow")
    if ms:
        quick = min(4000, 0.35 * usual_ms) if usual_ms else 2500
        if ms < quick and v.board.ply() > 6:
            for e in ("first_idea_only", "automatic_recapture", "grabbed_material"):
                d.add(e, 0.8, f"{ms / 1000:.0f} seconds")
        elif ms > 25_000:
            for e in ("first_idea_only", "automatic_recapture", "grabbed_material"):
                d.add(e, -1.5, "not a quick move")


# -- the words --------------------------------------------------------------------------------------------------------------

WITNESS: dict[str, dict[str, float]] = {  # what they say -> what it speaks for, and how loudly
    "attack": {"saw_only_own_attack": 2.4, "one_move_threat": 1.6, "attacked_alone": 1.4, "weakened_own_king": 1.0},
    "king": {"attacked_alone": 2.0, "saw_only_own_attack": 1.6, "one_move_threat": 0.5},
    "had_to": {"first_idea_only": 2.6, "ignored_last_move": 0.8},
    "alone": {"attacked_alone": 3.0},
    "one_step": {"one_move_threat": 3.0, "saw_only_own_attack": 0.8},
    "free": {"grabbed_material": 3.0},
    "took_back": {"automatic_recapture": 3.0},
    "trade": {"traded_without_reason": 3.0, "miscounted_exchange": 0.8},
    "line": {"stopped_early": 3.0, "assumed_reply": 1.0, "missed_in_between": 0.8},
    "expected": {"assumed_reply": 3.0, "stopped_early": 0.8},
    "count": {"miscounted_exchange": 3.0},
    "lost_track": {"lost_track_of_board": 3.0},
    "in_between": {"missed_in_between": 3.0, "assumed_reply": 1.0},
    "unseen": {"missed_far_piece": 2.8, "saw_only_own_attack": 2.0, "ignored_last_move": 1.0},
    "near": {"missed_far_piece": 3.0, "saw_only_own_attack": 1.4},
    "carried_on": {"ignored_last_move": 3.0},
    "guard": {"moved_the_guard": 3.0},
    "fear": {"answered_wrong_threat": 3.0},
    "own_side": {"saw_only_own_attack": 3.0},
    "aimless": {"no_aim": 3.0, "first_idea_only": 1.2},
    "plan": {"no_aim": 2.0, "weakened_own_king": 2.0, "attacked_alone": 1.6, "one_move_threat": 1.2},
    "first_look": {"first_idea_only": 3.0},
    "vague": {"first_idea_only": 1.0, "no_aim": 0.8},
    "winning": {"relaxed_when_winning": 3.2},
    "upset": {"rushed_after_setback": 3.2},
}


# These say what they wanted. The other kinds say how they thought, and that is what we are after.
AIMS = {"attack", "king", "free", "took_back", "trade", "plan", "first_look", "vague"}


def _kinds(text: str) -> set[str]:
    return set(re.findall(r"king|queen|rook|bishop|knight|pawn", text.lower()))


def from_words(d: Diagnosis, h: Heard, v: Verdict | None = None) -> None:
    """What the student says, quote by quote. How they thought beats what they wanted, the first reason beats the later ones,
    something said before adds little, and a reason that the board confirms beats a general one."""
    quiet = v is not None and v.idea.id == "quiet"
    if "plan" not in h.reasons and (gain := h.reasons.get("fear")) and _ROOM.search(gain) and not _AFRAID.search(gain):
        h = replace(h, reasons={"plan" if k == "fear" else k: q for k, q in h.reasons.items()})  # "a reasonable way to shove him off": that is a plan, and no fear
    elif "plan" in h.reasons and _ROOM.search(h.reasons.get("fear", "")) and not _AFRAID.search(h.reasons["fear"]):
        h = replace(h, reasons={k: q for k, q in h.reasons.items() if k != "fear"})
    d.hoped = d.hoped or h.reasons.get("expected", "")
    if v is not None and "line" not in h.reasons and set(words.read_squares(h.reasons.get("vague", ""))) - {v.move.to_square}:
        h = replace(h, reasons={"line" if k == "vague" else k: q for k, q in h.reasons.items()})  # "I saw bishop to f6, looking good for me": that is a move they reckoned with
    if _MY_NEXT.search(h.reasons.get("line", "")) and not _FOES_TURN.search(h.reasons["line"]):
        h = replace(h, reasons={k: q for k, q in h.reasons.items() if k != "line"} if set(h.reasons) & {"attack", "king", "plan"} else {"attack" if k == "line" else k: q for k, q in h.reasons.items()})
    fits = {k for k in h.reasons if CONFIRMS.get(k) in d.signs or k == "first_look" and _FIRST.search(h.reasons[k])}  # "I went with the first move I saw" is no wish: it says how they thought
    if "free" in fits and len(h.reasons) > 1 and not _FOR_THE_TAKING.search(h.reasons["free"]):
        fits.remove("free")  # "I just took on f4 and figured you'd take back": the move itself, and the thought comes after it
    thought = [k for k in h.reasons if k not in AIMS or k in fits]
    d.thought |= bool(thought) or "first_look" in h.reasons
    for place, (kind, quote) in enumerate(h.reasons.items()):
        share = (1.0, 0.7)[min(thought.index(kind), 1)] if kind in thought else (0.6 if thought else 1.0) * (1.0, 0.6, 0.3)[min(place, 2)]
        if kind in d.heard:
            share *= 0.4
        if kind == "free" and len(h.reasons) > 1 and thought and not _FOR_THE_TAKING.search(quote):
            share *= 0.35  # "okay, so I take the pawn, and then I saw...": the same
        witness = WITNESS[kind]
        if kind == "own_side" and "weakened_own_king" in d.signs and _MY_KING.search(quote):
            witness = {"weakened_own_king": 3.0}  # what they did not look at was their own king
        elif kind == "one_step" and v is not None and not quiet and v.kind == "allowed":
            witness = {"saw_only_own_attack": 2.2, "one_move_threat": 0.8}  # "I didn't think about what he does after that": and he had a blow, not just an answer
        elif kind in ("own_side", "unseen") and "expected" in h.reasons and _OTHERS.search(quote):
            witness = {"assumed_reply": 2.0}  # they had looked at the other side, and only at the one answer they wanted
        elif kind in ("near", "own_side", "unseen", "fear") and _kinds(quote) & _kinds(d.hoped) and _ONLY.search(quote):
            witness = {"assumed_reply": 1.5}  # "I was only thinking about her queen", and the queen was to play the move they were waiting for
        for error, weight in witness.items():
            if quiet and error == "saw_only_own_attack":
                weight = 0.8  # nothing was threatened, so there was no threat to miss: the idea itself was the trouble
            elif quiet and kind == "attack":
                weight += 0.9
            d.add(error, weight * share, f'"{quote}"')
    d.heard |= set(h.reasons)
    # Everybody who walks into something has not looked at the other side. What they did instead says more.
    told = " ".join(q for k, q in h.reasons.items() if k in ("expected", "own_side", "in_between"))
    if "missed_in_between" in d.signs and _TAKES_BACK.search(told):
        d.add("missed_in_between", 4.0, "took it for granted that they would take back")
    elif "own_side" in h.reasons:
        if "attack" in d.heard and "one_move_threat" in d.signs:
            d.add("one_move_threat", 2.5, "a threat, and no thought of the answer to it")
        elif known := {CONFIRMS[k] for k in d.heard & set(CONFIRMS)} & d.signs:
            d.add(max(known, key=d.scores.get), 2.0, "the board bears out what they said")
    if "weakened_own_king" in d.signs and _MY_KING.search(h.text):
        d.add("weakened_own_king", 2.2, "they name their own king")
    elif "weakened_own_king" in d.signs and _ROOM.search(" ".join(h.reasons.values())):
        d.add("weakened_own_king", 1.5, "the pawns beside their own king were to win space")
    if _STOPPED.search(h.text) and {"line", "expected"} & d.heard and "winning" not in d.heard:
        d.add("stopped_early", 2.0, "they say where they stopped")
    if h.intent == "no_idea" and not h.reasons:
        d.add("first_idea_only", 1.0, "cannot say why")


# These reasons name one particular error by themselves, once the board shows that it could have happened.
CONFIRMS = {"free": "grabbed_material", "took_back": "automatic_recapture", "trade": "traded_without_reason", "guard": "moved_the_guard", "winning": "relaxed_when_winning", "upset": "rushed_after_setback",
            "one_step": "one_move_threat", "king": "attacked_alone", "alone": "attacked_alone", "in_between": "missed_in_between", "count": "miscounted_exchange", "near": "missed_far_piece"}
_FOR_THE_TAKING = re.compile(r"\b(?:free|grab\w*|snatch\w*|nab\w*|for nothing|hanging|win(?:s|ning)?|won|extra|material|up a|gift|loose|unprotected|undefended|resist|bonus|taking|just (?:sitting|standing|there)|there for)\b", re.I)
_FIRST = re.compile(r"\bfirst (?:move|idea|thing|one|thought)\b", re.I)
_MY_NEXT = re.compile(r"\b(?:then|next|after that)\b[^.?!]{0,20}\bi(?:'ll|'d| can| could| will| would| might| get to)\b", re.I)  # "and then next I could push on it": a plan, and no line of moves
_FOES_TURN = re.compile(r"\b(?:he|she|they|you|it)(?:'ll|'d|'s|'re)?\b[^.?!,]{0,24}\b(?:tak\w+|play\w*|go\w*|mov\w+|answer\w*|repl\w+|recapture\w*|ha(?:s|ve) to|check\w*)\b|\b(?:takes|recaptures|stopped)\b", re.I)
_AFRAID = re.compile(r"\b(?:worr\w+|scar\w+|afraid|fear\w*|threat\w*|attack\w*|danger\w*|nervous|protect\w*|defend\w*|sav(?:e|ing)|out|coming|after|escap\w+|away from|stop\w*|block\w*|prevent\w*|before|hit\w*|aim\w*|eye\w*|take|taking|hurt\w*|get me)\b", re.I)
_ROOM = re.compile(r"\b(?:space|room|crowd\w*|shov\w+|kick\w*|chas\w+|expand\w*|push\w* (?:\w+ ){0,2}(?:back|away|off))\b", re.I)
_ONLY = re.compile(r"\b(?:only|just|nothing but)\b", re.I)
_STOPPED = re.compile(r"\bstopped (?:looking|there|thinking|calculating|checking|right there|at that|after that)\b|\b(?:did not|didn'?t|never) (?:look|go|think|calculate|check|get) (?:any )?(?:further|farther|past that|beyond|on from there)\b|\bthat(?:'s| is| was) (?:where|as far as) i (?:stopped|looked|got|went)\b", re.I)
_OTHERS = re.compile(r"\b(?:other|another|different) (?:moves?|answers?|repl(?:y|ies)|options?|things?|ideas?|one)\b|\b(?:any|some)thing else\b", re.I)
_MY_KING = re.compile(r"\b(?:my|our) (?:own )?king\b|\bopen(?:ed|s|ing)? (?:up )?my \w*side\b", re.I)
_TAKES_BACK = re.compile(r"\b(?:t[ao]ke?n?|took|taking) (?:it |that |me |him |her )?back|\brecaptur|\b(?:something|anything) else first|\bin between", re.I)


_FAR = re.compile(r"\bfar\b|\ball the way\b|\bway (?:over|back|out|down|up)\b|\bother (?:side|end)\b|\bacross the board\b|\bfrom over there\b|\bcorner\b", re.I)
_NOT_THEN = re.compile(r"\b(?:didn'?t|did not|hadn'?t|had not|never|wasn'?t|was not) (?:\w+ ){0,2}(?:see|saw|seen|notic\w+|look\w*|clock\w*|spot\w*|regist\w+|check\w*|think|thought|consider\w*)\b|\bmissed\b|\boverlooked\b|\bforg[eo]t\w*\b", re.I)
_LOOKING_BACK = re.compile(r"\b(?:before(?! (?:i|we|you|he|she|they|it|my|the|that|\w+ing)\b)|earlier|at first|the first (?:time|move|one)|last time|(?:did|had|was|were|could|would)(?:n'?t| not)|never|forg[eo]t\w*|missed|only (?:really )?(?:looked|saw|thought|think|wait(?:ed)?)|just (?:stopped|looked|took|saw|grabbed|pushed|played|wanted)|stopped (?:there|looking)|"
                           r"i was (?:\w+ )?(?:\w+ing|busy)|(?:was|were) still)\b", re.I)


_A_CHECK = re.compile(r"\b(?:saw|see|seen|thought|liked|wanted|took|about|only|just) (?:\w+ )?(?:the|a|that|it was a) check\b", re.I)


def later(d: Diagnosis, h: Heard, v: Verdict | None = None) -> None:
    """What they say about the first move once they have seen what was wrong with it. Often that is where the truth comes out.
    That they missed something is no news by then, so it does not count."""
    sentences = re.split(r"(?<=[.!?])\s+", h.text)
    back = {k: q for k, q in h.reasons.items() if k not in ("unseen", "own_side", "vague") and any(q.strip(" .,!") in s and _LOOKING_BACK.search(s) for s in sentences)}
    if v is not None and not v.board.gives_check(v.move) and not v.board.is_check():
        back = {k: q for k, q in back.items() if not _A_CHECK.search(q)}  # "before I just saw the check": their move gave none, so that is about something they have just named
    if "free" in back and not _FOR_THE_TAKING.search(back["free"]):
        del back["free"]  # "my knight just took the pawn, so that is fine": that is what stands on the board, and no reason
    if back:
        from_words(d, replace(h, reasons=back), v)
    if "missed_far_piece" in d.signs and (far := next((s for s in sentences if _FAR.search(s) and _NOT_THEN.search(s)), "")):
        d.add("missed_far_piece", 3.0, f'"{far}"')  # and here they say why: it stood too far away


def split(d: Diagnosis, seen: bool | None) -> None:
    """The best question of all: did you see that reply and wave it off, or not see it? The answer says how they thought."""
    d.thought = d.thought or seen is not None
    if seen:
        d.add("stopped_early", 3.0, "saw the reply and dismissed it")
    elif seen is False and not d.heard & {"line", "expected", "lost_track"} and not any(e == "first_idea_only" and _FIRST.search(why) for e, _, why in d.why):  # who worked out a line, or took the first idea, has just told us how they came to miss it
        told = max((e for e in ERRORS if ERRORS[e]["family"] == "missed_threat"), key=d.scores.get)  # not seen: that is the family, and their words say which of the five
        d.add(told if d.scores[told] >= 2 else next((e for e in ("moved_the_guard", "ignored_last_move", "missed_far_piece") if e in d.signs), "saw_only_own_attack"), 2.5, "did not see the reply")


# Questions that separate two families. Plain, and none of them says that something is wrong.
BETWEEN: dict[frozenset, tuple[str, ...]] = {
    frozenset({"missed_threat", "wrong_calculation"}): (
        "Did you have {foe}'s answer in mind when you played it, or only your own idea?",
        "What did you think {foe} would do about it?",
        "Did you follow it one move further, to the reply?",
        "What reply did you expect?"),
    frozenset({"missed_threat", "bad_plan"}): (
        "What came first: the idea to put the {piece} there, or a look at what {foe} is up to?",
        "What were {foe}'s pieces doing while you were making that plan?",
        "What did you see on {foe}'s side of the board just then?",
        "And {foe}? What did you think the other side was busy with?"),
    frozenset({"missed_threat", "rushed_move"}): (
        "How long was that one in your head before it was on the board?",
        "Did you go through {foe}'s pieces first, or did the hand go first?",
        "What did you check before you let go?",
        "Was there anything you looked at on the other side before you moved?"),
    frozenset({"wrong_calculation", "bad_plan"}): (
        "Was there a line of moves behind it, or more a feeling that the {piece} belongs there?",
        "Did you see actual moves, or more a direction?",
        "What was the next move going to be, if {foe} did nothing?",
        "How did you see it going on from there?"),
    frozenset({"wrong_calculation", "rushed_move"}): (
        "Did you count it through, or did it look right at first sight?",
        "How far did you get with it in your head?",
        "Did you play it through in your head, or did you trust it?",
        "How many moves ahead did you look with this one?"),
    frozenset({"bad_plan", "rushed_move"}): (
        "Was that part of a plan, or a move because you had to make one?",
        "Had you been thinking about that for a while, or did it just come?",
        "What was the move going to lead to?",
        "Was it the first move that came to you, or did you choose between a few?"),
}


# When the board points to one particular error, there is a better question than those. None of them says that anything is wrong.
ABOUT: dict[str, tuple[str, ...]] = {
    "attacked_alone": ("Which of your pieces were going to help with that?", "Who else was going to join the attack?", "How many of your pieces were going to take part in it?"),
    "one_move_threat": ("Your {piece} attacks something there. Say {foe} sees it and steps away: do you like it on that square then?", "Your {piece} attacks something there. And once {foe} has answered that, what does it do?", "What was your next move going to be, if {foe} simply got out of the way?"),
    "traded_without_reason": ("Who is happier once those two are off the board, you or {foe}?", "What did you like about the swap?", "What was the trade good for?"),
    "moved_the_guard": ("What was the {piece} doing on its old square?", "Did the {piece} have a job where it came from?", "What had the {piece} been looking after until then?"),
    "ignored_last_move": ("What did you make of {foe}'s last move?", "{foe} had just moved. What did that move do, as you saw it?", "Why do you think {foe} played that last move?"),
    "relaxed_when_winning": ("How did the game feel to you just before that move?", "How did you think you were standing?", "How sure of the game were you at that point?"),
    "rushed_after_setback": ("Was your head on this move, or still on the one before?", "What was going through your mind just before it, the board or the last two moves?", "Were you still thinking about something that had happened before?"),
    "grabbed_material": ("What did you look at before you took the {taken}?", "What did you think when you saw that {taken} standing there?", "Was there a reason for {foe} to leave that {taken} there?"),
    "automatic_recapture": ("What did you look at before you took back?", "{foe} had just taken something. What went through your head then?", "Was there anything else to choose from, or only taking back?"),
}


_LOOKED_AT = re.compile(r"\b(?:check before|looked at|go through|look at what)\b", re.I)
_REPLY = re.compile(r"\b(?:answer|reply|do about it|busy with)\b", re.I)


def question(d: Diagnosis, told: Mapping[str, str]) -> tuple[str, ...]:
    """What to ask when it is not clear yet: about the error the board points to, or else what tells the two leading families apart.
    `told`: the reasons they have given, with their words. Who has said which reply they expected is not asked for it again, and
    who "only looked at the queen" not what else they had looked at."""
    top = max(d.scores.values())
    near = sorted((e for e in d.signs if e in ABOUT and d.scores[e] >= top - 2.2), key=lambda e: -d.scores[e])
    if near:
        return ABOUT[near[0]]
    asks = BETWEEN[frozenset(name for name, _ in d.ranked[:2])]
    if {"expected", "line"} & set(told):
        asks = tuple(q for q in asks if not _REPLY.search(q)) or asks
    return tuple(q for q in asks if not _LOOKED_AT.search(q)) or asks if any(_ONLY.search(told.get(k, "")) for k in ("near", "own_side", "unseen")) else asks


# What they have to say for her to answer "So the threat was all of it." It is their own word for it, and she only repeats it.
ADMITS = {"attacked_alone": {"alone"}, "one_move_threat": {"one_step"}, "traded_without_reason": {"aimless", "vague", "first_look"}, "moved_the_guard": {"guard", "own_side", "unseen"},
          "ignored_last_move": {"carried_on", "unseen"}, "relaxed_when_winning": {"winning"}, "rushed_after_setback": {"upset"}, "grabbed_material": {"free", "first_look"}, "automatic_recapture": {"took_back", "first_look"}}
IDEAS = {"attack", "king", "plan", "free", "trade", "line", "one_step"}  # they have told her of an idea of their own


def told_before(error: str) -> re.Pattern:
    """Finds the lines in which she has named this thinking error, whatever pieces stood in them."""
    said = (t.partition("|")[2] or t for t in ERRORS[error]["about_you"])
    return re.compile("|".join(re.sub(r"\\\{\w+\\\}", ".{1,40}?", re.escape(t[:-1])) for t in said), re.I)


def _nouns(text: str) -> set[str]:
    """The words that would be noticed if they came twice in a row."""
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _LITTLE}


_LITTLE = frozenset("""your yours that this these those what which when where there then than them they with without from into over before after again have does were been being will would could should
    about once each every other another something anything nothing first last next more most just only also even still look looked move moves moved piece pieces board square squares take takes took taken""".split())


# -- the result --------------------------------------------------------------------------------------------------------------


_GUESSES = ("rushed_after_setback", "relaxed_when_winning", "stopped_early")


def fact(d: Diagnosis, pick=lambda options: options[0], fill: dict[str, str] | None = None, flags: set[str] = frozenset()) -> Fact:
    """What Maren may say about how the move came about. It rests on the student's own words, the board and the clock.
    When those do not settle it, she says nothing about the student and only passes on the habit. `pick` chooses the wording;
    `fill` and `flags` are the pieces and the circumstances of this moment, for the lines that name them."""
    e = ERRORS[d.error]
    if not d.clear and e["id"] in _GUESSES and (board := [x for x in d.signs if x not in _GUESSES]):  # they have not said how it came about: then what stood on the board counts, and not how they may have felt or how far they may have looked
        e = ERRORS[max(board, key=d.scores.get)]
    about = [t for t in hints.usable(tuple(e["about_you"]), set(flags)) if set(re.findall(r"\{(\w+)\}", t.lower())) <= set(fill or {})]
    about = pick([hints.fill(t, fill or {}) for t in about])
    habits = hints.usable(tuple(e["habit"]), set(flags))
    habit = d.habit or pick([t for t in habits if not _nouns(t) & _nouns(about)] or habits)  # "You had no plan there. No plan? Look for..."
    text = f"{about} {habit}" if d.clear else habit
    return Fact("how", "habit", text, 1, data={"family": d.family, "error": e["id"], "habit": habit, "about": about, "clear": d.clear, "why": [w for x, _, w in d.why if x == e["id"]]})
