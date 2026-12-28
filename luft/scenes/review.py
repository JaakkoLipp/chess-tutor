"""The talk after the game: one sentence about it, then the two or three moments that decided it, each as a conversation."""

from __future__ import annotations

import json

import chess

from luft.board import words
from luft.board.judge import judge
from luft.board.model import Fact, Names
from luft.opponents.roster import EVERYONE
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, place
from luft.scenes.moment import Moment
from luft.store import memory
from luft.store.memory import number
from luft.tutor.speak import Brief

MOST = 3


class Review(Scene):
    name = "review"

    def __init__(self, room, game: int):
        super().__init__(room)
        s = room.store
        self.g = s.row("select * from games where id=?", game)
        p = EVERYONE[self.g["foe"]]
        self.you = self.g["you"] == "white"
        self.who = Names(self.you, p.name, p.he, p.him, p.his)
        self.moves = [chess.Move.from_uci(u) for u in json.loads(self.g["moves"])]
        rows = s.rows("select * from mistakes where game=? order by (win_before - win_after) desc", game)
        open_ = [r for r in rows if not (r["told"] and r["solved"])][:MOST]
        self.moments = sorted(open_, key=lambda r: r["ply"])
        self.all = rows
        self.good = next((x for x in reversed(s.get("good", [])) if x["game"] == game), None)
        self.at, self.ply, self.over = -1, len(self.moves), False

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def names(self) -> Names:
        return self.who

    @property
    def game_id(self) -> int | None:
        return self.g["id"]

    def board_at(self, ply: int) -> chess.Board:
        b = chess.Board(self.g["start_fen"]) if self.g["start_fen"] else chess.Board()
        for m in self.moves[:ply]:
            b.push(m)
        return b

    def view(self) -> View:
        return View(self.board_at(self.ply), self.you)

    def buttons(self) -> list[Button]:
        if self.over or not self.moments:
            return [Button("rematch", "Play again", "primary"), Button("leave", "Leave")]
        return [Button("next", "Show me" if self.at < 0 else "Next moment", "primary"), Button("leave", "Leave it for today")]

    def extra(self) -> dict:
        b, moves = self.board_at(0), []
        for m in self.moves:
            moves.append({"san": b.san(m), "uci": m.uci()})
            b.push(m)
            moves[-1]["fen"] = b.fen()
        p = EVERYONE[self.g["foe"]]
        return {"game": {"id": self.g["id"], "you": self.g["you"], "moves": moves, "result": self.g["result"], "reason": self.g["reason"], "start": self.g["start_fen"],
                         "foe": {"id": p.id, "name": p.name, "rating": self.g["foe_rating"], "job": p.job, "line": p.line, "visitor": p.visitor}},
                "review": {"curve": json.loads(self.g["curve"]), "ply": self.ply, "moments": [{"ply": r["ply"], "solved": bool(r["solved"]), "id": r["id"]} for r in self.all], "good": self.good["ply"] if self.good else None}}

    # -- the talk ---------------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        n = len(self.moments)
        facts = [Fact("result", "result", {"won": f"You won against {self.who.foe}.", "lost": f"{self.who.foe} won.", "drawn": "The game was drawn."}[self.g["result"]], 0)]
        if self.all:
            turn = max(self.all, key=lambda r: r["win_before"] - r["win_after"])
            facts.append(Fact("turn", "moment", f"The biggest change came with your move number {chess.Board(turn['fen']).fullmove_number}.", 0, data={"ply": turn["ply"]}))
        if n:
            facts.append(Fact("count", "moment", f"There {'is one moment' if n == 1 else f'are {number(n)} moments'} you want to look at together.", 0))
        job = "You sit down with them after the game. One sentence about how it went, from the facts, then say how many moments you would like to look at. No list, no judgement of the whole game." if n else "You sit down with them after the game. There was nothing in it that needs talking about. Say so, plainly."
        await self.room.show()
        await self.room.tell(Brief(act="review", facts=tuple(facts), ask=None, words=30, lines=2, names=self.who, now=self.board_at(self.ply), job=job, fallback=(" ".join(f.text for f in facts),)))
        await self.room.show()

    async def _go_on(self) -> None:
        self.at += 1
        if self.at < len(self.moments):
            r = self.moments[self.at]
            self.ply = r["ply"] - self.board_at(0).ply() + 1
            before, move = self.board_at(self.ply - 1), chess.Move.from_uci(r["played"])
            await self.room.show()
            v = await judge(self.room.analyst, before, move)
            if v.drop < 5:  # a closer look has changed the verdict: then there is nothing to talk about
                return await self._go_on()
            return await self.room.push(Moment(self.room, v, self.who, ms=r["ms"], game=self.g["id"], source="review", row=r["id"]))
        await self._end()

    async def _end(self) -> None:
        self.over = True
        s = self.room.store
        facts, job, cues, now = [], "The talk is over. One dry, friendly sentence to end on.", [[CLEAR]], self.board_at(self.ply)
        if self.good:
            self.ply = self.good["ply"] - self.board_at(0).ply() + 1
            now, before = self.board_at(self.ply), self.board_at(self.ply - 1)
            facts.append(Fact("good", "move", f"Your move number {before.fullmove_number}, {words.say(before, self.moves[self.ply - 1])}, was the one the position needed, and about {number(max(1, round(self.good['share'] / 10)))} in ten at your level find it.", 0, now.fen(), data=self.good))
            job, cues = "The talk is nearly over. End with the one move of theirs that you wrote down because it was good, from the fact. Then stop.", [[CLEAR, place(now, "game")]]
        elif keep := memory.notes(s, "takeaway", 1):
            job = "The talk is over. End with the sentence they took from it, from the memory, and stop."
            await self.room.tell(Brief(act="review_end", angle="end", memories=tuple(keep), ask=False, words=26, names=self.who, now=now, job=job, fallback=("That is enough for one game.",)))
            return await self.room.show()
        await self.room.tell(Brief(act="review_end", angle="end", facts=tuple(facts), ask=False, words=34, lines=2, names=self.who, now=now, job=job, praise="it was a hard move that the position needed" if facts else "", fallback=(facts[0].text if facts else "That is enough for one game.",)), cues=cues)
        await self.room.show()

    async def resume(self, result: dict) -> None:
        if "solved" in result:
            return await self._go_on()
        await self.room.show()

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are talking about a finished game with their tutor.", self.board_at(self.ply))
        if heard.intent == "play_on" or (heard.intent in ("answers", "chat") and len(text.split()) <= 3 and not self.over):
            return await self._go_on()
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "next":
                await self._go_on()
            case "goto":
                self.ply = max(0, min(len(self.moves), int(args.get("ply", 0))))
                await self.room.show()
            case "rematch":
                from luft.scenes.game import Game

                await self.room.go(Game(self.room, self.g["foe"], not self.you))
            case "leave":
                await self.room.home()
            case _:
                return False
        return True
