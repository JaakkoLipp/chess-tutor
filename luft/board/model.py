"""The shared vocabulary of the truth layer.

Stockfish decides what is true, code in luft/board turns that into the small objects below, and nothing the tutor says
about a position may come from anywhere else.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import chess

VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
MATE_GAIN = 100

# Every tactic the app knows. The text is what the idea means, in words an 800-rated player uses.
IDEAS = {
    "loose": "a piece without enough protection",
    "fork": "one piece attacks two things at once",
    "pin": "a piece cannot move, or cannot do its job, because something bigger stands behind it",
    "skewer": "the bigger piece in front has to step aside and the one behind it falls",
    "backrank": "the king is stuck behind its own pawns and gets mated along the edge",
    "mate": "the king runs out of squares",
    "discovered": "one piece steps away and the piece behind it strikes",
    "trapped": "a piece has no safe square left",
    "defender": "the piece that holds everything together is taken or pulled away",
    "promotion": "a pawn cannot be stopped from becoming a queen",
    "quiet": "no tactic, only a better or worse place for the pieces",
}

# How our ideas line up with the tags in the Lichess puzzle database.
LICHESS_TAGS = {
    "loose": {"hangingPiece"},
    "fork": {"fork"},
    "pin": {"pin"},
    "skewer": {"skewer"},
    "backrank": {"backRankMate"},
    "mate": {"mate", "mateIn1", "mateIn2", "mateIn3", "mateIn4", "mateIn5", "smotheredMate", "hookMate", "arabianMate", "anastasiaMate", "bodenMate", "dovetailMate", "doubleBishopMate"},
    "discovered": {"discoveredAttack", "doubleCheck"},
    "trapped": {"trappedPiece"},
    "defender": {"deflection", "attraction", "overloading", "capturingDefender", "interference"},
    "promotion": {"promotion", "advancedPawn", "underPromotion"},
    "quiet": {"quietMove"},
}


def win_chance(cp: int | None, mate: int | None = None) -> float:
    """Lichess win percentage (0-100) for the side the score belongs to."""
    if mate is not None:
        return 100.0 if mate > 0 else 0.0
    cp = max(-1000, min(1000, cp or 0))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


@dataclass(frozen=True)
class Line:
    """One engine line. Scores are from the view of the side to move at the start of the line."""

    moves: tuple[chess.Move, ...]
    cp: int | None = None
    mate: int | None = None  # moves until mate, negative when being mated

    @property
    def win(self) -> float:
        return win_chance(self.cp, self.mate)


@dataclass(frozen=True)
class Idea:
    """What makes a line work."""

    id: str  # a key of IDEAS
    ply: int = 0  # index in the line of the move that carries the idea
    by: chess.Square | None = None  # where the piece that does it stands after that move
    targets: tuple[chess.Square, ...] = ()  # what it hits
    gain: int = 0  # material the line wins, in pawns; MATE_GAIN for mate


@dataclass(frozen=True)
class Verdict:
    """Everything the engine and the motif code can say about one move."""

    board: chess.Board  # the position before the move
    move: chess.Move
    win_before: float  # the mover's chance with the best move
    win_after: float  # the mover's chance after the move that was played
    label: str  # best, good, inaccuracy, mistake, blunder
    best: tuple[Line, ...]  # the engine's top lines in `board`, best first
    reply: Line  # the opponent's best answer to `move`, and how it goes on
    idea: Idea  # what the opponent gets (kind "allowed") or what the mover walked past (kind "missed")
    kind: str = "allowed"
    standing: Idea | None = None  # the threat was already there before the move, and the move ignored it
    plain: str = ""  # for a mistake without a tactic: which plain reason there is (luft/board/plans.py)

    @property
    def drop(self) -> float:
        return max(0.0, self.win_before - self.win_after)

    @property
    def is_mistake(self) -> bool:
        return self.label in ("mistake", "blunder")


@dataclass(frozen=True)
class Names:
    """Who is who in a sentence. The student is always "you"."""

    you: chess.Color
    foe: str = "your opponent"
    he: str = "they"
    him: str = "them"
    his: str = "their"

    @classmethod
    def colours(cls, you: chess.Color) -> Names:
        """For puzzles, where the other side has no name."""
        return cls(you, "Black" if you == chess.WHITE else "White")

    def owner(self, colour: chess.Color) -> str:
        """'your' or 'Rosa's'."""
        if colour == self.you:
            return "your"
        return "your opponent's" if self.foe == "your opponent" else f"{self.foe}'s"


@dataclass(frozen=True)
class Fact:
    """One short true sentence and the data that proves it."""

    id: str
    kind: str  # move, time, idea, danger, piece, answer, line, count, better, people, memory, habit, goal, ...
    text: str  # plain and true; also what the tutor falls back to when there is no LLM
    reveals: int = 0  # 0 harmless ... 4 the answer; see docs/ARCHITECTURE.md
    fen: str = ""  # the position it is true in
    squares: tuple[chess.Square, ...] = ()  # ring these when the fact is said
    arrows: tuple[tuple[chess.Square, chess.Square], ...] = ()
    tone: str = "idea"  # idea, danger, good, you
    data: dict = field(default_factory=dict, hash=False, compare=False)
