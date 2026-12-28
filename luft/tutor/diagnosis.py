"""What went wrong in the student's head? Code decides, from three witnesses: the words, the board and the clock.

Four families, as the student asked for: a missed threat, a wrong calculation, a bad plan, a rushed move. Each witness adds
weight to one or more of them. When two are close, there is a question that tells them apart.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from luft.board.model import Verdict
from luft.tutor.listen import Heard

FAMILIES = {
    "missed_threat": "you did not look at what the other side could do",
    "wrong_calculation": "you looked at the reply, but the line did not go the way you counted it",
    "bad_plan": "the idea behind the move did not fit the position",
    "rushed_move": "the move came before the thinking",
}


@dataclass
class Diagnosis:
    scores: dict[str, float] = field(default_factory=lambda: dict.fromkeys(FAMILIES, 0.0))
    why: list[tuple[str, float, str]] = field(default_factory=list)

    def add(self, family: str, weight: float, why: str) -> None:
        self.scores[family] += weight
        self.why.append((family, weight, why))

    @property
    def ranked(self) -> list[tuple[str, float]]:
        return sorted(self.scores.items(), key=lambda x: -x[1])

    @property
    def family(self) -> str:
        return self.ranked[0][0]

    @property
    def lead(self) -> float:
        """How far ahead the first family is. Below 1.5 it is worth asking one more question."""
        first, second = self.ranked[:2]
        return first[1] - second[1]


def from_board(d: Diagnosis, v: Verdict, ms: int | None, usual_ms: int | None = None) -> None:
    """What the position and the clock suggest before the student has said anything. Weak on purpose: words weigh more."""
    if v.standing:
        d.add("missed_threat", 1.0, "the threat was already on the board")
    if v.idea.id == "quiet":
        d.add("bad_plan", 1.0, "no tactic, the move just makes the position worse")
    elif v.kind == "allowed":
        d.add("missed_threat", 0.5, "the reply is a direct blow")
    if v.board.is_capture(v.move) and v.kind == "allowed" and v.reply.moves and v.reply.moves[0].to_square == v.move.to_square:
        d.add("wrong_calculation", 0.8, "a capture that gets taken back")
    if ms is not None:
        quick = min(4000, 0.4 * usual_ms) if usual_ms else 3000
        if ms < quick:
            d.add("rushed_move", 1.2, f"{ms / 1000:.0f} seconds")
        elif ms > 20_000:
            d.add("rushed_move", -2.0, "a long think")


WITNESS = {  # kind of reason -> what it speaks for, and how loudly
    "hurry": ("rushed_move", 3.0),
    "not_looked": ("missed_threat", 3.0),
    "reply": ("wrong_calculation", 3.0),
    "count": ("wrong_calculation", 2.6),
    "plan": ("bad_plan", 2.6),
    "own_idea": ("missed_threat", 2.0),
}


def from_words(d: Diagnosis, h: Heard) -> None:
    """What the student says, quote by quote. The first reason counts in full, later ones less."""
    for place, (kind, quote) in enumerate(h.reasons.items()):
        family, weight = WITNESS[kind]
        d.add(family, weight * (1.0, 0.6, 0.3)[min(place, 2)], f'"{quote}"')
    if h.intent == "no_idea" and not h.reasons:
        d.add("rushed_move", 1.0, "cannot say why")


# Questions that separate two families. Plain, and none of them says that something is wrong.
BETWEEN: dict[frozenset, tuple[str, ...]] = {
    frozenset({"missed_threat", "wrong_calculation"}): (
        "When you had your hand on the piece, did you have an answer in mind for {foe}, or were you still with your own idea?",
        "What did you think {foe} would do about it?",
        "Did you follow it one move further, to the reply?"),
    frozenset({"missed_threat", "bad_plan"}): (
        "Which came first: the wish to put the piece there, or a look at what {foe} is up to?",
        "What were {foe}'s pieces doing while you were making that plan?",
        "Was there anything over on the other side that you checked before you went ahead?"),
    frozenset({"missed_threat", "rushed_move"}): (
        "How long was that one in your head before it was on the board?",
        "Did you get as far as the other side of the board, or did the hand go first?",
        "What did you check before you let go?"),
    frozenset({"wrong_calculation", "bad_plan"}): (
        "Was there a line of moves behind it, or more a feeling that the piece belongs there?",
        "Did you see actual moves, or a direction?",
        "What was the next move going to be, if {foe} did nothing?"),
    frozenset({"wrong_calculation", "rushed_move"}): (
        "Did you count it through, or did it look right at first sight?",
        "How far did you get with it in your head?",
        "Did you play it out, or trust it?"),
    frozenset({"bad_plan", "rushed_move"}): (
        "Was that a plan, or a move that needed making?",
        "Had you been thinking about that for a while, or did it just come?",
        "What was it going to lead to?"),
}


def question(d: Diagnosis) -> tuple[str, ...]:
    """What to ask when it is not clear yet which of the two leading families it is."""
    return BETWEEN[frozenset(name for name, _ in d.ranked[:2])]
