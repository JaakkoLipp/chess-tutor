"""Between things: Maren is there, nothing is on the board that matters."""

from __future__ import annotations

import chess

from luft.board import lookup
from luft.lessons import plan, skills
from luft.opponents.roster import EVERYONE
from luft.scenes import asked, talk
from luft.scenes.base import Scene, View
from luft.store import memory
from luft.tutor import glossary, greet
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief


class Lobby(Scene):
    name = "lobby"
    on_board = False
    offered = False  # the first lesson, to somebody new

    def view(self) -> View:
        return View(chess.Board(), chess.WHITE)

    async def enter(self) -> None:
        await self.room.show()

    def greeting(self) -> Brief | None:
        return greet.hello(self.room)

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are sitting down with their tutor; no game is running.")
        if memory.stranger(self.room.store) and (kind := self._about_them(heard)):
            return await self._first_words(heard, kind)
        await talk.reply(self, heard)

    @staticmethod
    def _about_them(heard: Heard) -> str:
        """Somebody new says what they want, or how their games go. Which of the two, or neither."""
        if len(heard.text.split()) < 4 or lookup.INVERTED.search(heard.text) or glossary.about_her(heard.text):
            return ""
        how = heard.about_me or skills.all_named(heard.text) or talk.HOW_I_LOSE.search(heard.text)
        return "goal" if heard.intent == "goal" or heard.goal and not how else "about" if how else ""

    async def _first_words(self, heard: Heard, kind: str) -> None:
        """She keeps what they say, so that the first lesson does not ask for it again, and offers that lesson once."""
        memory.keep(self.room.store, kind, (heard.goal if kind == "goal" else heard.about_me) or heard.text.strip(), "said")
        await talk.take_up(self, heard, "They have told you what they want from their chess." if kind == "goal" else "You have only just met, and they have told you something about their chess.")
        if not self.offered:
            self.offered = True
            await asked.say(self, "offer", asked.line(self, "first_lesson"))
        self.room.offer = "start_lesson", {}
        await self.room.show()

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
