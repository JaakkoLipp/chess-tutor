""""Why not this move?" She plays the idea out on the board, says what comes of it, and puts everything back.

The student can go on trying moves for either side as long as they like; every move gets the best answer and a true word.
"""

from __future__ import annotations

import chess

from luft.board import words
from luft.board.facts import line_facts
from luft.board.judge import judge
from luft.board.model import Fact, Line, Names
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, place, play
from luft.tutor.speak import Brief


class Explore(Scene):
    name = "explore"

    def __init__(self, room, board: chess.Board, move: chess.Move | None, names: Names, game: int | None = None):
        super().__init__(room)
        self.start, self.first, self.who, self.game = board.copy(), move, names, game
        self.tried = 0

    @property
    def names(self) -> Names:
        return self.who

    @property
    def game_id(self) -> int | None:
        return self.game

    def view(self) -> View:
        return View(self.start, self.who.you, chess.COLOR_NAMES[self.start.turn], "whatif", "What if. Nothing here counts.")

    def buttons(self) -> list[Button]:
        return [Button("back", "Back", "primary")]

    async def enter(self) -> None:
        if self.first:
            return await self.play_out(self.first)
        await self.room.tell(Brief(act="which", ask=True, words=16, names=self.who, now=self.start, job="They want to try another move but have not said which. Ask them to play it on the board.",
                                   fallback=("Show me: which move do you mean?", "Put it on the board. Which one?")))
        await self.room.show()

    async def play_out(self, move: chess.Move, heard: str = "") -> None:
        """Their move, the best answer, and what is left when the dust has settled."""
        self.tried += 1
        await self.room.look("thinking", True)
        v = await judge(self.room.analyst, self.start, move)
        after = self.start.copy()
        after.push(move)
        own = words.say(self.start, move, self.who)
        first = Fact("idea", "line", f"You play {words.say(self.start, move)}." if self.start.turn == self.who.you else f"{own[:1].upper()}{own[1:]}.", 0, after.fen(), data={"move": move.uci()})
        fine = not v.is_mistake
        depth = 2 if fine else min(6, max(2, v.idea.ply + 2 if v.kind == "allowed" else 3))
        steps = [first]
        if v.reply.moves:
            steps += line_facts(after, Line(v.reply.moves[:depth], v.reply.cp, v.reply.mate), self.who)
        cues, boards, board = [], [], self.start
        for f in steps:
            beat = [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            boards.append(board)
        verdict = Fact("verdict", "verdict", "That works. The move is fine." if fine else "So the move costs something.", 0, data={"drop": v.drop})
        await self.room.tell(Brief(act="explore", angle="tell", steps=(*steps, verdict), facts=(*steps, verdict), ask=False, words=20, names=self.who, now=self.start, before=self.start,
                                   after=(*boards, board), heard=heard, job="They asked about this move. Play it out on the board and tell them what happens, one move at a time. End with the honest verdict."),
                             cues=[*cues, [{"do": "wait", "ms": 700}, CLEAR, place(self.start, "whatif")]])
        self.room.face, self.room.busy = "calm", False
        await self.room.show()

    async def on_move(self, move: chess.Move, ms: int) -> None:
        await self.play_out(move)

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are trying out moves on the board; nothing counts.", self.start)
        for m in heard.mentions:
            for move in (*m.own_moves, *m.foe_moves):
                if move in self.start.legal_moves:
                    return await self.play_out(move, text)
        if heard.intent in ("play_on", "takeback"):
            return await self.room.pop()
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        if name != "back":
            return False
        await self.room.pop()
        return True

    async def resume(self, result: dict) -> None:
        await self.room.show()
