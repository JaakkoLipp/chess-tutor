"""One full game. The student moves, Maren watches, the opponent answers like a person."""

from __future__ import annotations

import asyncio
import json
import re
import statistics
import time

import chess

from luft.board import lookup, overlay, words
from luft.board.facts import aloud
from luft.board.judge import judge
from luft.board.model import VALUE, Fact, Names, Verdict
from luft.board.motifs import exchange, material
from luft.lessons import cards, level, plan, skills
from luft.opponents import banter, starts
from luft.opponents import play as opponents
from luft.opponents.roster import EVERYONE
from luft.scenes import asked, talk
from luft.scenes.base import Button, Scene, View
from luft.scenes.explore import Explore
from luft.scenes.moment import Moment
from luft.store import memory
from luft.tutor import compose, moments, tale
from luft.tutor.speak import Brief

ENDS = {
    chess.Termination.CHECKMATE: "checkmate", chess.Termination.STALEMATE: "stalemate",
    chess.Termination.INSUFFICIENT_MATERIAL: "not enough pieces left", chess.Termination.FIFTY_MOVES: "fifty quiet moves",
    chess.Termination.THREEFOLD_REPETITION: "threefold repetition", chess.Termination.SEVENTYFIVE_MOVES: "seventy-five quiet moves",
    chess.Termination.FIVEFOLD_REPETITION: "fivefold repetition",
}


FULL, GONE = 750, 1250  # how well they see threats: overlays are at full strength below the first number and gone above the second
_SHALL = re.compile(r"\b(?:should|shall|can|could|may|would it be|is it (?:good|ok|okay|safe) to|do you think i|thinking (?:of|about))\b", re.I)
_I_RESIGN = re.compile(r"\b(?:i(?:'ll| will| want to|'d like to|'m going to| would like to)?(?: just)? (?:resign|give up|quit|surrender|concede)|i give up|^\W*resign)\b", re.I)
_WHAT_IF = re.compile(r"\bwhy (?:not|can'?t)\b|\bwhat (?:if|about|happens)\b", re.I)  # these want to see it on the board
STILL_THERE = 40  # with this chance to win, a game is not lost yet
BOOK = 8  # moves that may be played quickly: nobody needs a minute for the first ones


class Game(Scene):
    name = "game"

    def __init__(self, room, foe: str, you: chess.Color, *, fen: str | None = None, lesson: int | None = None, limit: int | None = None, row: dict | None = None):
        """`limit`: stop after that many moves by the student, for the short game in the first lesson. `row`: go on with this one."""
        super().__init__(room)
        self.foe, self.you, self.fen, self.lesson, self.limit = EVERYONE[foe], you, fen, lesson, limit
        self.rating = self.foe.rating or max(600, room.rating + 60)
        self.board = chess.Board(fen) if fen else chess.Board()
        self.start = self.board.ply()  # a game from a set position does not begin at move one
        self.who = Names(you, self.foe.name, self.foe.he, self.foe.him, self.foe.his)
        self.times: list[int] = []
        self.easy: list[bool] = []
        self.stops: list[int] = []
        self.offered = -99  # the move at which they last offered a draw
        self.let_go, self.owned = -1, 0  # the half move of the last mistake she only wrote down, and how often she has said that she saw it
        self.notes: list[int] = []  # rows of mistakes she has written down
        self.curve: dict[int, int] = {}  # half move -> the student's chance to win
        self.result = self.reason = None
        self.task: asyncio.Task | None = None
        self.verdict: Verdict | None = None  # on the student's latest move
        self.watched = 0  # how many of their moves she has looked at
        self.slower, self.paced = 1.0, False
        self.trap = None  # visitors: the idea they are hoping for right now
        self.traps = {"set": 0, "seen": 0}
        self.said: set[str] = set()  # what the opponent has remarked on
        self.unsure = False  # they want to resign a game that is not lost, and she has asked whether they are sure
        self.balance: list[int] = []  # material after each of the opponent's moves, from the student's side
        if row:
            self.id, self.rating = row["id"], row["foe_rating"]
            for uci in json.loads(row["moves"]):
                self.board.push_uci(uci)
            self.curve = {self.start + i: win for i, win in enumerate(json.loads(row["curve"])) if win is not None}
            self.notes = [r["id"] for r in room.store.rows("select id from mistakes where game=? and solved=0", self.id)]
        else:
            self.id = room.store.add("games", started=room.store.stamp(), foe=foe, foe_rating=self.rating, you=chess.COLOR_NAMES[you], start_fen=fen, lesson=lesson)

    @classmethod
    def against(cls, room, foe: str, you: chess.Color) -> Game:
        """A new game. A visitor brings a position along in which their speciality matters."""
        return cls(room, foe, you, fen=starts.pick(room.store, foe, you, room.rng) if EVERYONE[foe].visitor else None)

    @classmethod
    def again(cls, room, id: int) -> Game | None:
        """A game that was left in the middle."""
        r = room.store.row("select * from games where id=? and result is null and lesson is null", id)
        return cls(room, r["foe"], r["you"] == "white", fen=r["start_fen"], row=r) if r else None

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def names(self) -> Names:
        return self.who

    @property
    def heading(self) -> str:
        return f"Game with {self.foe.name}"

    @property
    def game_id(self) -> int | None:
        return self.id

    def view(self) -> View:
        return View(self.board, self.you, chess.COLOR_NAMES[self.you] if not self.result and self.board.turn == self.you else None)

    def buttons(self) -> list[Button]:
        if self.result and self.lesson:
            return [Button("on", "Go on", "primary")]
        if self.result:
            again = [Button("start_review", "Talk it through", "primary", {"game": self.id})] if self.notes else []
            return [*again, Button("rematch", "Play again", "quiet" if again else "primary"), Button("leave", "Leave")]
        if self.unsure:
            return [Button("play_on", "Play on", "primary"), Button("resign", "Resign")]
        back = [Button("takeback", "Take back")] if len(self.board.move_stack) >= 2 else []
        return [Button("hint", "Help me think"), *back, Button("resign", "Resign")]

    def extra(self) -> dict:
        b, moves = chess.Board(self.fen) if self.fen else chess.Board(), []
        for m in self.board.move_stack:
            san = b.san(m)
            b.push(m)
            moves.append({"san": san, "uci": m.uci(), "fen": b.fen()})
        score = memory.record(self.room.store, self.foe.id)
        return {"game": {
            "id": self.id, "you": chess.COLOR_NAMES[self.you], "moves": moves, "result": self.result, "reason": self.reason, "start": self.fen,
            "foe": {"id": self.foe.id, "name": self.foe.name, "rating": self.rating, "job": self.foe.job, "line": self.foe.line, "visitor": self.foe.visitor},
            "record": {k: score.data[k] for k in ("won", "lost", "drawn")} if score else {"won": 0, "lost": 0, "drawn": 0}, "traps": self.traps if self.foe.visitor else None}}

    def overlays(self) -> dict:
        """Your pieces that can be taken, and holes in your camp, while it is your turn. They come later and fainter as you improve."""
        setting = self.room.settings["overlays"]
        if setting == "off" or self.result or self.board.turn != self.you:
            return super().overlays()
        eyes = (skills.get(self.room.store, "loose").rating + skills.get(self.room.store, "threats").rating) / 2
        faded = 0.0 if setting == "on" else max(0.0, min(1.0, (eyes - FULL) / (GONE - FULL)))
        if faded >= 1:
            return super().overlays()
        return {"threats": [t.mark() for t in overlay.threats(self.board, self.you)], "weak": [chess.square_name(s) for s in overlay.weak_squares(self.board, self.you)],
                "strength": round(1 - 0.75 * faded, 2), "after": round(3000 + 15000 * faded)}

    # -- the game -------------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        self.room.noted = 0
        await self.room.show()
        if not self.board.move_stack and (said := banter.hello(self.room.store, self.foe.id, self.room.rng, table=self.foe.visitor and self.fen is not None)):
            await self.room.foe_says(self.foe, said)
        await self._next()

    async def resume(self, result: dict) -> None:
        """Back from a conversation. A better move takes the place of the old one."""
        if (move := result.get("move")) and self.board.move_stack and self.board.turn != self.you:
            self.board.pop()
            self.board.push(move)
            self.curve.pop(self.board.ply(), None)  # what the first move was worth is no part of this game any more
            self._store()
        await self.room.show()
        await self._next()

    async def _next(self) -> None:
        """Somebody has moved. Who is next, or is it over?"""
        if self.result:
            return
        if end := self.board.outcome(claim_draw=True):
            won = None if end.winner is None else end.winner == self.you
            return await self._finish("drawn" if won is None else "won" if won else "lost", ENDS[end.termination])
        if self.board.turn == self.you:
            if self.limit and len(self.times) >= self.limit and (len(self.times) >= self.limit + 5 or not self._in_a_fight()):
                return await self._finish("stopped", f"after {words.number(len(self.times))} moves")
            self.room.spawn(self._ahead(self.board.copy()))
        else:
            self._stop()
            self.task = self.room.spawn(self._answer())

    def _in_a_fight(self) -> bool:
        """Something is still to be taken or taken back. Nobody breaks off a game there."""
        b, last = self.board, self.board.peek()
        before = b.copy()
        before.pop()
        return b.is_check() or before.is_capture(last) or any(exchange(b, s, not b.color_at(s)) > 0 for s in chess.SquareSet(b.occupied & ~b.kings))

    async def _ahead(self, board: chess.Board) -> None:
        """Think while the student thinks, so that the answer to their move comes quickly."""
        lines = await self.room.analyst.lines(board, 3)
        self.curve[board.ply()] = round(lines[0].win)

    def _stop(self) -> None:
        """No more thinking about the old position. The task that ends the game must not cancel itself."""
        if self.task and not self.task.done() and self.task is not asyncio.current_task():
            self.task.cancel()
        self.task = None

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.result or self.board.turn != self.you:
            return await self.room.show()
        self.unsure = False
        before = self.board.copy()
        self.easy.append(moments.forced(before, move))
        self.times.append(ms)
        self.board.push(move)
        self._store()
        self.room.face = "calm"
        await self.room.show()
        self._stop()
        self.task = self.room.spawn(self._watch(before, move, ms))

    async def _watch(self, before: chess.Board, move: chess.Move, ms: int) -> None:
        """What was that move worth, and is it worth a word?"""
        v = await judge(self.room.analyst, before, move)
        common = await moments.common(self.room.people, v, self.room.rating) if v.is_mistake else None
        settings = self.room.settings
        self.verdict = v
        self.curve[before.ply()], self.curve[before.ply() + 1] = round(v.win_before), round(v.win_after)
        self.room.spawn(level.learn(self.room.store, self.room.people, before, move, self.rating))
        if v.is_mistake:
            skills.learn(self.room.store, v.plain or v.idea.id, False, self.room.rating, 0.6)
        if self.trap:
            walked_in = v.is_mistake and v.kind == "allowed" and v.idea.id in opponents.SPECIALITY[self.foe.attacks]
            self.traps["seen"] += not walked_in
            self.trap = None
            if not walked_in:
                skills.learn(self.room.store, self.foe.attacks, True, self.room.rating, 0.6)
        choice = moments.choose(v, common, setting=settings["interrupts"], stops=self.stops, mood=self.room.mood, working_on=self.room.working_on, weak=set(plan.weak_points(self.room.store)))
        async with self.room.lock:
            if self.room.top is not self or not self.board.move_stack or self.board.peek() != move:
                return
            if choice.stop:
                self.stops.append(before.ply())
                await self.room.push(Moment(self.room, v, self.who, ms=ms, usual_ms=self._usual(), game=self.id, setback=self._setback(before, move), share=common.here if common else None))
                self.watched += 1
                return
            if choice.note:
                self.let_go = before.ply()
                self.notes.append(self._write_down(v, ms))
                await self.room.note()
            elif await self._good(v):
                await self.room.note()
            if len(self.times) >= BOOK and moments.hurried(self.times, self.easy) and not self.paced:
                await self._pace()
            self.watched += 1
            if self.board.outcome(claim_draw=True):
                return await self._next()
        if self.room.answers:
            await self._answer()

    def _usual(self) -> int | None:
        long = [t for t, e in zip(self.times[:-1], self.easy[:-1], strict=True) if t and not e]
        return int(statistics.median(long)) if len(long) >= 4 else None

    def _setback(self, before: chess.Board, move: chess.Move) -> bool:
        """Has something gone wrong with their last two moves? Material counts, unless they are just taking it back, and so does
        the curve, even when the other side has given some of it back since."""
        earlier, after = before.copy(), before.copy()
        for _ in range(min(4, len(earlier.move_stack))):
            earlier.pop()
        after.push(move)
        then, now = self.curve.get(earlier.ply()), self.curve.get(before.ply())
        slipped = any(self.curve.get(i, 0) - self.curve.get(i + 1, 100) >= 12 for i in range(max(0, before.ply() - 4), before.ply()) if (i % 2 == 0) == self.you)
        return slipped or material(after, self.you) < material(earlier, self.you) or then is not None and now is not None and then - now >= 10

    def _write_down(self, v: Verdict, ms: int) -> int:
        return memory.note(self.room.store, v, "game", self.id, ms)

    async def _good(self, v: Verdict) -> bool:
        """A move worth remembering: needed, and not one that everybody at this level finds."""
        if v.label != "best" or len(v.best) < 2 or v.best[0].win - v.best[1].win < 15 or v.win_before > 92:
            return False
        c = await moments.common(self.room.people, v, self.room.rating)
        if c.here > 35:
            return False
        good = self.room.store.get("good", [])
        self.room.store.put("good", [*good[-200:], {"game": self.id, "ply": v.board.ply(), "fen": v.board.fen(), "move": v.move.uci(), "share": round(c.here)}])
        return True

    async def _pace(self) -> None:
        """They are playing faster than they can think. Say it once, and slow the game down."""
        self.paced, self.slower = True, 1.7
        last = [t for t in self.times[-4:]]
        fact = Fact("pace", "time", f"Your last {words.number(len(last))} moves took {words.number(max(1, round(sum(last) / 1000)))} seconds together.", 0, data={"seconds": round(sum(last) / 1000)})
        await self.room.tell(Brief(act="pace", facts=(fact,), ask=None, words=26, names=self.who, now=self.board, fallback=(fact.text + " I have time. Do you?",),
                                   job="They are playing very fast. Mention it with the fact, drily and kindly, and slow them down. Say nothing about the position."))

    async def _answer(self) -> None:
        """The opponent thinks and moves. The student may talk or take back in the meantime."""
        started, board = time.monotonic(), self.board.copy()
        choice = await opponents.choose(self.foe, self.rating, board, self.room.people, self.room.analyst, self.room.rng, self.room.rating, self.slower)
        await asyncio.sleep(max(0.0, choice.ms / 1000 * self.room.tempo - (time.monotonic() - started)))
        async with self.room.lock:
            if self.room.top is not self or self.result or self.board.fen() != board.fen():
                return
            self.board.push(choice.move)
            self._store()
            if choice.trap:
                self.trap = choice.trap
                self.traps["set"] += 1
            await self.room.show()
            await self._banter(board, choice.move)
            await self._next()

    async def _banter(self, before: chess.Board, move: chess.Move) -> None:
        """A word across the board when a piece has changed hands for nothing. At most one of each kind per game."""
        won = VALUE[before.piece_type_at(move.to_square) or chess.PAWN] >= 3 and not self.board.is_attacked_by(self.you, move.to_square)
        self.balance.append(sum(VALUE[p.piece_type] * (1 if p.color == self.you else -1) for p in self.board.piece_map().values() if p.piece_type != chess.KING))
        lost = len(self.balance) >= 3 and self.balance[-1] - self.balance[-3] >= 3 and not before.is_capture(move)
        event = "took" if won and before.is_capture(move) else "ouch" if lost else None
        if event and event not in self.said and self.room.rng.random() < 0.6 and (said := banter.line(self.room.store, self.foe.id, event, self.room.rng)):
            self.said.add(event)
            await self.room.foe_says(self.foe, said)
        if won and before.is_capture(move) and self.let_go == before.ply() - 1 and self.owned < 3 and self.room.settings["interrupts"] in ("some", "many"):
            self.owned += 1  # she has seen it, and did not stop the game for it: that should not look as if nobody had been watching
            await asked.say(self, "for_later", asked.line(self, "for_later", piece=chess.piece_name(before.piece_type_at(move.to_square))))

    def _store(self) -> None:
        self.room.store.set("games", self.id, moves=[m.uci() for m in self.board.move_stack], curve=self._line())

    def _line(self) -> list[int | None]:
        """The curve as it is stored: from the first position of this game."""
        return [self.curve.get(self.start + i) for i in range(len(self.board.move_stack) + 1)]

    async def _fill_in(self) -> None:
        """Positions that went by too quickly to be looked at. The curve of a finished game has no holes."""
        board, moves = self.board.copy(), list(self.board.move_stack)
        for i in range(len(moves), -1, -1):
            if self.curve.get(self.start + i) is None:
                win = 50.0 if board.is_game_over() and not board.is_checkmate() else (0.0 if board.is_checkmate() else (await self.room.analyst.lines(board, 1, nodes=60_000))[0].win)
                self.curve[self.start + i] = round(win if board.turn == self.you else 100 - win)
            if i:
                board.pop()
        self.room.store.set("games", self.id, curve=self._line())

    async def _chances(self) -> float:
        """The student's chance to win from here."""
        if self.curve.get(self.board.ply()) is None:
            win = (await self.room.analyst.lines(self.board, 1))[0].win
            self.curve[self.board.ply()] = round(win if self.board.turn == self.you else 100 - win)
        return self.curve[self.board.ply()]

    async def _finish(self, result: str, reason: str) -> None:
        self._stop()
        self.result, self.reason = result, reason
        s = self.room.store
        s.set("games", self.id, result=result, reason=reason, ended=s.stamp(), curve=self._line())
        self.room.spawn(self._fill_in())
        self.notes = [r["id"] for r in memory.moments(s, self.id) if not r["solved"]]
        cards.from_game(s, self.id)
        if self.lesson:
            await self.room.show()
            return await self.room.tell(Brief(act="short_game_over", ask=False, words=18, names=self.who, now=self.board, job="The short game is over; you have seen enough. Say so in a few words, without judging it.", fallback=("That is enough. I have seen what I wanted to see.",)))
        level.settle(s)
        early = reason == "resignation" and result == "lost" and (self.curve.get(self.board.ply()) or 0) >= STILL_THERE
        if said := banter.line(s, self.foe.id, "given" if early else {"won": "lost", "lost": "won", "drawn": "drawn"}[result], self.room.rng):
            await self.room.foe_says(self.foe, said)
        rng, recent, one = self.room.rng, s.recent(n=compose.FAR), len(self.notes) == 1
        how = self.reason.removeprefix("by ")
        kind = "resigned_early" if early else f"{result}_resigned" if reason == "resignation" else result
        text = self.room.pick(compose.lines(kind, foe=self.foe.name, he=self.who.he, how=how))
        facts = [Fact("result", "result", text, 0, data={"result": result, "reason": reason})]
        if self.traps["set"] >= 2:
            text += f" {self.foe.name} set {words.number(self.traps['set'])} traps, and you saw {words.number(self.traps['seen']) if self.traps['seen'] else 'none'} of them."
        elif not early and (told := tale.lines(self.curve, result)):
            text += f" {self.room.pick(told)}"
        if self.notes:
            count = compose.moments(self._at(), words.number(len(self.notes)), recent, rng) if rng.random() < 0.7 else ""
            text += f" {count}\n{self.room.pick(compose.shall_we(count, 'it' if one else 'them'))}" if count else f"\n{self.room.pick(compose.LINES['talk_now'])}"
        elif not early:  # who stopped in a level position has heard enough
            told = s.value("select count(*) from mistakes where game = ? and told = 1", self.id)
            text += f" {self.room.pick(compose.lines('talked' if told else 'no_notes'))}"
        await self.room.show()
        await self.room.tell(Brief(act="game_over", job="", by_hand=True, facts=tuple(facts), names=self.who, fallback=(text,)))
        await self.room.show()

    def _at(self) -> list[int]:
        """The numbers of the moves she has kept a question about."""
        return [chess.Board(r["fen"]).fullmove_number for r in sorted(memory.moments(self.room.store, self.id), key=lambda r: r["ply"]) if r["id"] in self.notes]

    # -- talk and buttons -----------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, "They are in the middle of a game.", self.board)
        if heard.intent in ("hint", "tell_me", "question", "was_it_ok", "why_not") and not self.result and self.board.turn == self.you and self._aloud(heard) and _SHALL.search(text) and not _WHAT_IF.search(text):
            heard.intent = "chat"  # "should I castle?" The answer is a question: what does the other side do then?
        match heard.intent:
            case "takeback":
                await self.on_act("takeback", {})
            case "hint" | "tell_me" | "no_idea" if not self.result:
                await asked.think(self, self.board, text)
            case "resign" if not self.result and ("?" in text or not _I_RESIGN.search(text) or len(text.split()) > 6):  # "should I resign?" is a question, and "I give up, I am not made for this" says how they feel
                await self._shall_i_resign()
            case "resign":
                await self.on_act("resign", {})
            case "tell_me" | "hint" | "no_idea" if self.notes:  # the game is over, and they want to know: that is what the talk is for
                self.room.offer = "start_review", {}
                await asked.say(self, "offer", asked.line(self, "look_through"))
            case "was_it_ok":
                await self.was_it_ok(heard.text)
            case "explains" | "answers" | "chat" if not self.result and self.board.turn == self.you and self._aloud(heard):
                await self._think_aloud(heard.mentions, text)
            case _:
                await talk.reply(self, heard)

    async def _draw_offered(self) -> None:
        """Whoever stands better plays on, and so does everybody as long as the game has hardly begun."""
        win, n = await self._chances(), self.board.fullmove_number
        yes = win >= 62 or win >= 44 and n >= 25 and n - self.offered >= 8
        self.offered = n
        await self.room.foe_says(self.foe, self.room.pick(banter.DRAW[yes]))
        if yes:
            await self._finish("drawn", "agreement")

    async def _shall_i_resign(self) -> None:
        """An honest word about the game, and the decision stays theirs: both buttons are there."""
        win = await self._chances()
        self.unsure = True
        await asked.say(self, "resign", asked.line(self, "resign_better" if win >= 60 else "resign_level" if win >= STILL_THERE else "resign_behind" if win >= 3 else "resign_lost"))

    async def _think_aloud(self, mentions: list, text: str) -> None:
        """They think aloud before they move. She asks the same thing whether the idea is good or bad. Whoever asks again gets to see it played out."""
        if self.room.store.last_act() == "aloud" and lookup.QUESTION.search(text) and (move := words.definite(mentions, self.board, foe=False)):
            return await self.room.push(Explore(self.room, self.board, move, self.who, game=self.id))
        await self.room.tell(Brief(act="aloud", job="", by_hand=True, names=self.who, now=self.board, fallback=compose.lines("aloud", foe=self.foe.name, he=self.who.he, his=self.who.his)))
        await self.room.show()

    async def was_it_ok(self, text: str) -> None:
        """"Was that okay?" An ordinary move gets a plain answer. A mistake is worth a talk: now, if it is not too late, or after the game."""
        start, moves = chess.Board(self.fen) if self.fen else chess.Board(), list(self.board.move_stack)
        i = asked.named(text, start, moves, self.who, dict(enumerate(self._line())))
        ahead = words.moves_in(text, [self.board], self.who) if not self.result and self.board.turn == self.you else []
        if words.definite(ahead, self.board, foe=False) and (i is None or lookup.OPENS.match(text) and not re.search(r"\bwas\b|\bdid\b", text, re.I)):  # "is d3 okay here?" Not played yet
            return await self._think_aloud(ahead, text)
        if i is None:
            i = asked.last_of(text, start, moves, self.who)
        if i is None and asked.points(text) and not re.search(r"\b(?:that|this|last)\b", text, re.I):
            return await asked.say(self, "was_it_ok", asked.line(self, "which_one"))
        if i is None:
            theirs = bool(asked.THEIRS.search(text))
            i = next((k for k in reversed(range(len(moves))) if ((k % 2 == 0) == (start.turn == self.you)) != theirs), None)
        if i is None:
            return await asked.say(self, "was_it_ok", asked.line(self, "which_one"))
        before = start
        for m in moves[:i]:
            before.push(m)
        v = await asked.look(self, before, moves[i])
        if v.is_mistake and before.turn == self.you:
            if i == len(moves) - 1 and not self.result:
                self._stop()
                return await self.room.push(Moment(self.room, v, self.who, usual_ms=self._usual(), game=self.id, setback=self._setback(before, moves[i])))
            if not self.room.store.value("select count(*) from mistakes where game = ? and fen = ?", self.id, before.fen()):
                self.notes.append(self._write_down(v, None))
                await self.room.note()
            return await asked.say(self, "was_it_ok", asked.line(self, "in_the_book"))
        await asked.say(self, "was_it_ok", asked.worth(self, v, asked.swapped(before, moves[i:])))

    def rephrase(self) -> str:
        last = self.room.store.last_act()
        if last == "answer" and (told := self.room.explained):  # a rule or an idea she has explained
            other = [t for t in (*told.more, *told.ways) if t not in self.room.store.recent(n=3)]
            return self.room.pick(other) if other else ""
        if self.result:
            return ""
        if last in ("think", "threat") and self.pointed and self.asked and self.asked[0] == self.board.fen():  # where to look, asked another way
            ways = aloud(self.pointed) if self.pointed.reveals >= 2 else [f"{self.pointed.text} {q}" for q in self.pointed.data["ask"]]
            before = self.room.store.recent(n=1)[0]
            return f"{asked.line(self, 'in_other_words')} {self.room.pick([w for w in ways if w not in before] or ways)}"
        return asked.line(self, "aloud_again" if last == "aloud" else "ask_precisely")

    def _aloud(self, heard) -> bool:
        return "line" in heard.reasons or bool(re.search(r"\bcastl\w*", heard.text, re.I)) and any(self.board.is_castling(m) for m in self.board.legal_moves) or any(0 < len([m for m in x.own_moves if m in self.board.legal_moves or m in self.board.pseudo_legal_moves]) <= 4 for x in heard.mentions)

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "offer_draw" if not self.result:
                await self._draw_offered()
            case "look_back" if not self.result and self.board.turn == self.you:  # a move she had only written down, and they want to talk about it now
                row = self.room.store.row("select * from mistakes where id = ? and game = ?", args.get("id"), self.id)
                if not row:
                    return False
                v = await judge(self.room.analyst, chess.Board(row["fen"]), chess.Move.from_uci(row["played"]))
                await self.room.push(Moment(self.room, v, self.who, ms=row["ms"], game=self.id, source="review", row=row["id"]))
            case "takeback" if not self.result and len(self.board.move_stack) >= (2 if self.board.turn == self.you else 1):
                self._stop()
                self.board.pop()
                if self.board.turn != self.you:
                    self.board.pop()
                self._store()
                await self.room.show()
                await self.room.tell(Brief(act="takeback", job="", by_hand=True, names=self.who, now=self.board,
                                           fallback=compose.lines("takeback", move="", piece="", foe=self.foe.name, he=self.who.he, him=self.who.him, his=self.who.his)))
            case "hint" if not self.result:
                await asked.think(self, self.board)
            case "resign" if not self.result:
                if self.unsure or self.lesson or (win := await self._chances()) < STILL_THERE:
                    return await self._finish("lost", "resignation") or True
                self.unsure = True
                await asked.say(self, "resign", asked.line(self, "resign_better" if win >= 60 else "resign_level"))
            case "play_on" if self.unsure:
                self.unsure = False
                await self.room.show()
            case "rematch":
                await self.room.go(Game.against(self.room, self.foe.id, not self.you))
            case "on" if self.lesson:
                await self.room.pop(done=[])
            case "start_review" if self.result:
                from luft.scenes.review import Review

                await self.room.go(Review(self.room, self.id, straight=True))
            case "leave":
                self._stop()
                await self.room.home()
            case _:
                return False
        return True

    async def leave(self) -> None:
        """An unfinished game stays in the database and can be taken up again."""
        self._stop()
        if not self.result and len(self.board.move_stack) < 2:
            self.room.store.sql.execute("delete from games where id=?", (self.id,))
