"""A lesson of about ten minutes: where we left off, one goal, practice, one sentence to keep, one small task.

The first one is different: it finds out who is sitting there. A word about what they want, a few positions, a short game,
and then what Maren saw: a level, two weak points and a plan.
"""

from __future__ import annotations

import chess

from luft.board.model import Fact
from luft.lessons import homework, level, plan, positions, skills
from luft.opponents.roster import REGULARS
from luft.scenes import talk
from luft.scenes.base import Button, Scene, View
from luft.store import memory
from luft.store.memory import number
from luft.tutor import compose
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief

FIRST = ("Hello", "A few positions", "A short game", "What I saw", "Something to take home")
LATER = ("Last time", "Today", "Practice", "In your words", "Something to take home")
LOOK_AT = ("loose", "fork", "mate", "backrank", "pin", "skewer")  # what the first lesson tests


class Lesson(Scene):
    name = "lesson"

    def __init__(self, room):
        super().__init__(room)
        s = room.store
        self.number = 1 + s.value("select count(*) from lessons where ended is not null")
        self.first = self.number == 1
        self.goal = None if self.first else plan.next_goal(s)
        self.at, self.stage, self.own_first = 0, "talk", True
        self.results: list[dict] = []
        self.asked = 0
        self.id = s.add("lessons", started=s.stamp(), number=self.number, goal=self.goal.skill if self.goal else None, why=self.goal.why.text if self.goal else None)

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def steps(self) -> tuple[str, ...]:
        return FIRST if self.first else LATER

    @property
    def step(self) -> int:
        """Where we are on the line above. In the first lesson the short game has its introduction in the same step."""
        return self.at - (self.first and self.at > 2)

    def view(self) -> View:
        return View(chess.Board(), chess.WHITE)

    def extra(self) -> dict:
        title = "The first lesson" if self.first else f"Lesson {self.number}"
        return {"lesson": {"title": title, "goal": self.goal.what[:1].upper() + self.goal.what[1:] if self.goal else "Getting to know your chess", "minutes": 10,
                           "steps": [{"label": x, "done": i < self.step or self.stage == "over", "now": i == self.step and self.stage != "over"} for i, x in enumerate(self.steps)]}}

    def buttons(self) -> list[Button]:
        match self.stage:
            case "talk":
                return [Button("next", "Go on", "primary")]
            case "choose":
                return [Button("choose", "From my own games", "primary", {"own": True}), Button("choose", "Something new", "primary", {"own": False})]
            case "ready":
                return [Button("next", "Go on" if self.at == 4 else "I am ready", "primary")]
            case "words":
                return [Button("next", "You say it")]
            case "over":
                return [Button("leave", "Until next time", "primary")]
        return []

    async def _say(self, act: str, job: str, *, facts=(), memories=(), ask=None, heard="", fallback=(), words=30, lines=2, angle="chat", praise="", **more) -> None:
        await self.room.tell(Brief(act=act, angle=angle, job=job, facts=tuple(facts), memories=tuple(memories), ask=ask, heard=heard, fallback=tuple(fallback) or (" ".join(f.text for f in facts) or "Go on.",), words=words, lines=lines, praise=praise, **more))
        await self.room.show()

    # -- the course of it -------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        self.room.working_on = set(plan.materials(self.goal.skill)) if self.goal else set()
        if self.first:
            return await self._say("lesson_hello", "This is the first lesson. Say in one short line that you would like to know them before you teach them anything. Then ask what they want from their chess.", ask=True,
                                   fallback=("Before I teach you anything I would like to know who is sitting here.\nWhat do you want from your chess?",))
        s = self.room.store
        facts, sentence, last = [], memory.notes(s, "takeaway", 1), memory.last_lesson(s)
        if task := homework.open_task(s):
            facts.append(homework.check(s, task))
        job = "Pick up where you left off, without a greeting formula. "
        if facts:
            job += "Say how the homework went, from the fact, without blame or applause. "
        job += "Then remind them of the sentence they took home and ask whether it came up since." if sentence else "Then ask what they noticed in their games since last time."
        await self._say("recap", job, facts=facts, memories=[*sentence, *([last] if last else [])], ask=True, fallback=("\n".join([*(f.text for f in facts), "What did you notice in your games since last time?"]),))

    async def _next(self, heard: str = "") -> None:
        self.at += 1
        await (self._first_step(heard) if self.first else self._later_step(heard))

    async def _later_step(self, heard: str = "") -> None:
        g = self.goal
        if self.at == 1:
            self.stage = "choose" if self._own() else "ready"
            today = Fact("goal", "goal", f"Today is about {g.what}.", 0)
            job = "Say what today is about and why, from the facts." + (" It is the same subject as last time, on purpose: one more round." if g.again else "")
            job += " Then let them choose: start with a position from their own games, or with something new." if self.stage == "choose" else " Then ask whether they are ready."
            await self._say("goal", job, facts=(today, g.why), memories=[last] if g.again and (last := memory.last_lesson(self.room.store)) else (), heard=heard, ask=None, fallback=(f"{today.text} {g.why.text}",))
        elif self.at == 2:
            await self._practice()
        elif self.at == 3:
            self.stage = "words"
            right, n = sum(r["right"] for r in self.results), len(self.results)
            facts = (Fact("score", "result", f"You solved {number(right)} of {number(n)} at the first try.", 0, data={"right": right, "total": n}),) if n else ()
            await self._say("own_words", "The practice is over. Say in passing how it went, from the fact. Then ask them to put today into one sentence of their own that starts with 'When' and says what they will do then. They are to say it, not you.", facts=facts, ask=None,
                            fallback=((facts[0].text if facts else "That was it for today.") + "\nNow you: one sentence, starting with 'When', about what you will do differently.",))
        elif self.at == 4:
            await self._home()

    async def _first_step(self, heard: str = "") -> None:
        from luft.scenes.cards import Cards
        from luft.scenes.game import Game

        room = self.room
        if self.at == 1:
            self.stage = "practice"
            await room.push(Cards(room, self._first_positions(), "A few positions", inside=self.id, quick=True))
        elif self.at == 2:
            self.stage = "ready"
            await self._say("short_game", "The positions are done. Now you would like to see them play: ten moves each against someone from the chess club. Tell them that you will mostly just watch, and ask whether they are ready.", ask=True,
                            fallback=("Now I would like to see you play. Ten moves each, against somebody from the club. I will mostly watch. Ready?",))
        elif self.at == 3:
            self.stage = "practice"
            foe = min(REGULARS, key=lambda p: abs(p.rating - room.rating))
            await room.push(Game(room, foe.id, chess.WHITE, lesson=self.id, limit=10))
        elif self.at == 4:
            await self._what_i_saw()
        elif self.at == 5:
            await self._home(heard)

    def _first_positions(self) -> list:
        """Eight positions: six with something in them, two calm ones, from easy to harder."""
        from luft.scenes.cards import Task

        s, out = self.room.store, []
        for i, skill in enumerate(LOOK_AT):
            for p in positions.themed(s, skill, 650 + 70 * i, 1):
                out.append(Task(p["fen"], "theme", skill, ref=p["id"], rating=p["rating"]))
        calm = [Task(p["fen"], "quiet", "quiet", ref=p["id"], rating=p["rating"]) for p in positions.quiet(s, 850, 2)]
        for place, task in zip((2, 5), calm, strict=False):
            out.insert(place, task)
        return out

    def _own(self) -> list[dict]:
        """The student's own unsolved positions for today's goal."""
        ideas = plan.materials(self.goal.skill)
        rows = self.room.store.rows("select c.*, m.game, m.at, m.played, m.reply, m.kind, g.foe, g.you from cards c join mistakes m on m.id = c.mistake left join games g on g.id = m.game order by c.due limit 60")
        return [r for r in rows if skills.BELONGS.get(r["idea"], r["idea"]) in {skills.BELONGS.get(i, i) for i in ideas} | {self.goal.skill}][:2]

    async def _practice(self) -> None:
        from luft.scenes import cards as scene

        self.stage = "practice"
        own = [scene.own(self.room.store, c) for c in self._own()]
        new = scene.fresh(self.room, self.goal.skill, 3 if own else 4)
        tasks = own + new if self.own_first else new + own
        if self.goal.skill != "planning":  # one without a trick somewhere in the middle, unannounced
            tasks[1 if len(tasks) < 2 else self.room.rng.randrange(1, len(tasks)):0] = scene.calm(self.room, 1)
        await self.room.push(scene.Cards(self.room, tasks, "Practice", inside=self.id))

    async def resume(self, result: dict) -> None:
        """Back from the positions or the short game."""
        if self.stage != "practice":
            return await self.room.show()
        self.results += result.get("done") or []
        await self._next()

    async def _what_i_saw(self) -> None:
        s = self.room.store
        lv = level.read(s)
        weak = plan.weak_points(s)
        self.goal = plan.next_goal(s)
        s.set("lessons", self.id, goal=self.goal.skill, why=self.goal.why.text)
        won = [r for r in self.results if r["source"] == "theme"]
        facts = [Fact("level", "verdict", f"From these moves you look like a player of about {round(lv.rating, -1)}, give or take {max(50, round(lv.give, -1))}.", 0, data={"rating": lv.rating, "give": lv.give, "moves": lv.moves}),
                 Fact("found", "result", f"In {number(sum(r['right'] for r in won))} of {number(len(won))} positions you found what was there at the first try.", 0),
                 Fact("weak", "verdict", f"Two things to work on first: {plan.GOALS[weak[0]][0]}" + (f", and {plan.GOALS[weak[1]][0]}." if len(weak) > 1 else "."), 0, data={"skills": weak})]
        self.stage = "ready"
        await self._say("what_i_saw", "Tell them what you saw, plainly, like a doctor who likes the patient: the level, what they found, and the two things you will work on first. Say it as a plan. Then ask whether that sounds like them.", facts=facts, ask=True, lines=3, words=34,
                        fallback=("\n".join(f.text for f in facts[:2]) + f"\n{facts[2].text} Does that sound like you?",))

    async def _home(self, heard: str = "") -> None:
        """One small task, and goodbye."""
        s = self.room.store
        task = homework.give(s, self.id, self.goal.skill, self.room.rng)
        self.stage = "over"
        s.set("lessons", self.id, ended=s.stamp(), steps=self.results)
        level.settle(s)
        if len(heard.split()) >= 5:
            s.add("notes", at=s.stamp(), kind="about", text=heard, source=f"lesson {self.number}")
        job = ("First line: answer what they just said, like a person who will remember it. " if heard else "") + "Then give them the small task from the fact, in your own words, and say that you will look at it next time."
        fact = Fact("task", "homework", task["text"], 0)
        await self._say("homework", job, facts=(fact,), heard=heard, ask=False, lines=3 if heard else 2, must=(fact.id,), last=self._pick("goodbye"), fallback=(f"{task['text']} I will look at it next time.",))

    def _pick(self, kind: str) -> str:
        return compose.pick(compose.LINES[kind], self.room.store.recent(n=80), self.room.rng)

    # -- talk and buttons -----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context())
        match self.stage:
            case "talk":
                await self._listen(heard)
            case "words":
                await self._own_words(heard)
            case "choose":
                low = text.lower()
                self.own_first = any(w in low for w in ("own", "my ", "mine", "first one")) and "new" not in low
                await self._next()
            case "ready":
                if heard.intent in ("question", "why_not", "goal", "feeling") and self.asked < 3:
                    self.asked += 1
                    return await talk.reply(self, heard)
                await self._next(text)
            case _:
                await talk.reply(self, heard)

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"A lesson. The tutor just said: \"{last[0] if last else ''}\""

    async def _listen(self, heard: Heard) -> None:
        s = self.room.store
        if heard.intent == "question":
            return await talk.reply(self, heard)
        self.asked += 1
        if self.first and self.asked == 1:
            s.add("notes", at=s.stamp(), kind="goal", text=heard.goal or heard.text, source="first lesson")
            return await self._say("first_talk", "They have told you what they want. Take it up in half a sentence, in your own way. Then ask what it usually looks like when they lose a game.", heard=heard.text, ask=True,
                                   fallback=("I have written that down.\nAnd when you lose a game, what does it usually look like?",))
        if self.first:
            s.add("notes", at=s.stamp(), kind="about", text=heard.text, source="first lesson")
            await self._say("to_the_board", "They have told you how they usually lose. Take it seriously in a few words, without judging whether it is true, and say that you would like to see it on the board.", heard=heard.text, ask=False, lines=1,
                            fallback=("I have that. Now I would like to see it on the board.",), last="Eight positions. In some there is something to find, in some there is nothing. Play what you would play.")
        await self._next(heard.text)

    async def _own_words(self, heard: Heard) -> None:
        s, text = self.room.store, heard.text
        own = heard.intent not in ("no_idea", "tell_me", "hint", "question") and len(text.split()) >= 4
        line = text if own else self.goal.habit
        s.add("notes", at=s.stamp(), kind="takeaway", text=line, source=f"lesson {self.number}")
        s.set("lessons", self.id, takeaway=line, own_words=int(own))
        await self.room.tell(Brief(act="kept", job="", by_hand=True, fallback=compose.lines("kept") if own else compose.lines("lend", habit=self.goal.habit)))
        await self._next()

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "choose":
                self.own_first = bool(args.get("own"))
                await self._next()
            case "next" if self.stage == "words":
                await self._own_words(Heard("", intent="no_idea"))
            case "next" if self.stage == "talk" and self.first:
                await self._next()
            case "next" if self.stage in ("talk", "ready"):
                await self._next()
            case "leave":
                await self.room.home()
            case _:
                return False
        return True
