"""A scene is what is happening at the desk right now. The room keeps a stack of them; the top one gets the input."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import chess

from luft.board.model import Fact, Names

if TYPE_CHECKING:
    from luft.room import Room


@dataclass
class View:
    """The board as the student should see it."""

    board: chess.Board
    you: chess.Color
    movable: str | None = None  # "white", "black", "both" or None
    frame: str = "game"  # game, whatif, simple, puzzle
    caption: str = ""
    last: chess.Move | None = None


@dataclass
class Button:
    name: str
    label: str
    kind: str = "quiet"  # primary or quiet
    args: dict = field(default_factory=dict)


class Scene:
    name = "lobby"
    kind = ""  # for transcripts: a scene may want to be told apart from others of the same name
    heading = ""  # what the conversation is called when somebody reads it later

    on_board = True  # is there a position that a question can be about?
    pointed: Fact | None = None  # the hint she gave them then
    answer: tuple[tuple[int, ...], Fact, bool] | None = None  # the squares that hint is about, what would happen there, and whether it is the student who would do it
    asked: tuple[str, int] | None = None  # the position in which they last asked for the threat, and how far she went

    def __init__(self, room: Room):
        self.room = room

    async def enter(self) -> None: ...
    async def resume(self, result: dict) -> None: ...
    async def leave(self) -> None: ...
    async def on_move(self, move: chess.Move, ms: int) -> None: ...
    async def on_say(self, text: str) -> None: ...
    async def on_act(self, name: str, args: dict) -> bool:
        """True when the scene has dealt with it."""
        return False

    def view(self) -> View:
        return View(chess.Board(), chess.WHITE)

    async def on_refused(self, a: chess.Square, b: chess.Square) -> None:
        """They tried to put a piece where it may not go. If there is a reason, say it: a pin is worth knowing about."""
        from luft.board.facts import refused
        from luft.tutor.speak import Brief

        board = self.view().board
        why = refused(board, a, b, self.names)
        if why and self.room.refused != (key := (board.fen(), a, b)):
            self.room.refused = key
            await self.room.tell(Brief(act="refused", job="", by_hand=True, facts=(why,), names=self.names, now=board, fallback=(why.text,)))
            await self.room.show()

    def buttons(self) -> list[Button]:
        return []

    def extra(self) -> dict:
        """More keys for the `state` message."""
        return {}

    def held_back(self) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
        """What the student has been told about this position, and what they are still to find out by themselves."""
        return (), ()

    async def prepare(self) -> None:
        """Before a question about the board is answered: find out what must not be given away."""

    def rephrase(self) -> str:
        """What she has just asked or said, in other words, for somebody who did not get it. Empty when there is nothing to say again."""
        return ""

    def answer_to_it(self) -> Fact | None:
        """What the other side does about the move they have just tried, when they have seen it already."""
        return None

    def overlays(self) -> dict:
        """What is drawn on the board without being asked. Nothing, unless a scene says otherwise."""
        return {"threats": [], "weak": [], "strength": 0, "after": 0}

    @property
    def names(self) -> Names:
        return Names(self.view().you)

    @property
    def game_id(self) -> int | None:
        return None


# -- drawing: facts to cues. Everything Maren draws comes from a checked fact. ---------------------------------------------


def arrow(a: chess.Square, b: chess.Square, tone: str = "idea") -> dict:
    return {"do": "arrow", "from": chess.square_name(a), "to": chess.square_name(b), "tone": tone}


def ring(squares, tone: str = "idea") -> dict:
    return {"do": "ring", "squares": [chess.square_name(s) for s in squares], "tone": tone}


def play(board: chess.Board, move: chess.Move) -> dict:
    """Slide `move` on the board; `board` is the position before it."""
    after = board.copy(stack=False)
    after.push(move)
    return {"do": "play", "uci": move.uci(), "fen": after.fen()}


def place(board: chess.Board, frame: str, caption: str = "") -> dict:
    return {"do": "set", "fen": board.fen(), "frame": frame, "caption": caption}


CLEAR = {"do": "clear"}


def draw(facts) -> list[dict]:
    cues: list[dict] = []
    for f in facts:
        cues += [arrow(a, b, f.tone) for a, b in f.arrows]
        if f.squares:
            cues.append(ring(f.squares, f.tone))
    return cues


def ladder(facts: list[Fact], level: int) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
    """Split a hint ladder: what may be used at this level, and what must stay secret."""
    return tuple(f for f in facts if f.reveals <= level), tuple(f for f in facts if f.reveals > level)
