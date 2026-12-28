"""One mistake, from "what were you thinking?" to the second try. The heart of Luft.

    ask ─► (probe) ─► hint 1 ─► 2 ─► 3 ─► show ─► retry ─► close
                        └── simple: the same idea with fewer pieces

She always asks before she explains. Each hint gives away a little more, and only when the student is still stuck. The
student can answer in words or by moving the opponent's piece. They can take the move back or play on at any time.
What happens next is decided here, by code; the language model only finds the words.
"""

from __future__ import annotations

import chess

from luft.board import words
from luft.board.facts import mistake_facts
from luft.board.judge import judge
from luft.board.model import Fact, Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.board.simplify import simplify
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.tutor import answers, compose, diagnosis
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief

GIVES_IT_AWAY = r"\b(mistakes?|wrong|blunders?|bad|careful|trouble|danger\w*|problem\w*|unfortunate\w*|sure about|oops|regret|threat\w*|miss(?:ed|ing)?|overlook\w*)\b"
TRIES = 3  # second tries before she offers to show it


class Moment(Scene):
    name = "moment"

    def __init__(self, room, verdict: Verdict, names: Names, *, ms: int | None = None, usual_ms: int | None = None, game: int | None = None,
                 source: str = "game", row: int | None = None):
        super().__init__(room)
        self.v, self.who, self.ms, self.game, self.source, self.row = verdict, names, ms, game, source, row
        self.after = verdict.board.copy()
        self.after.push(verdict.move)
        self.facts: list[Fact] = mistake_facts(verdict, names, ms)
        self.diagnosis = diagnosis.Diagnosis()
        diagnosis.from_board(self.diagnosis, verdict, ms, usual_ms)
        self.stage, self.level, self.hints, self.tries = "ask", 0, 0, 0
        self.probed = self.told = self.solved = False
        self.words = ""  # how the student explained the move, in their own words
        self.simple = None
        self.second: Verdict | None = None  # the latest second try that did not work

    # -- what the student sees ------------------------------------------------------------------------------------------

    @property
    def names(self) -> Names:
        return self.who

    @property
    def game_id(self) -> int | None:
        return self.game

    @property
    def missed(self) -> bool:
        """The student walked past something of their own; nobody punishes the move."""
        return self.v.kind == "missed"

    def view(self) -> View:
        you, foe = chess.COLOR_NAMES[self.who.you], chess.COLOR_NAMES[not self.who.you]
        if self.stage == "simple":
            return View(chess.Board(self.simple.fen), self.who.you, chess.COLOR_NAMES[chess.Board(self.simple.fen).turn], "simple", self._task())
        if self.stage == "retry" or (self.stage == "hint" and self.missed):
            return View(self.v.board, self.who.you, you, "game", self._task())
        return View(self.after, self.who.you, foe if self.stage == "hint" else None, "game", self._task())

    def _task(self) -> str:
        """One plain line under the board: what can I do now?"""
        if self.stage == "simple":
            return "Fewer pieces, same idea. Play the move."
        if self.stage == "retry":
            return "One move earlier. Your turn."
        if self.stage == "hint":
            return "Tell me, or play it." if self.missed else f"Tell me, or move {self.who.foe}'s piece to show me."
        return ""

    def buttons(self) -> list[Button]:
        keep = Button("play_on", "Keep my move" if self.stage != "retry" else "Keep the old move")
        if self.stage in ("ask", "probe"):
            return [Button("takeback", "Take it back"), keep]
        if self.stage == "simple":
            return [Button("hint", "A hint"), Button("back", "Back to my game", "primary")]
        if self.stage == "retry":
            return ([Button("show", "Show me")] if self.tries >= 2 or self.told else []) + [keep]
        more = Button("hint", "Another hint", "primary") if self.level < 3 else Button("show", "Show me", "primary")
        easier = [Button("simpler", "Something simpler")] if self.level >= 2 and self.simple is None else []
        return [more, *easier, Button("takeback", "Take it back"), keep]

    # -- the conversation -----------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        v, store = self.v, self.room.store
        if self.row is None:
            self.row = store.add(
                "mistakes", game=self.game, ply=v.board.ply(), at=store.stamp(), source=self.source, fen=v.board.fen(), played=v.move.uci(),
                reply=v.reply.moves[0].uci() if v.reply.moves else None, better=v.best[0].moves[0].uci(), idea=v.idea.id, kind=v.kind,
                win_before=v.win_before, win_after=v.win_after, ms=self.ms, family=self.diagnosis.family)
        store.set("mistakes", self.row, told=1)
        await self.room.look("leaning", True)
        known, secret = ladder(self.facts, 0)
        await self.room.tell(Brief(
            act="ask", angle="ask", facts=known, secret=secret, ask=True, words=24, names=self.who, now=self.after, before=v.board, forbid=GIVES_IT_AWAY,
            job="You have stopped the game after their move. Find out what they were thinking when they played it. You are curious, nothing more: do not say or hint that anything is wrong with the move, and do not comment on it.",
            fallback=compose.lines("ask", **self._slots())), cues=[[]])
        self.face_up("listening")

    def face_up(self, face: str) -> None:
        self.room.face, self.room.busy = face, False

    def _slots(self) -> dict[str, str]:
        b, m = self.v.board, self.v.move
        return {"move": words.say(b, m), "piece": chess.piece_name(b.piece_type_at(m.from_square)), "foe": self.who.foe, "he": self.who.he, "him": self.who.him, "his": self.who.his}

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"The student played {words.say(self.v.board, self.v.move)}. The tutor just said: \"{last[0] if last else ''}\""

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context(), self.after, self.v.board)
        if self.stage in ("ask", "probe"):
            return await self._thinking(heard)
        if await self._wish(heard):
            return
        if self.stage == "retry":
            named = [m for x in heard.mentions for m in x.own_moves if m in self.v.board.legal_moves]
            if named:
                return await self._again(named[0], None)
            return await talk.reply(self, heard)
        await self._answer(heard)

    async def _wish(self, heard: Heard) -> bool:
        """The student wants something other than to answer."""
        match heard.intent:
            case "takeback":
                await self.on_act("takeback", {})
            case "play_on":
                await self.on_act("play_on", {})
            case "tell_me":
                await (self._show() if self.level >= 2 or self.stage == "retry" else self._hint(heard))
            case "simpler":
                await self._simpler()
            case "hint" | "no_idea":
                await (self._hint(heard) if self.stage != "retry" else self._nudge(heard))
            case "why_not" | "question" | "goal" | "quiet" | "resign":
                await talk.reply(self, heard)
            case "feeling":
                await talk.reply(self, heard)
            case _:
                return False
        return True

    async def _thinking(self, heard: Heard) -> None:
        """They have answered the question about their thinking, or have chosen not to."""
        if heard.intent in ("takeback", "play_on", "resign", "quiet", "goal"):
            await self._wish(heard)
            return
        if not self.words and heard.reasons:
            self.words = next(iter(heard.reasons.values()))
        diagnosis.from_words(self.diagnosis, heard)
        self._save()
        # Perhaps they have seen it themselves while they were talking.
        if not self.missed and (heard.problem or any(x.foe_moves for x in heard.mentions)):
            if await answers.assess(self.room.llm, self.v, heard, self._truth()) == "found":
                return await self._found(heard, alone=True)
        if not self.probed and self.diagnosis.lead < 1.5 and heard.intent not in ("feeling", "tell_me", "why_not"):
            self.probed, self.stage = True, "probe"
            known, secret = ladder(self.facts, 0)
            options = tuple(q.format(foe=self.who.foe) for q in diagnosis.question(self.diagnosis))
            return await self.room.tell(Brief(
                act="probe", angle="probe", facts=known, secret=secret, heard=heard.text, ask=True, words=26, names=self.who, now=self.after, before=self.v.board,
                forbid=GIVES_IT_AWAY, fallback=options,
                job=f"You do not understand their thinking yet. Ask one short follow-up that settles this: {' / '.join(options[:2])} Do not say or hint that anything is wrong."), cues=[[]])
        await self._hint(heard)

    def _truth(self) -> list[Fact]:
        """The answer in words, to compare the student's answer with."""
        return [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1] + [f for f in self.facts if f.reveals in (2, 3)]

    async def _hint(self, heard: Heard | None = None, part: bool = False) -> None:
        if self.stage == "simple":
            return await self._point()
        if self.level >= 3:
            return await self._show()
        self.level, self.hints, self.stage = self.level + 1, self.hints + 1, "hint"
        known, secret = ladder(self.facts, self.level)
        fresh = tuple(f for f in known if f.reveals == self.level)
        past = ()
        if self.level == 1 and self.v.kind == "allowed":
            past = tuple(memory.similar(self.room.store, self.v.idea.id, self.game))
            self.remembered = bool(past)
        job = {
            1: "Give them a first, general hint: point their attention, do not solve it. End with a question they can answer by looking at the board.",
            2: "They are still looking. Give them a little more, then ask again in a different way.",
            3: "They are stuck. Tell them nearly everything in the facts and ask for the last step only.",
        }[self.level]
        if part:
            job = "They have found a part of it. Take what they said as true only as far as the facts say so, and ask for the part that is missing."
        if past:
            job += " You may remind them of the memory, briefly, if it helps them see it."
        if self.missed:
            job += " This is about a chance they had themselves, one move earlier, before they moved."
        said = await self.room.tell(Brief(
            act=f"hint{self.level}", angle="hint", facts=fresh, known=known, memories=past, secret=secret, heard=heard.text if heard else "", ask=True, words=36,
            names=self.who, now=self.v.board if self.missed else self.after, before=self.v.board, job=job),
            cues=[self._drawing(fresh)])
        self.remembered = any(s.memories for s in said)
        self.face_up("listening")
        await self.room.show()

    remembered = False

    def _drawing(self, facts) -> list[dict]:
        """At the first hint the board stays clean; later the rings appear."""
        return [CLEAR, *draw(facts)] if self.level >= 2 else [CLEAR]

    async def _answer(self, heard: Heard) -> None:
        """They say what the opponent can do."""
        if self.missed:
            named = [m for x in heard.mentions for m in x.own_moves if m in self.v.board.legal_moves]
            if named:
                return await self._again(named[0], None)
        verdict = await answers.assess(self.room.llm, self.v, heard, self._truth())
        if verdict == "found":
            return await (self._second_look(heard) if self.missed else self._found(heard))
        if verdict == "partly" and self.level < 3:
            return await self._hint(heard, part=True)
        theirs = [m for x in heard.mentions for m in x.foe_moves if m in self.after.legal_moves]
        if theirs and not self.missed:
            return await self._other(theirs[0], heard)
        await self._hint(heard)

    async def _second_look(self, heard: Heard) -> None:
        """They know what they missed; now they can play it."""
        self.stage = "retry"
        await self.room.tell(Brief(act="again", angle="found", facts=tuple(f for f in self.facts if f.reveals <= 3), heard=heard.text, ask=None, words=20, names=self.who,
                                   now=self.v.board, job="They have it. Confirm in a few words and let them play it on the board.", fallback=compose.lines("found", **self._slots())), cues=[[CLEAR]])
        await self.room.show()

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.stage == "simple":
            return await self._simple_move(move)
        if self.stage == "retry" or self.missed:
            return await self._again(move, ms)
        if answers.by_board(self.v, move):
            return await self._found(None)
        await self._other(move, None)

    async def _other(self, move: chess.Move, heard: Heard | None) -> None:
        """They show another move of the opponent. Is it just as strong, does it hurt a little, or not at all?"""
        line = (await self.room.analyst.lines(self.after, 1, only=(move,)))[0]
        mine = 100 - line.win
        said = heard.text if heard else f"({self.who.foe} plays {words.say(self.after, move)})"
        if mine <= self.v.win_after + 5:
            # Not the engine's first choice, but it does the same damage. Then it is a right answer.
            self.v = Verdict(self.v.board, self.v.move, self.v.win_before, mine, self.v.label, self.v.best, line, await self._idea(line), "allowed", self.v.standing)
            self.facts = mistake_facts(self.v, self.who, self.ms)
            return await self._found(heard)
        harmless = mine >= self.v.win_before - 5
        fact = Fact("other", "line", f"{words.say(self.after, move, self.who)[:1].upper()}{words.say(self.after, move, self.who)[1:]} is possible, " + (
            "but it does not hurt you." if harmless else "and you would not like it, but there is something stronger."), 1, self.after.fen(), data={"move": move.uci(), "win": mine})
        _, secret = ladder(self.facts, self.level)
        await self.room.tell(Brief(
            act="not_that", angle="hint", facts=(fact,), known=(fact, *ladder(self.facts, self.level)[0]), secret=secret, heard=said, ask=None, words=26, names=self.who, now=self.after,
            before=self.v.board, job="They show you a move of the opponent, but it is not the one you mean. Say what is true about it and send them looking again.",
            fallback=compose.lines("not_that", **self._slots()) if harmless else (fact.text,)), cues=[[play(self.after, move), {"do": "wait", "ms": 900}, place(self.after, "game")]])
        self.level = min(self.level, 2)
        self.face_up("listening")
        await self.room.show()

    async def _idea(self, line: Line):
        return find_idea(self.after, line)

    # -- found, or shown ------------------------------------------------------------------------------------------------

    async def _found(self, heard: Heard | None, alone: bool = False) -> None:
        """They have seen what the opponent can do. Confirm it and give the move back."""
        blow = [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1]
        past = () if self.remembered else tuple(memory.similar(self.room.store, self.v.idea.id, self.game))
        praise = "they saw it without any help" if alone else "they found it after one general hint" if self.hints <= 1 and self.v.idea.gain >= 3 else ""
        job = "They have found it. First line: confirm it in a few plain words with the fact. Second line: you have put the pieces back to the position before their move; hand it over to them."
        if past:
            job += " You may connect it with the memory in the first line."
        reply = self.v.reply.moves[0]
        self.stage = "retry"
        await self.room.tell(Brief(
            act="found", angle="found", facts=tuple(blow), known=tuple(self.facts), memories=past, heard=heard.text if heard else f"(they play {self.who.foe}'s move on the board)", ask=None,
            praise=praise, words=26, lines=2, exactly=True, names=self.who, now=self.after, before=self.v.board, job=job, fallback=(
                f"{self.rng_line('found')}\n{self.rng_line('again')}",)),
            cues=[[CLEAR, play(self.after, reply), *draw(blow)], [CLEAR, place(self.v.board, "game")]])
        self.face_up("calm")
        await self.room.show()

    def rng_line(self, kind: str) -> str:
        recent = " ".join(self.room.store.recent(n=20))
        options = [x for x in compose.lines(kind, **self._slots()) if x not in recent] or list(compose.lines(kind, **self._slots()))
        return self.room.rng.choice(options)

    async def _show(self) -> None:
        """Play it out, move by move, and then let them try again. In the second try, show the better move."""
        if self.stage == "retry":
            return await self._show_better()
        self.told = True
        steps = [f for f in self.facts if f.reveals == 4 and f.kind in ("answer", "line", "count")][:5]
        if self.missed:
            return await self._show_better()
        self.stage = "retry"
        await self._tell_steps("show", steps, self.after, "Show them what the opponent can do, move by move, while you slide the pieces.")
        await self.room.tell(Brief(act="again", angle="found", words=16, ask=None, names=self.who, now=self.v.board, facts=(), fallback=compose.lines("again", **self._slots()),
                                   job="You have put the pieces back to the position before their move. Hand it over to them in a few words."), cues=[[CLEAR]])
        self.face_up("calm")
        await self.room.show()

    async def _tell_steps(self, act: str, steps: list[Fact], start: chess.Board, job: str) -> None:
        cues, after, board = [], [], start.copy()
        for f in steps:
            beat = [CLEAR]
            if uci := f.data.get("move"):
                move = chess.Move.from_uci(uci)
                if move in board.legal_moves:
                    beat.append(play(board, move))
                    board = board.copy()
                    board.push(move)
            cues.append([*beat, *draw([f])])
            after.append(board)
        await self.room.tell(Brief(act=act, angle="tell", steps=tuple(steps), facts=tuple(steps), ask=False, words=22, names=self.who, now=start, before=self.v.board, after=tuple(after), job=job), cues=cues)

    async def _show_better(self) -> None:
        self.told = True
        better = [f for f in self.facts if f.kind == "better"]
        move = self.v.best[0].moves[0]
        known = tuple(better) or (Fact("better", "better", f"{words.say(self.v.board, move)[:1].upper()}{words.say(self.v.board, move)[1:]} was the better move.", 4, self.v.board.fen(), data={"move": move.uci()}),)
        await self.room.tell(Brief(act="better", angle="tell", facts=known, ask=False, words=30, lines=2, names=self.who, now=self.v.board, job="They would like to know what you would have played. Tell them, with the reason if there is one in the facts."),
                             cues=[[CLEAR, play(self.v.board, move)], []])
        await self._close(move, None)

    # -- the second try -------------------------------------------------------------------------------------------------

    async def _again(self, move: chess.Move, ms: int | None) -> None:
        if move == self.v.move and not self.missed:
            return await self._insists()
        second = await judge(self.room.analyst, self.v.board, move)
        if second.label in ("best", "good") or (second.label == "inaccuracy" and second.drop < 0.5 * self.v.drop):
            return await self._close(move, second)
        self.tries, self.second, self.stage = self.tries + 1, second, "retry"
        await self._nudge(None)

    async def _insists(self) -> None:
        await self.room.tell(Brief(act="insists", angle="ask", ask=True, words=24, names=self.who, now=self.v.board, facts=ladder(self.facts, 0)[0], heard="(they play the same move again)",
                                   job="They have played the same move again. Ask, truly curious, what makes them trust it. They may keep it if they want.",
                                   fallback=("The same one. What do you see in it that I do not?", f"Again. Then you must have an answer ready for {self.who.foe}. Which one?")), cues=[[]])
        await self.room.show()

    async def _nudge(self, heard: Heard | None) -> None:
        """The second try has a hole of its own. Ask what the opponent does now, in general words."""
        if self.second is None:
            known = tuple(f for f in self.facts if f.reveals == 1)
            job = "They have the position before their move again and do not know what to play. Remind them of the idea they have to deal with, and ask what they could do about it. Do not name a move."
            secret = tuple(f for f in self.facts if f.kind == "better")
            board, before = self.v.board, self.v.board
        else:
            facts = mistake_facts(self.second, self.who, None)
            known, secret = ladder(facts, 1 if self.tries < 2 else 2)
            board = self.second.board.copy()
            board.push(self.second.move)
            before = self.second.board
            job = "They tried another move, and it has a hole too. Do not say which. Say briefly that this one has something as well, with the fact, and ask them to check it before they decide."
        await self.room.tell(Brief(act="nudge", angle="hint", facts=tuple(f for f in known if f.reveals), known=known, secret=secret, heard=heard.text if heard else "", ask=True, words=30, names=self.who, now=board,
                                   before=before, job=job), cues=[[play(before, self.second.move), {"do": "wait", "ms": 1500}, place(self.v.board, "game")] if self.second else [CLEAR]])
        self.face_up("listening")
        await self.room.show()

    async def _close(self, move: chess.Move, second: Verdict | None) -> None:
        """The hole is closed. One thought to keep, then the game goes on."""
        self.solved = second is not None
        facts = []
        if self.solved and not self.missed and (fact := await self._why_it_works(move)):
            facts.append(fact)
        facts.append(diagnosis.fact(self.diagnosis, self.v))
        alone = self.solved and self.hints <= 1 and self.tries == 0
        self._save()
        job = "They have found a good move themselves. " if self.solved else ""
        job += "Say what their new move does about it, if a fact says so. Then tell them in plain words how the first move came about, and leave them one small habit against it. This is a farewell to this moment: no question."
        await self.room.tell(Brief(act="close", angle="close", facts=tuple(facts), ask=False, words=30, lines=2, names=self.who, now=self.v.board, before=self.v.board, job=job,
                                   praise="they solved it with one general hint" if alone else "", fallback=(facts[-1].text,)), cues=[[CLEAR], []])
        await self.room.pop(move=move if self.solved or self.told else None, solved=self.solved)

    async def _why_it_works(self, move: chess.Move) -> Fact | None:
        """What has become of the blow, now that they play this instead?"""
        board = self.v.board.copy()
        board.push(move)
        blow = self.v.reply.moves[0]
        told = words.say(self.after, blow, self.who).split(",")[0]
        told = told[:1].upper() + told[1:]
        if blow not in board.legal_moves:
            return Fact("solved", "line", f"{told} is not possible any more.", 4, board.fen(), data={"move": blow.uci(), "legal": False})
        line = (await self.room.analyst.lines(board, 1, only=(blow,)))[0]
        if 100 - line.win >= self.v.win_before - 6:
            return Fact("solved", "line", f"{told} is still possible, but it does not hurt you any more.", 4, board.fen(), data={"move": blow.uci(), "legal": True, "win": 100 - line.win})
        return None

    # -- something simpler ----------------------------------------------------------------------------------------------

    async def _simpler(self) -> None:
        board, line = (self.v.board, self.v.best[0]) if self.missed else (self.after, self.v.reply)
        await self.room.look("thinking", True)
        self.simple = self.simple or await simplify(self.room.analyst, board, line, self.v.idea)
        if self.simple is None or self.stage == "simple":
            return await (self._point() if self.stage == "simple" else self._hint(None))
        self.stage = "simple"
        small = chess.Board(self.simple.fen)
        mover = "you" if small.turn == self.who.you else self.who.foe
        fact = Fact("simple", "simple", self.simple.caption, 1, self.simple.fen)
        await self.room.tell(Brief(act="simple", angle="hint", facts=(fact,), secret=(), ask=True, words=34, names=self.who, now=small,
                                   job=f"You have cleared the board and kept only the pieces that matter. Ask them to find the move for {mover} here, and let them play it on the board."),
                             cues=[[CLEAR, place(small, "simple")]])
        self.face_up("listening")
        await self.room.show()

    async def _point(self) -> None:
        """A hint in the simple position is a ring, not a speech."""
        small = chess.Board(self.simple.fen)
        targets = self.simple.idea.targets or (self.simple.line.moves[0].to_square,)
        await self.room.tell(Brief(act="point", angle="hint", ask=True, words=14, names=self.who, now=small, job="You draw a ring around what matters. Ask what can reach it, in a few words.",
                                   fallback=("What can get at this?", "Look here. Who can reach it?")), cues=[[{"do": "ring", "squares": [chess.square_name(s) for s in targets], "tone": "danger"}]])
        await self.room.show()

    async def _simple_move(self, move: chess.Move) -> None:
        small = chess.Board(self.simple.fen)
        if move != self.simple.line.moves[0]:
            line = (await self.room.analyst.lines(small, 1, only=(move,)))[0]
            if line.win < self.simple.line.win - 5:
                return await self._point()
        self.stage, self.level = "hint", max(self.level, 2)
        known, secret = ladder(self.facts, self.level)
        await self.room.tell(Brief(act="simple_found", angle="found", facts=tuple(f for f in known if f.reveals == 1), known=known, secret=secret, ask=True, words=26, lines=2, names=self.who, now=self.v.board if self.missed else self.after,
                                   heard="(they find the move in the small position)", job="They have found it with fewer pieces. The full position is back on the board now. Ask them to find the same thing there."),
                             cues=[[play(small, move)], [CLEAR, place(self.v.board if self.missed else self.after, "game")]])
        self.face_up("listening")
        await self.room.show()

    # -- buttons --------------------------------------------------------------------------------------------------------

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "takeback":
                self.stage = "retry"
                await self.room.tell(Brief(act="takeback", angle="chat", facts=ladder(self.facts, 0)[0], secret=ladder(self.facts, 0)[1], ask=None, words=22, names=self.who, now=self.v.board, before=self.v.board,
                                           job="They take their move back. You have put the pieces back. Before they choose again, give them one short thing to do first: look at the board from the opponent's side.",
                                           fallback=compose.lines("takeback", **self._slots())), cues=[[CLEAR, place(self.v.board, "game")]])
                await self.room.show()
            case "play_on":
                self._save()
                await self.room.tell(Brief(act="resume", angle="chat", ask=False, words=16, names=self.who, now=self.after, secret=ladder(self.facts, 0)[1],
                                           job="They want to keep their move and play on. That is fine with you; you will talk about it after the game. A few words.", fallback=compose.lines("resume", **self._slots())), cues=[[CLEAR]])
                await self.room.pop(move=None, solved=False)
            case "hint":
                await (self._nudge(None) if self.stage == "retry" else self._hint(None))
            case "show":
                await self._show()
            case "simpler":
                await self._simpler()
            case "back":
                self.stage = "hint" if self.level else "ask"
                await self.room.show()
            case _:
                return False
        return True

    def _save(self) -> None:
        self.room.store.set("mistakes", self.row, family=self.diagnosis.family, error=diagnosis.error(self.diagnosis, self.v), words=self.words, hints=self.hints, solved=int(self.solved))
