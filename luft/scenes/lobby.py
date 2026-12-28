"""Between things: Maren is there, nothing is on the board that matters."""

from __future__ import annotations

import chess

from luft.lessons import plan
from luft.opponents.roster import EVERYONE
from luft.scenes import talk
from luft.scenes.base import Scene, View
from luft.tutor import greet
from luft.tutor.speak import Brief


class Lobby(Scene):
    name = "lobby"
    on_board = False

    def view(self) -> View:
        return View(chess.Board(), chess.WHITE)

    async def enter(self) -> None:
        await self.room.show()

    def greeting(self) -> Brief | None:
        return greet.hello(self.room)

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are sitting down with their tutor; no game is running.")
        await talk.reply(self, heard)

    async def on_act(self, name: str, args: dict) -> bool:
        from luft.scenes.cards import Cards
        from luft.scenes.game import Game
        from luft.scenes.lesson import Lesson
        from luft.scenes.review import Review

        match name:
            case "start_game":
                foe = args.get("opponent") or "rosa"
                if foe not in EVERYONE:
                    return True
                colour = {"white": chess.WHITE, "black": chess.BLACK}.get(args.get("color"), self.room.rng.random() < 0.5)
                await self.room.go(Game.against(self.room, foe, colour))
            case "continue_game":
                if game := Game.again(self.room, int(args.get("game") or 0)):
                    await self.room.go(game)
            case "start_cards":
                await self.room.go(Cards.theme(self.room, args["skill"]) if args.get("skill") in plan.GOALS else Cards.due(self.room))
            case "start_lesson":
                await self.room.go(Lesson(self.room))
            case "start_review":
                if self.room.store.row("select id from games where id=? and result is not null and moves != '[]'", int(args.get("game") or 0)):
                    await self.room.go(Review(self.room, int(args["game"])))
            case "leave":
                await self.room.home()
            case _:
                return False
        return True

    async def resume(self, result: dict) -> None:
        await self.room.show()
