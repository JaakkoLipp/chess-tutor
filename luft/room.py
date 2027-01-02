"""One student, one room. The room owns the scene stack and is the only thing that talks to the browsers.

Input is handled one message at a time, in order. Slow things that must not block the student (the opponent's thinking
time, analysing ahead, speech) run as background tasks and take the lock when they want to change something.
"""

from __future__ import annotations

import asyncio
import logging
import random
import re
import time
import uuid
from collections.abc import Awaitable, Callable, Coroutine

import chess

from luft.board import hearsay, words
from luft.board.model import Names
from luft.engine.maia import People
from luft.engine.stockfish import Analyst
from luft.opponents.roster import EVERYONE
from luft.scenes import ready
from luft.scenes.base import Scene, draw
from luft.store import memory
from luft.store.db import Store
from luft.tutor import compose, person
from luft.tutor.listen import Heard, listen
from luft.tutor.llm import LLM
from luft.tutor.speak import Brief, Said, Writer
from luft.tutor.spoken import spoken

log = logging.getLogger("luft.room")
Send = Callable[[dict], Awaitable[None]]

DEFAULTS = {"name": "", "voice": True, "pace": 1.0, "interrupts": "some", "overlays": "auto", "theme": "auto", "sounds": 0.6}

_WHY_NOT = re.compile(r"^\W*(?:(?:and|but|so|ok|okay|hm+)\W+)*(?:why (?:not|can'?t i|couldn'?t i)|what if i|what about)\b", re.I)


class Room:
    def __init__(self, store: Store, analyst: Analyst, people: People, llm: LLM, voice=None, seed: int | None = None):
        self.store, self.analyst, self.people, self.llm, self.voice = store, analyst, people, llm, voice
        self.writer = Writer(llm, seed)
        self.rng = random.Random(seed)
        self.stack: list[Scene] = []
        self.listeners: set[Send] = set()
        self.lock = asyncio.Lock()
        self.tasks: set[asyncio.Task] = set()
        self.clips: dict[str, asyncio.Task] = {}
        self.mood, self.face, self.busy = "calm", "calm", False
        self.recalled: set[int | None] = set()  # the games in which she has already brought up an old mistake
        self.played_out: set[tuple[str, str]] = set()  # ideas she has shown to fail: (position, move)
        self.explained = None  # the glossary entry she read out last
        self.picked: list[str] = []  # lines chosen for what she says next
        self.aside = ""  # a word to the person that goes before whatever comes next
        self.asides: set[tuple[str, int]] = set()  # which of them there have been in this game
        self.greeting = False
        self.offer: tuple[str, dict] | None = None  # what a "yes" would start
        self.refused: tuple | None = None  # the last move that was not allowed and has been explained
        self.board_id = 0
        self._shown = ""
        self.noted = 0
        self.began = store.value("select max(id) from said") or 0  # the last line that was said before the student sat down for what they are doing now
        self.tempo, self.answers = 1.0, True  # for the tests: opponents' thinking time, and whether they answer at all
        self.working_on: set[str] = set()  # the ideas today's lesson is about

    # -- settings and level ---------------------------------------------------------------------------------------------

    @property
    def settings(self) -> dict:
        return DEFAULTS | self.store.get("settings", {})

    @property
    def rating(self) -> int:
        return int(self.store.get("rating", 800))

    # -- the scene stack ------------------------------------------------------------------------------------------------

    @property
    def top(self) -> Scene:
        return self.stack[-1]

    async def push(self, scene: Scene) -> None:
        self.stack.append(scene)
        await scene.enter()

    async def pop(self, **result) -> None:
        """Close the top scene and hand its result to the one below."""
        await self.stack.pop().leave()
        await self.top.resume(result)

    async def go(self, scene: Scene) -> None:
        """Leave everything above the lobby and start something new."""
        while len(self.stack) > 1:
            await self.stack.pop().leave()
        await self._begins(scene.heading)
        self.began = self.store.value("select max(id) from said") or 0
        await self.push(scene)

    async def home(self) -> None:
        """Back to the lobby, whatever was going on."""
        while len(self.stack) > 1:
            await self.stack.pop().leave()
        self.working_on = set()
        await self.top.resume({})

    async def _begins(self, heading: str) -> None:
        """A line of its own in the conversation, so that a lesson, a game and the talk after it can be told apart later."""
        self.store.said("", heading, "heading", self.top.name)
        await self.send({"t": "heading", "text": heading, "at": self.store.stamp()})

    async def hello(self) -> None:
        """A browser has opened, and she may say hello. She finds the words without keeping anybody waiting: whoever clicks first has the floor."""
        brief = self.top.greeting() if len(self.stack) == 1 and not self.greeting else None
        if brief is None:
            return
        self.greeting = True
        try:
            count = self.store.value("select count(*) from said")
            said = await self.writer.write(brief, self.store.recent(n=compose.FAR))
            async with self.lock:
                if len(self.stack) == 1 and self.store.value("select count(*) from said") == count:
                    await self._begins("Welcome")
                    await self._say(brief, said, None)
                    await self.show()
        finally:
            self.greeting = False

    def log(self, n: int = 160) -> list[dict]:
        """The last lines, for a browser that has just opened. `now` marks those that belong to what is going on. A line without
        anybody who says it is a heading."""
        rows = self.store.rows("select id, who, text, at from said order by id desc limit ?", n)
        return [r | {"text": spoken(r["text"]) if r["who"] == "maren" else r["text"], "now": r["id"] > self.began, "name": EVERYONE[r["who"]].name if r["who"] in EVERYONE else ""} for r in rows[::-1]]

    async def erase(self) -> None:
        """Start again with somebody she has never met."""
        async with self.lock:
            while len(self.stack) > 1:
                await self.stack.pop().leave()
            for task in list(self.tasks):
                task.cancel()
            self.store.erase()
            self.mood, self.face, self.busy, self.aside, self.offer, self.refused = "calm", "calm", False, "", None, None
            self.recalled, self.played_out, self.asides, self.picked, self.working_on = set(), set(), set(), [], set()
            self.noted = self.began = 0
            await self.prefer(name="")
            await self.send({"t": "log", "entries": []})
            await self.show()
        self.spawn(self.hello())

    async def new_model(self) -> None:
        from luft.app import model_settings

        self.llm.api, self.llm.key, self.llm.model = model_settings(self.store)

    # -- input ----------------------------------------------------------------------------------------------------------

    async def handle(self, msg: dict) -> None:
        async with self.lock:
            try:
                asked = self.offer
                await self._handle(msg)
                if self.offer != asked:  # the button for a yes comes and goes with the question
                    await self.show()
            except Exception:
                log.exception("could not handle %s", msg.get("t"))
                self.busy = False
                await self.send({"t": "error", "text": "Something went wrong here. Your game is saved; try that again."})
                await self.show()

    async def _handle(self, msg: dict) -> None:
        match msg.get("t"):
            case "move":
                if msg.get("board") not in (None, self.board_id):
                    return await self.show()  # made on a position that is gone
                view = self.top.view()
                try:
                    move = view.board.parse_uci(msg["uci"])
                except ValueError:
                    return await self.show()
                self.offer = None
                await self.top.on_move(move, int(msg.get("ms") or 0))
            case "refused":
                if msg.get("board") in (None, self.board_id):
                    await self.top.on_refused(chess.parse_square(msg["from"]), chess.parse_square(msg["to"]))
            case "say":
                if text := " ".join(str(msg.get("text", "")).split())[:600]:
                    self.store.said("you", text, None, self.top.name, self.top.game_id)
                    if not await ready.at_once(self.top, text):
                        await self.top.on_say(text)
            case "act":
                self.offer = None
                await self.act(msg.get("name", ""), msg.get("args") or {})
            case "prefs":
                self.store.put("settings", self.store.get("settings", {}) | {k: v for k, v in msg.items() if k in DEFAULTS})
                await self.show()

    async def act(self, name: str, args: dict) -> None:
        """A button, or a wish that comes to the same. The top scene is asked first."""
        for scene in reversed(self.stack):
            if await scene.on_act(name, args):
                break

    async def prefer(self, **changed) -> None:
        """They have asked her for something that is a setting. The browser keeps some of these as well."""
        self.store.put("settings", self.store.get("settings", {}) | changed)
        await self.send({"t": "prefs", **changed})

    def spawn(self, work: Coroutine) -> asyncio.Task:
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self._done)
        return task

    def _done(self, task: asyncio.Task) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and task.exception():
            log.error("background task failed", exc_info=task.exception())

    # -- output ---------------------------------------------------------------------------------------------------------

    async def send(self, msg: dict) -> None:
        for listener in list(self.listeners):
            try:
                await listener(msg)
            except Exception:
                self.listeners.discard(listener)

    async def show(self) -> None:
        await self.send(self.state())

    def state(self) -> dict:
        v = self.top.view()
        b = v.board
        turn = "white" if b.turn else "black"
        dests: dict[str, list[str]] = {}
        if v.movable in (turn, "both"):
            for m in b.legal_moves:
                dests.setdefault(chess.square_name(m.from_square), []).append(chess.square_name(m.to_square))
        key = f"{b.fen()}|{v.movable}|{v.frame}"
        if key != self._shown:
            self._shown, self.board_id = key, self.board_id + 1
        last = v.last or (b.peek() if b.move_stack else None)
        state = {
            "t": "state", "scene": self.top.name,
            "board": {"id": self.board_id, "fen": b.fen(), "orientation": "white" if v.you else "black",
                      "last": [chess.square_name(last.from_square), chess.square_name(last.to_square)] if last else None,
                      "check": chess.square_name(b.king(b.turn)) if b.is_check() else None,
                      "movable": {"color": v.movable if dests else None, "dests": dests}, "frame": v.frame, "caption": v.caption or None},
            "tutor": {"mood": self.face, "busy": self.busy},
            "buttons": [{"name": x.name, "label": x.label, "kind": x.kind, "args": x.args} for x in self.top.buttons()],
            "offer": bool(self.offer) and all(x.name != self.offer[0] for x in self.top.buttons()),
            "overlays": self.top.overlays(),
            "noted": self.noted,
        }
        for scene in self.stack:
            state |= scene.extra()
        return state

    def teach(self, fact) -> str:
        """What the word behind a hint means. The first three times an idea comes up, and then they know it."""
        idea, told = fact.data.get("idea", ""), self.store.get("explained", {})
        if not fact.data.get("means") or told.get(idea, 0) >= 3:
            return ""
        self.store.put("explained", told | {idea: told.get(idea, 0) + 1})
        return self.pick(fact.data["means"])

    def first_hint(self, fact, question: str) -> str:
        """Step 1 in full: what kind of trouble or chance it is, what that means, and how to look for it."""
        return " ".join(x for x in (fact.text, self.teach(fact), question) if x)

    def pick(self, options) -> str:
        """One of these lines, with an eye on what she has said before."""
        self.picked.insert(0, compose.pick(options, [*self.picked, *self.store.recent(n=compose.FAR)], self.rng))
        return self.picked[0]

    async def look(self, face: str, busy: bool = False) -> None:
        """Maren reacts at once, before she has found her words."""
        if (face, busy) != (self.face, self.busy):
            self.face, self.busy = face, busy
            await self.show()

    async def tell(self, brief: Brief, cues: list[list[dict]] | None = None) -> list[Said]:
        """Write, check, store and send one thing Maren says. `cues` gives the drawing per line; without it the facts draw."""
        brief.mood = self.mood if brief.mood == "calm" else brief.mood
        await self.look(self.face if self.face != "listening" else "thinking", True)
        if self.aside:
            cues = [[], *cues] if cues and not brief.first else cues
            brief.first, self.aside = f"{self.aside} {brief.first}".strip(), ""
        said = await self.writer.write(brief, self.store.recent(n=compose.FAR), " . ".join(self.store.recent("you", 6)))
        self.picked.clear()
        await self._say(brief, said, cues)
        return said

    async def _say(self, brief: Brief, said: list[Said], cues: list[list[dict]] | None) -> None:
        """Her lines are stored written out, so that they can be compared, and go out the way they are spoken."""
        beats = []
        for i, s in enumerate(said):
            self.store.said("maren", s.text, brief.act, self.top.name, self.top.game_id)
            text = spoken(s.text)
            beats.append({"text": text, "by": s.source, "audio": self._clip(text), "cues": cues[i] if cues and i < len(cues) else draw(s.facts)})
        self.busy = False
        await self.send({"t": "tutor", "id": uuid.uuid4().hex[:8], "act": brief.act, "beats": beats})

    async def hear(self, text: str, context: str, *boards: chess.Board, tried: chess.Board | None = None) -> Heard:
        """Understand the student. Moves and statements about the board are read by code, the rest by the language model.
        `tried` is the position after a move they have just tried and that is off the board again."""
        await self.look("listening", True)
        heard = await listen(self.llm, text, context)
        heard.mentions = words.moves_in(text, boards, self.top.names)
        if heard.intent not in ("why_not", "takeback") and _WHY_NOT.match(text) and any(m.own_moves for m in heard.mentions):
            heard.intent = "why_not"
        here = [b for b in (tried, *boards) if b]
        heard.hearsay = hearsay.weigh(text, [*here, *hearsay.ahead(here, heard.mentions)], self.top.names, next(iter(self.store.recent(n=1)), ""))
        if heard.mood in ("frustrated", "tired", "amused", "unsure"):
            self.mood = heard.mood
        elif self.mood != "calm" and heard.mood in ("calm", "curious", "pleased"):
            self.mood = "calm"
        key = (person.mood(text), self.top.game_id or -self.began)
        self.aside = ""
        if key[0] and heard.intent != "feeling" and key not in self.asides:
            self.asides.add(key)
            self.aside = self.pick(compose.lines(f"aside_{key[0]}"))
        if heard.goal and heard.intent == "goal":
            memory.keep(self.store, "goal", heard.goal, "said")
        if heard.about_me:
            memory.keep(self.store, "about", heard.about_me, "said")
        return heard

    def _clip(self, text: str, who: str = "maren") -> str | None:
        if not (self.voice and self.settings["voice"]):
            return None
        clip = uuid.uuid4().hex[:12]
        self.clips[clip] = self.spawn(self.voice.clip(text, who, self.settings["pace"]))
        for old in list(self.clips)[:-40]:
            del self.clips[old]
        return f"/api/voice/{clip}"

    async def foe_says(self, person, text: str) -> None:
        self.store.said(person.id, text, "banter", self.top.name, self.top.game_id)
        await self.send({"t": "foe", "text": text, "who": person.id, "audio": self._clip(text, person.id)})

    async def note(self) -> None:
        """Maren writes something down for after the game. She does this for good moments and for bad ones."""
        self.noted += 1
        await self.send({"t": "noted", "count": self.noted})


def person_names(you: chess.Color, person) -> Names:
    return Names(you, person.name, person.he, person.him, person.his)


def seconds_since(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def tidy(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
