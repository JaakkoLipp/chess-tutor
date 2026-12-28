"""Between things: Maren is there, nothing is on the board that matters."""

from __future__ import annotations

import chess

from luft.board.model import Fact
from luft.lessons import cards, plan
from luft.opponents.roster import EVERYONE
from luft.scenes import talk
from luft.scenes.base import Scene, View
from luft.store import memory
from luft.tutor.speak import Brief

AWAY = 3  # hours after which coming back deserves a hello


class Lobby(Scene):
    name = "lobby"
    on_board = False

    def view(self) -> View:
        return View(chess.Board(), chess.WHITE)

    async def enter(self) -> None:
        await self.room.show()

    def greeting(self) -> Brief | None:
        """What she says when the student comes in. Nothing if they were here a moment ago: then the talk just goes on."""
        s = self.room.store
        last = s.value("select max(at) from said")
        if last and last > s.stamp(hours=-AWAY):
            return None
        games = s.value("select count(*) from games where result is not null")
        waiting = cards.waiting(s)
        facts, memories = [], []
        if waiting:
            facts.append(Fact("due", "due", f"{waiting} of your own positions {'is' if waiting == 1 else 'are'} waiting to be looked at again.", 0))
        if games:
            memories += memory.notes(s, "takeaway", 1)
            last = s.row("select foe from games where result is not null order by id desc limit 1")
            memories += [m for m in [memory.record(s, last["foe"])] if m]
        name = self.room.settings["name"]
        if not games and not s.value("select count(*) from lessons"):
            job = f"The student has just sat down at your table for the first time.{f' Their name is {name}.' if name else ''} Say who you are in half a sentence and ask what made them come. No list of features."
            fallback = ("I am Maren. Sit down, the board is set. What brings you here?",)
        else:
            job = f"The student is back.{f' Their name is {name}.' if name else ''} One or two short lines to pick up where you left off, using at most one fact or memory. No generic welcome."
            fallback = ("There you are. The board is set.",)
        return Brief(act="hello", facts=tuple(facts), memories=tuple(memories), ask=None, words=28, lines=2, job=job, fallback=fallback)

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
