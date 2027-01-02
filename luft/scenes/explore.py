""""Why not this move?" She plays the idea out on the board, says what comes of it, and puts everything back.

The student can go on trying moves for either side as long as they like; every move gets the best answer and a true word.
"""

from __future__ import annotations

import re
from dataclasses import replace

import chess

from luft.board import words
from luft.board.facts import line_facts, mistake_facts, point
from luft.board.judge import follow, judge
from luft.board.model import VALUE, Fact, Names, Verdict
from luft.scenes import asked, talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, place, play
from luft.tutor import compose
from luft.tutor.speak import Brief


class Explore(Scene):
    name = "explore"

    def __init__(self, room, board: chess.Board, move: chess.Move | None, names: Names, game: int | None = None):
        super().__init__(room)
        self.start, self.first, self.who, self.game = board.copy(), move, names, game
        self.tried = 0
        self.after: chess.Board | None = None  # what their last idea led to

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
        await self.room.tell(Brief(act="which", job="", by_hand=True, names=self.who, now=self.start, fallback=compose.LINES["play_it_out"]))
        await self.room.show()

    async def play_out(self, move: chess.Move, heard: str = "") -> None:
        """Their move, the best answer, and what is left when the dust has settled."""
        self.tried += 1
        await self.room.look("thinking", True)
        v = await judge(self.room.analyst, self.start, move)
        after = self.start.copy()
        after.push(move)
        self.after = after
        v, again = await self._same_blow(v, after)
        foe_too = self.start.turn != self.who.you
        own = words.say(self.start, move, self.who if foe_too else None)
        first = Fact("idea", "line", f"{own[:1].upper()}{own[1:]}." if foe_too else f"You castle{own.removeprefix('castles')}." if own.startswith("castles") else f"You play {own}.", 0, after.fen(), data={"move": move.uci()})
        if not foe_too and not v.is_mistake and (aim := point(self.start, move, self.who)):
            first = Fact("idea", "line", f"{first.text} {aim.text.split('. ', 1)[1]}", 0, after.fen(), arrows=aim.arrows, tone="you", data=first.data)
        steps = line_facts(after, v.reply, self.who, since=self.start) if v.reply.moves else []
        if again and steps:
            steps[0] = replace(steps[0], text=re.sub(r"\b(takes|goes)\b", r"still \1", steps[0].text, count=1))
        count = steps[-1] if steps and steps[-1].kind == "count" else None
        hurts = v.is_mistake and count is not None and (bool(count.data["lost"]) or "mate" in str(count.data["proof"]) or count.data["mate"])
        if hurts:
            self.room.played_out.add((self.start.fen(), move.uci()))
            await self._costly([first, *steps], v)
        else:
            await self._harmless(v, first, steps[:1], after, count if count and count.data["lost"] and not count.data["got"] else None)
        self.room.face, self.room.busy = "calm", False
        await self.room.show()

    async def _same_blow(self, v: Verdict, after: chess.Board) -> tuple[Verdict, bool]:
        """The answer that has just been the trouble with their first move, when this move does nothing about it either. And is it that one?"""
        old = next((s.v for s in reversed(self.room.stack) if s.name == "moment" and s.v.kind == "allowed" and s.v.board.fen() == self.start.fen()), None)
        blow = old.reply.moves[0] if old and old.reply.moves else None
        if not v.is_mistake or blow is None or blow not in after.legal_moves or v.reply.moves and v.reply.moves[0] == blow:
            return v, bool(v.is_mistake and blow and v.reply.moves and v.reply.moves[0] == blow)
        line = await follow(self.room.analyst, after, (await self.room.analyst.lines(after, 1, only=(blow,)))[0])
        return (replace(v, reply=line), True) if line.win >= v.reply.win - 8 else (v, False)

    def _verdict(self, v: Verdict) -> str:
        """An honest word about a move that loses nothing at once."""
        if v.move == v.best[0].moves[0]:
            return self.room.pick(compose.BEST)
        if not v.is_mistake:
            return self.room.pick(compose.PLAYABLE if v.win_after >= 30 or v.drop >= 5 else compose.LINES["no_better"])
        return compose.walks_past(self.room.pick, v, self.who.foe) if v.kind == "missed" else self.room.pick(compose.SLOWLY)

    async def _harmless(self, v: Verdict, first: Fact, reply: list[Fact], after: chess.Board, cost: Fact | None) -> None:
        """No worse than other moves: one likely answer and a plain word are enough. When it costs something all the same, that is said."""
        verdict = Fact("verdict", "verdict", self._verdict(v), 0, data={"drop": v.drop})
        if cost and not v.is_mistake and reply and (back := self._takes_back(after, v.reply.moves[0])):
            verdict = Fact("verdict", "verdict", f"{back} {verdict.text}", 0, after.fen(), data={"drop": v.drop})
        elif v.move == v.best[0].moves[0] and v.reply.moves and VALUE.get(after.piece_type_at(v.reply.moves[0].to_square), 0) >= 3 and not cost:  # "why can the king not just take it?" It can, and something falls all the same
            verdict = Fact("verdict", "verdict", self.room.pick(compose.LINES["best_and_yet"]), 0, data={"drop": v.drop})
        elif cost and not v.is_mistake:
            verdict = Fact("verdict", "verdict", f"{cost.text} {self.room.pick(compose.LINES['no_better' if v.drop < 5 else 'a_bit_better_there'])}", 0, after.fen(), data={"drop": v.drop, "proof": cost.data["proof"]})
        cue = [CLEAR, play(self.start, v.move), *draw([first])]
        if reply:
            cue += [{"do": "wait", "ms": 1400 if first.arrows else 500}, CLEAR, play(after, v.reply.moves[0]), *draw(reply)]
        told = f"{first.text} {reply[0].text}" if reply else first.text
        await self.room.tell(Brief(act="explore", job="", by_hand=True, facts=(first, *reply, verdict), names=self.who, now=self.start, before=self.start, after=(after,), fallback=(f"{told}\n{verdict.text}",)),
                             cues=[cue, [{"do": "wait", "ms": 700}, CLEAR, place(self.start, "whatif")]])

    def _takes_back(self, after: chess.Board, reply: chess.Move) -> str:
        """What the line of the engine does not show: they could simply take back. Then nothing is gone yet."""
        if self.start.turn != self.who.you or not after.is_capture(reply):
            return ""
        end = after.copy(stack=False)
        end.push(reply)
        worth = VALUE[end.piece_type_at(reply.to_square)]
        by = [m for m in end.legal_moves if m.to_square == reply.to_square and (not end.is_attacked_by(not self.who.you, reply.to_square) or VALUE[end.piece_type_at(m.from_square)] <= worth)]
        return asked.line(self, "can_take_back", square=chess.square_name(reply.to_square)) if by else ""

    async def _costly(self, steps: list[Fact], v: Verdict) -> None:
        """Play it out until the damage is done. That answers "why not?" better than any verdict."""
        cues, boards, board = [], [], self.start
        for f in steps:
            beat = [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            boards.append(board)
        how = next((f for f in mistake_facts(v, self.who) if f.id == "cause"), None) if v.kind == "allowed" and self.start.turn == self.who.you else None
        verdict = Fact("verdict", "verdict", self.room.pick(how.data["ways"] if how else compose.THAT_IS_WHY), 0, data={"drop": v.drop})  # what made it possible says more than "that is why"
        await self.room.tell(Brief(act="explore", job="", by_hand=True, steps=(*steps, verdict), facts=(*steps, verdict), names=self.who, now=self.start, before=self.start, after=(*boards, board)),
                             cues=[*cues, [{"do": "wait", "ms": 700}, CLEAR, place(self.start, "whatif")]])

    async def on_move(self, move: chess.Move, ms: int) -> None:
        await self.play_out(move)

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are trying out moves on the board; nothing counts.", self.start, tried=self.after)
        if move := words.definite(heard.mentions, self.start):
            return await self.play_out(move, text)
        if heard.intent in ("play_on", "takeback"):
            return await self.room.pop()
        if heard.intent in ("hint", "tell_me", "no_idea") and self.start.turn == self.who.you:
            return await asked.think(self, self.start)
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        if name != "back":
            return False
        await self.room.pop()
        return True

    async def resume(self, result: dict) -> None:
        await self.room.show()
