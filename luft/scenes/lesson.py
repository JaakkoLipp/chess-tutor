"""A lesson of about ten minutes: where we left off, one goal, practice, one sentence to keep, one small task.

The first one is different: it finds out who is sitting there. A word about what they want, a few positions, a short game,
and then what Maren saw: a level, two weak points and a plan.

What she knows about the student comes from the store, and code says it. The language model has one job here: to answer
what they say about themselves.
"""

from __future__ import annotations

import json
import re

import chess

from luft.board import words
from luft.board.facts import mistake_facts
from luft.board.judge import judge
from luft.board.model import VALUE, Fact, Names
from luft.lessons import homework, level, plan, positions, skills
from luft.opponents.roster import EVERYONE, REGULARS
from luft.scenes import asked, talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, place, play
from luft.scenes.moment import LOOKED
from luft.store import memory
from luft.store.memory import number
from luft.tutor import compose
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief

FIRST = ("Hello", "A few positions", "A short game", "What I saw", "Something to take home")
LATER = ("Last time", "Today", "Practice", "In your words", "Something to take home")
_NOTHING = re.compile(r"^\W*(?:(?:um+|uh+|hm+|well|honestly|sorry)\W+)*(?:nothing|not (?:much|really|a lot|a thing)|no(?:pe)?\b|nah|dunno|idk|i (?:don'?t|do not) (?:know|remember)|can'?t (?:think|remember))", re.I)
_YES = re.compile(r"^\W*(?:(?:um+|uh+|hm+|well|oh)\W+)*(?:yes|yeah|yep|yup|sure|it did|i did|once|twice|a few times|sometimes|often|totally|exactly|definitely|pretty much|i (?:guess|think) so|(?:that )?sounds? (?:right|like me|about right))\b", re.I)
_NO = re.compile(r"^\W*(?:(?:um+|uh+|hm+|well|oh|honestly)\W+)*(?:no(?:pe)?\b(?! (?:idea|clue))|nah|not (?:really|at all|once|yet|quite)|never|i forgot|forgot|it didn'?t|i didn'?t|i don'?t think so|(?:that )?doesn'?t sound)", re.I)
_OWN = re.compile(r"\b(?:own|my|mine|first)\b", re.I)
_NEW = re.compile(r"\b(?:new|second|other|fresh)\b", re.I)
_WENT_WELL = re.compile(r"\b(?:help(?:ed|s)|work(?:ed|s)|better|managed|improv\w*|saved me)\b", re.I)
_IN_A_HURRY = "Does that happen when you are in a hurry, or when you have all the time in the world?"
LOOK_AT = ("loose", "fork", "mate", "backrank", "pin", "skewer")  # what the first lesson tests


def _agrees(text: str) -> bool | None:
    """Yes, no, or neither."""
    said = text.replace("\u2019", "'")
    return False if _NO.search(said) else True if _YES.search(said) else None


def _picks_own(text: str) -> bool | None:
    """A position of their own first, something new first, or neither: then it was not an answer to that."""
    return False if _NEW.search(text) else True if _OWN.search(text) else None


def _found(right: int, n: int) -> str:
    """How the first positions went, without a mark."""
    if not n:
        return ""
    if right in (0, n):
        return f"The {number(n)} positions with something in them were {'still hard for you' if not right else 'no trouble for you: you found every one at the first try'}."
    return f"In {number(right)} of the {number(n)} positions with something in them you found it at the first try."


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


_PROTECTED = re.compile(r"\b(?:un)?(?:protected|defended|guarded|covered|protects?|defends?|guards?)\b|\btake (?:it )?back\b", re.I)


class Lesson(Scene):
    name = "lesson"
    heading = "Lesson"
    on_board = False

    def __init__(self, room):
        super().__init__(room)
        s = room.store
        self.number = 1 + s.value("select count(*) from lessons where ended is not null")
        self.first = self.number == 1
        self.goal = None if self.first else plan.next_goal(s)
        self.at, self.stage, self.own_first = 0, "talk", True
        self.results: list[dict] = []
        self.asked = 0
        self.sentence, self.question = "", ""  # what they took home last time, and what she asked about it
        self.shown: chess.Board | None = None  # a position of theirs that she explains something with
        self.hit: tuple[chess.Board, chess.Move] | None = None  # what was taken there, and with what
        self.again = False  # she has asked once more for a sentence that fits today
        self.told: str | None = None  # the skill they named when she asked how they usually lose
        self.how = False  # and whether they have told her that at all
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
        return View(self.shown, self.shown.turn) if self.shown else View(chess.Board(), chess.WHITE)

    def extra(self) -> dict:
        title = "The first lesson" if self.first else f"Lesson {self.number}"
        return {"lesson": {"title": title, "goal": self.goal.what[:1].upper() + self.goal.what[1:] if self.goal else "Getting to know your chess", "minutes": 15 if self.first else 10,
                           "steps": [{"label": x, "done": i < self.step or self.stage == "over", "now": i == self.step and self.stage != "over"} for i, x in enumerate(self.steps)]}}

    def buttons(self) -> list[Button]:
        match self.stage:
            case "talk":
                return [Button("next", "Go on", "primary")]
            case "recall":
                return [Button("next", "Tell me")]
            case "choose":
                return [Button("choose", "From my own games", "primary", {"own": True}), Button("choose", "Something new", "primary", {"own": False})]
            case "ready":
                return [Button("next", "Go on" if self.at == 4 else "I'm ready", "primary")]
            case "words":
                return [Button("next", "You say it")]
            case "over":
                return [Button("leave", "Until next time", "primary")]
        return []

    def _line(self, kind: str, **fill: str) -> str:
        return self.room.pick(compose.lines(kind, **fill))

    async def _tell(self, act: str, *beats: str, ask: bool | None = None, facts: tuple[Fact, ...] = ()) -> None:
        """What she says from the store is written by hand; there is nothing in it that a language model could add."""
        await self.room.tell(Brief(act=act, job="", by_hand=True, ask=ask, facts=facts, fallback=("\n".join(b for b in beats if b),)))
        await self.room.show()

    # -- the course of it -------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        self.room.working_on = set(plan.materials(self.goal.skill)) if self.goal else set()
        await (self._hello() if self.first else self._recap())

    async def _hello(self) -> None:
        """Two questions: what they want, and how they lose. What they have told her on the way in is not asked again."""
        rows = self.room.store.rows("select kind, text from notes where kind in ('goal', 'about') order by id")
        goal, about = any(r["kind"] == "goal" for r in rows), " ".join(r["text"] for r in rows if r["kind"] == "about")
        self.asked, self.told = int(goal), next(iter(skills.all_named(about)), None)
        self.how = bool(self.told) or bool(talk.HOW_I_LOSE.search(about))
        question = "What do you want from your chess?"
        if goal and self.how:
            question = "What you want, and how you lose, you have told me already. " + _IN_A_HURRY
        elif goal:
            question = "What you want, you have told me already. When you lose a game, what does it usually look like?"
        elif self.how:
            question = "How you lose, you have told me already. What do you want from your chess?"
        await self._tell("lesson_hello", "Before I teach you anything I would like to know who is sitting here.", question, ask=True)

    async def _recap(self) -> None:
        """Where we left off: the homework, and the sentence they took home. Every second time they are to remember it themselves."""
        s = self.room.store
        last, task = s.row("select * from lessons where ended is not null order by id desc limit 1"), homework.open_task(s)
        played = s.value("select count(*) from games where result is not null and lesson is null and started > ?", last["ended"])
        theirs = bool(last["own_words"])
        self.sentence = memory.quotable(last["takeaway"] or "") if theirs else last["takeaway"] or ""
        if not self.sentence:
            self.question = "recap_open" if played else "recap_idle"
        elif not theirs:
            self.question = "recap_lent" if played else "recap_idle"
        elif played and self.number % 2:
            self.question = "recap_sentence"
        else:
            self.question, self.stage = "recap_recall", "recall"
        await self._tell("recap", homework.check(s, task).text if task else "", self._line(self.question, quote=self.sentence.rstrip(".")), ask=True)

    async def _next(self, first: str = "", named: bool = False) -> None:
        if not self.first and self.at == 2 and self.stage == "ready":  # it has been explained
            self.shown = None
            return await self._practice()
        self.at += 1
        await (self._first_step() if self.first else self._later_step(first, named))

    async def _later_step(self, first: str = "", named: bool = False) -> None:
        if self.at == 1:
            await self._today(first, named)
        elif self.at == 2:
            await self._explain()
        elif self.at == 3:
            self.stage = "words"
            await self._tell("own_words", self._score(), self._line("own_words"))
        elif self.at == 4:
            await self._home()

    async def _today(self, first: str, named: bool) -> None:
        """One goal, why it is this one, and what they would like to begin with. `named`: they have just spoken of it themselves."""
        s, g = self.room.store, self.goal
        self.stage = "choose" if self._own() else "ready"
        rests = "" if first or named or g.again else plan.rests(s, g.skill)
        why = "" if g.why.kind == "general" and (first or named) else g.why.text  # when they have brought it up themselves, that is the reason
        subject = self._line("today_same" if named else "today_again" if g.again else "today", what=g.what)
        example = plan.last_time(s, g.skill, self.room.rng) if g.why.kind == "memory" and not rests else ""
        await self._tell("goal", first, rests, f"{subject} {why}".strip(), example, self._line("lesson_choose" if self.stage == "choose" else "lesson_ready"), ask=True, facts=(g.why,))

    def _score(self) -> str:
        right, n = sum(r["right"] for r in self.results), len(self.results)
        if n < 2:
            return ""
        later = sum(bool(r.get("solved")) and not r["right"] for r in self.results)
        more = f" {self._line('lesson_later', more=number(later))}" if later else ""
        return self._line("lesson_all" if right == n else "lesson_some" if right else "lesson_none", right=number(right), n=number(n)) + more

    async def _first_step(self) -> None:
        from luft.scenes.cards import Cards
        from luft.scenes.game import Game

        room = self.room
        if self.at == 1:
            self.stage = "practice"
            tasks = self._first_positions()
            await self._tell("to_the_board", f"{_cap(number(len(tasks)))} positions first. In some there is something to find, in some there is nothing. Play what you would play in a game.")
            await room.push(Cards(room, tasks, "A few positions", inside=self.id, quick=True))
        elif self.at == 2:
            self.stage = "ready"
            await self._tell("short_game", "Now I would like to see you play. Ten moves each, against somebody from the club. I will mostly watch.", "Ready?", ask=True)
        elif self.at == 3:
            self.stage = "practice"
            foe = min(REGULARS, key=lambda p: abs(p.rating - room.rating))
            await room.push(Game(room, foe.id, chess.WHITE, lesson=self.id, limit=10))
        elif self.at == 4:
            await self._what_i_saw()
        elif self.at == 5:
            await self._home()

    def _first_positions(self) -> list:
        """Eight positions: six with something in them, two calm ones, from easy to harder."""
        from luft.scenes.cards import Task

        s, out = self.room.store, []
        for i, skill in enumerate(LOOK_AT):
            for p in positions.themed(s, skill, 650 + 70 * i, 1):
                out.append(Task(p["fen"], "theme", skill, ref=p["id"], rating=p["rating"]))
        calm = [Task(p["fen"], "quiet", "quiet", ref=p["id"], rating=p["rating"]) for p in positions.quiet(s, 850, 2)]
        for at, task in zip((2, 5), calm, strict=False):
            out.insert(at, task)
        return out

    def _own(self) -> list[dict]:
        """The student's own unsolved positions for today's goal."""
        ideas = plan.materials(self.goal.skill)
        rows = self.room.store.rows("select c.*, m.game, m.at, m.played, m.reply, m.kind, g.foe, g.you from cards c join mistakes m on m.id = c.mistake left join games g on g.id = m.game order by c.due limit 60")
        return [r for r in rows if skills.of(r["idea"]) in {skills.of(i) for i in ideas} | {self.goal.skill}][:2]

    async def _explain(self) -> None:
        """What today is about, in plain words, and where it happened to them: their own move and the answer to it, on the board."""
        room, self.stage = self.room, "ready"
        beats, cues, facts = [plan.EXPLAIN[self.goal.skill]], [[CLEAR]], ()  # the board comes first when there is one: nobody likes to be talked to over an empty table
        if (m := plan.latest(room.store, self.goal.skill)) and m["foe"] in EVERYONE:
            board, foe = chess.Board(m["fen"]), EVERYONE[m["foe"]]
            names = Names(board.turn, foe.name, foe.he, foe.him, foe.his)
            v = await judge(room.analyst, board, chess.Move.from_uci(m["played"]))
            blow = next((f for f in mistake_facts(v, names) if f.id == "answer"), None)
            if v.is_mistake and v.kind == "allowed" and blow and v.idea.id != "quiet":
                after = board.copy(stack=False)
                after.push(v.move)
                self.shown, self.hit, facts = board, (after, v.reply.moves[0]), (blow,)
                cues = [[CLEAR, place(board, "game")]]
                own = words.say(board, v.move)
                beats += [self._line("here_is_yours", when=memory.when(m["at"], room.store.now()), foe=memory.foe_name(m["foe"], inside=True), move=own), blow.text]
                cues += [[{"do": "wait", "ms": 900}, play(board, v.move)], [play(after, v.reply.moves[0]), *draw((blow,))]]
        await room.tell(Brief(act="explain", job="", by_hand=True, facts=facts, fallback=("\n".join([*beats, self._line("explained")]),)), cues=[*cues, []])
        await room.show()

    def _was_it_protected(self) -> str:
        """"But my queen was protected, or not?" About the piece that is taken in the example."""
        board, blow = self.hit
        you, home = not board.turn, blow.to_square
        piece, striker = (chess.piece_name(board.piece_type_at(s)) for s in (home, blow.from_square))
        by = [f"your {chess.piece_name(board.piece_type_at(s))} on {chess.square_name(s)}" for s in board.attackers(you, home)]
        if not by:
            return f"No: nothing of yours can take back on {chess.square_name(home)}."
        yes = f"Yes, {words.join(by)} {'looks' if len(by) == 1 else 'look'} after your {piece}."
        if VALUE[board.piece_type_at(blow.from_square)] < VALUE[board.piece_type_at(home)]:
            return f"{yes} But you would get a {striker} for a {piece}, and that is too little. Protection only helps when the attacker is worth at least as much as the piece."
        return f"{yes} But that is not enough here: play the captures through, one after the other, and count."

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
        """A level, what they found, and where to begin, next to what they had said about themselves."""
        s = self.room.store
        lv, weak = level.read(s), plan.weak_points(s)
        self.goal = plan.next_goal(s)
        s.set("lessons", self.id, goal=self.goal.skill, why=self.goal.why.text)
        if lv.moves >= 10:  # the first number there is; from now on it moves in small steps
            s.put("rating", round(lv.rating))
        found = [r["right"] for r in self.results if r["source"] == "theme"]
        seen = Fact("level", "verdict", f"From these moves you look like a player of about {round(lv.rating, -1):.0f}, give or take {max(50, round(lv.give, -1)):.0f}.", 0, data={"rating": lv.rating, "give": lv.give, "moves": lv.moves})
        first, second = plan.GOALS[weak[0]][0], plan.GOALS[weak[1]][0] if len(weak) > 1 else ""
        after = f" After that: {second}." if second else ""
        begin = (f"What you told me yourself is where we begin: {first}.{after}" if self.told == weak[0]
                 else f"You told me about {plan.GOALS[self.told][0]}, and we will come to that. I would begin with {first}." if self.told
                 else f"We begin with {first}.{after}")
        self.stage = "ready"
        await self._tell("what_i_saw", seen.text, _found(sum(found), len(found)), self._in_the_game(), begin, "Does that sound like you?", ask=True, facts=(seen,))

    def _in_the_game(self) -> str:
        """The short game: where their king ended up, and whether anything in it is worth another look."""
        s = self.room.store
        if not (g := s.row("select * from games where lesson = ? and moves != '[]' order by id desc limit 1", self.id)):
            return ""
        board, castled = chess.Board(), 0
        for uci in json.loads(g["moves"]):
            move = chess.Move.from_uci(uci)
            castled = board.fullmove_number if board.turn == chess.WHITE and board.is_castling(move) else castled
            board.push(move)
        home = chess.square_name(board.king(chess.WHITE)) in ("d1", "e1")
        king = f"In the short game you castled on move {number(castled)}" if castled else "In the short game your king was still in the middle at the end" if home else ""
        back = s.value("select count(*) from cards c join mistakes m on m.id = c.mistake where m.game = ?", g["id"])
        if back:
            return f"{king + '. ' if king else ''}{_cap(number(back))} moment{'s' * (back > 1)} from {'it' if king else 'the short game'} will come back to you as {'positions' if back > 1 else 'a position'}."
        if memory.moments(s, g["id"]):
            return f"{king}." if king else ""
        return f"{king}, and there was nothing I would have stopped you for." if king else "In the short game there was nothing I would have stopped you for."

    async def _home(self) -> None:
        """One small task, and goodbye."""
        s = self.room.store
        task = homework.give(s, self.id, self.goal.skill, self.room.rng)
        self.stage = "over"
        s.set("lessons", self.id, ended=s.stamp(), steps=self.results)
        level.settle(s)
        await self._tell("homework", f"{self._line('homework_is', task=task['text'][:1].lower() + task['text'][1:])} {self._line('look_at_it')}", self._line("goodbye"), ask=False)

    # -- talk and buttons -----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context(), *([self.shown] if self.shown else []))
        match self.stage:
            case "talk":
                await self._listen(heard)
            case "recall":
                await self._recalled(heard)
            case "words":
                await self._own_words(heard)
            case "choose" if (own := _picks_own(text)) is not None:
                self.own_first = own
                await self._next()
            case "choose" | "ready":
                asks = "?" in text and len(text.split()) >= 4 or bool(heard.hearsay)  # "but it was protected by my knight, or not?"
                if (asks or heard.intent in ("question", "why_not", "goal", "feeling")) and self.asked < 4:
                    self.asked += 1
                    if self.hit and _PROTECTED.search(text):
                        return await asked.say(self, "answer", self._was_it_protected())
                    return await talk.reply(self, heard)
                if self.first and self.at == 4 and (agree := _agrees(text)) is not None:
                    await self._tell("agreed", self._line("sounds_right" if agree else "sounds_wrong"))
                    if len(_NO.sub("", _YES.sub("", text)).split()) >= 5:  # "yes, that sounds like me" is no news about them
                        memory.keep(self.room.store, "about", text, "first lesson")
                await self._next()
            case _:
                await talk.reply(self, heard)

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"A lesson. The tutor just said: \"{last[0] if last else ''}\""

    async def _listen(self, heard: Heard) -> None:
        """What they say about themselves: at the very start, or about the days since the last lesson."""
        s, text = self.room.store, heard.text
        if heard.intent == "question":
            return await talk.reply(self, heard)
        self.asked += 1
        if self.first and self.asked == 1:
            memory.keep(s, "goal", heard.goal or text, "first lesson")
            await talk.take_up(self, heard, "They have told you what they want from their chess.")
            return await self._tell("first_talk", _IN_A_HURRY if self.how else "And when you lose a game, what does it usually look like?", ask=True)
        named = skills.all_named(text)
        if self.first:
            memory.keep(s, "about", text, "first lesson")
            self.told = named[0] if named else self.told
            await talk.take_up(self, heard, "They have told you how they usually lose.")
            return await self._next()
        well = _WENT_WELL.search(text) and not _NO.search(text.replace("\u2019", "'"))
        if named and not well and self.goal.skill not in named and (wish := plan.next_goal(s, wish=named)).skill in named:
            self.goal = wish
            s.set("lessons", self.id, goal=wish.skill, why=wish.why.text)
            self.room.working_on = set(plan.materials(wish.skill))
            memory.keep(s, "about", text, f"lesson {self.number}")
            return await self._next(self._line("change_plan"))
        first, says = "", len(text.split()) >= 5 and heard.intent not in ("no_idea", "play_on", "tell_me") and not _NOTHING.search(text)
        if says or named:
            memory.keep(s, "about", text, f"lesson {self.number}")
        if well:
            first = self._line("it_did")
        elif named:
            first = "" if self.goal.skill in named else self._line("noted_it", what=plan.GOALS[named[0]][0])
        elif self.question in ("recap_sentence", "recap_lent") and (came := False if _NOTHING.search(text) else _agrees(text)) is not None:
            first = self._line("it_did" if came else "it_did_not")
        elif says:
            await talk.take_up(self, heard, "It is the start of a lesson. You asked what they noticed since last time, and they have told you.")
        await self._next(first, not first and self.goal.skill in named)

    async def _recalled(self, heard: Heard | None) -> None:
        """Do they still have their sentence? Nobody gets a mark for it."""
        share = memory.overlap(self.sentence, heard.text) if heard else 0.0
        await self._next(self._line("recall_yes" if share >= 0.5 else "recall_near" if share else "recall_no", quote=self.sentence.rstrip(".")))

    async def _own_words(self, heard: Heard) -> None:
        s, text = self.room.store, heard.text
        own = heard.intent not in ("no_idea", "tell_me", "hint", "question") and len(text.split()) >= 4
        if own and not (skills.all_named(text) or compose.lasting(text, LOOKED) and not talk.joking(heard)):  # "When in doubt, attack the queen." That is not what today was about
            if not self.again:
                self.again = True
                return await self._tell("own_words", self._line("not_from_today", what=self.goal.what), ask=True)
            own = False
        other = own and self.goal.skill not in skills.all_named(text) and bool(skills.all_named(text))
        line = text if own else self.goal.habit
        s.add("notes", at=s.stamp(), kind="takeaway", text=line, source=f"lesson {self.number}")
        s.set("lessons", self.id, takeaway=line, own_words=int(own))
        await self._tell("kept", self._line("own_other", habit=self.goal.habit) if other else self._line("own_sentence") if own else self._line("lend", habit=self.goal.habit))
        await self._next()

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "choose":
                self.own_first = bool(args.get("own"))
                await self._next()
            case "next" if self.stage == "words":
                await self._own_words(Heard("", intent="no_idea"))
            case "next" if self.stage == "recall":
                await self._recalled(None)
            case "next" if self.stage in ("talk", "ready"):
                await self._next()
            case "leave":
                await self.room.home()
            case _:
                return False
        return True
