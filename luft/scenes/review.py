"""The talk after the game: one sentence about it, then the two or three moments that decided it, each as a conversation."""

from __future__ import annotations

import json
import re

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
from luft.tutor import compose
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
        rows = sorted(memory.moments(s, game), key=lambda r: r["win_after"] - r["win_before"])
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

    def _line(self, kind: str, **words_: str) -> str:
        return compose.pick(compose.lines(kind, foe=self.who.foe, **words_), self.room.store.recent(n=80), self.room.rng)

    async def _tell(self, act: str, text: str, facts: tuple[Fact, ...] = (), cues: list | None = None, now: chess.Board | None = None) -> None:
        await self.room.tell(Brief(act=act, job="", by_hand=True, facts=facts, names=self.who, now=now or self.board_at(self.ply), fallback=(text,)), cues=cues)
        await self.room.show()

    async def enter(self) -> None:
        """She has her moments, but she asks first which ones the student has."""
        n = len(self.moments)
        await self.room.show()
        if not n:
            return await self._tell("review", self._line("talked" if any(r["told"] for r in self.all) else "no_notes"))
        text = compose.moments(n, number(n), self.room.store.recent(n=40), self.room.rng)
        await self._tell("review", f"{text}\n{self._line('where_turned')}", (Fact("count", "moment", text, 0),))

    def _theirs(self, text: str) -> dict | None:
        """The moment they have in mind, if it is one of hers: by its number, or by the move they name."""
        for r in self.moments:
            before = chess.Board(r["fen"])
            n = before.fullmove_number
            if re.search(rf"\bmove (?:number )?(?:{n}|{number(n)})\b", text, re.I):
                return r
            named = {m for x in words.read_moves(text, before) if len(x.own_moves) <= 2 for m in x.own_moves}
            if named & {chess.Move.from_uci(u) for u in (r["played"], r["better"]) if u}:
                return r
        return None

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
        """The last word belongs to something the student did or said."""
        self.over = True
        if self.good:
            self.ply = self.good["ply"] - self.board_at(0).ply() + 1
            now, before = self.board_at(self.ply), self.board_at(self.ply - 1)
            text = self._line("good_move", n=str(before.fullmove_number), move=words.say(before, self.moves[self.ply - 1]))
            tens = round(self.good["share"] / 10)
            text += " " + ("Not one in ten at your level plays it there." if tens < 1 else f"About {number(tens)} in ten at your level {'plays' if tens == 1 else 'play'} it there.")
            return await self._tell("review_end", text, (Fact("good", "move", text, 0, now.fen(), data=self.good),), [[CLEAR, place(now, "game")]], now)
        # What they have only just said does not have to be read back to them.
        rows = self.room.store.rows("select n.id, n.text from notes n join mistakes m on n.source = 'mistake ' || m.id where n.kind = 'takeaway' and m.game = ? order by n.id desc", self.g["id"])
        newest = self.room.store.value("select max(id) from notes where kind = 'takeaway'")
        keep = next((r for r in rows if r["id"] != newest), None)
        await self._tell("review_end", self._line("takeaway", words=keep["text"].rstrip(".")) if keep else self._line("review_end"), cues=[[CLEAR]])

    async def resume(self, result: dict) -> None:
        if "solved" in result:
            return await self._go_on()
        await self.room.show()

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are talking about a finished game with their tutor.", self.board_at(self.ply))
        if self.at < 0 and self.moments and heard.intent not in ("question", "quiet", "goal", "why_not"):
            if theirs := self._theirs(text):
                self.moments.remove(theirs)
                self.moments.insert(0, theirs)
            if heard.intent != "play_on":
                await self._tell("review_answer", self._line("mine_too" if theirs else "others"))
            return await self._go_on()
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
