"""One mistake, from "what were you thinking?" to a better move the student can explain. The heart of Luft.

    ask ─► (probe) ─► hint 1 ─► 2 ─► 3 ─► show ─┐
                        │                       ├─► (split) ─► retry ─► why, or then ─► back to the game
                        └─► simple ─► found ────┘

She always asks before she explains. Then she says plainly that the move costs something, and leaves the finding to the
student: each hint gives away a little more, and only when they are still stuck. If the opponent can still play the same
thing after their better move and it only fails to one good answer, she plays it and asks for that answer ("then"). They
can answer in words or by moving the opponent's piece, take the move back or play on at any time. What happens next is
decided here, by code; the language model only finds the words. The order follows references/human-coaching.md.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace

import chess

from luft.board import words
from luft.board.credit import credit
from luft.board.facts import mistake_facts, safe_because
from luft.board.judge import judge
from luft.board.model import MATE_GAIN, VALUE, Fact, Line, Names, Verdict
from luft.board.motifs import find_idea
from luft.board.simplify import library, simplify
from luft.scenes import talk
from luft.scenes.base import CLEAR, Button, Scene, View, draw, ladder, place, play
from luft.store import memory
from luft.store.memory import Memory
from luft.tutor import answers, compose, diagnosis, glossary
from luft.tutor.blow import answered
from luft.tutor.listen import Heard, had_seen
from luft.tutor.speak import Brief

# In the question about their thinking: nothing that tells them what she thinks of the move, and no answer that has not been played yet.
GIVES_IT_AWAY = (r"\bwhat did (?:she|he|they|[A-Z]\w+) (?:do|play|answer|reply|say)\b|\b(mistakes?|wrong|blunders?|bad|careful|trouble|danger\w*|problems?|unfortunate\w*|are you sure|oops|regret|threat\w*|miss(?:ed|ing)?|overlook\w*|costs? you|los(?:e|es|ing|t))\b", "it tells them what you think of the move")
# When they have found it: she hands the position back herself, in the next sentence.
HANDS_OVER = (r"\b(?:your (?:move|turn)|try (?:it |that )?again|have another (?:go|look|try)|what (?:now|next|instead)|what (?:would|will|do|could) you play|go on|play on)\b", "do not hand the move back to them yet, only confirm what they found")


_PIECES = re.compile(r"\b(?:queen|rook|bishop|knight|pawn)\b")
LOOKED = re.compile(r"\b(whether|safe|unsafe|protect\w*|defend\w*|guard\w*|count\w*|threat\w*|reply|answer|(?:can|could|would|will|might) (?:he|she|they|it|\w+ (?:take|capture|check|hit))|"
                    r"(?:what|where) (?:he|she|they|it|\w+)(?:'s|'d|'ll)? (?:can|could|would|will|wants?|does|do|threatens?|take\w*)|(?:he|she|they) (?:take|can|could|would)|instead of|this time)\b|"
                    r"\b(?:look\w*|check\w*|watch\w*|saw|see\w*|think\w*|thought) (?:at |about |of |on )?(?:all )?(?:his|her|their|the opponent'?s?|(?!it's|that's|what's|let's|there's)\w+'s) \w+", re.I)


def _whole(facts) -> tuple[str, str]:
    """"It is protected, but not enough": with only the first half in it, a hint leads away from the point."""
    if any("protected, but" in f.text for f in facts):
        return r"\b(?:but|enough|less|cheaper|smaller|worth)\b", "that a piece is protected is no hint; say or ask the second half as well (taken with something worth less)"
    return "", ""


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def _share(percent: float) -> str:
    """35 -> 'about one in three'. Honest and easy to hear."""
    return next(text for limit, text in ((22, "about one in five"), (29, "about one in four"), (40, "about one in three"), (57, "about half"), (72, "about two in three"), (101, "most")) if percent < limit)


@dataclass
class Then:
    """The opponent plays the same thing against the better move. It fails, but only to one good answer."""

    board: chess.Board
    best: Line
    facts: list[Fact]  # the hint ladder to that answer
    tries: int = 0


class Moment(Scene):
    name = "moment"

    def __init__(self, room, verdict: Verdict, names: Names, *, ms: int | None = None, usual_ms: int | None = None, game: int | None = None,
                 source: str = "game", row: int | None = None, setback: bool = False, share: float | None = None):
        super().__init__(room)
        self.v, self.who, self.ms, self.game, self.source, self.row = verdict, names, ms, game, source, row
        self.after = verdict.board.copy()
        self.after.push(verdict.move)
        self.facts: list[Fact] = mistake_facts(verdict, names, ms)
        self.share = share  # how many out of a hundred at this level play the same move
        self.diagnosis = diagnosis.Diagnosis()
        diagnosis.from_board(self.diagnosis, verdict, ms, usual_ms, setback)
        self.stage, self.level, self.hints, self.tries = "ask", 0, 0, 0
        self.probed = self.told = self.solved = self.simple_done = False
        self.halves: set[str] = set()  # the parts of the answer they have found and been told are right
        self.begged = False  # they asked what the move was worth, and she asked them to go first
        self.words = ""  # how the student explained the move, in their own words
        self.reasons: dict[str, str] = {}  # and the reasons in it, the most important first
        self.simple = None
        self.then: Then | None = None
        self.second: Verdict | None = None  # the latest second try that did not work
        self.new: chess.Move | None = None  # the move they play instead
        self.log = [("stage", "ask")]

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

    @property
    def scene_board(self) -> chess.Board:
        """The full position the current question is about."""
        return self.v.board if self.missed else self.after

    def view(self) -> View:
        you, foe = chess.COLOR_NAMES[self.who.you], chess.COLOR_NAMES[not self.who.you]
        if self.stage == "simple":
            small = chess.Board(self.simple.fen)
            return View(small, self.who.you, chess.COLOR_NAMES[small.turn], "simple", "Fewer pieces, same idea. Play the move.")
        if self.stage == "retry":
            return View(self.v.board, self.who.you, you, "game", "One move earlier. Your turn.")
        if self.stage == "why":
            new = self.v.board.copy()
            new.push(self.new)
            return View(new, self.who.you)
        if self.stage == "then":
            return View(self.then.board, self.who.you, you, "whatif", f"Suppose {self.who.foe} does it anyway. Your answer?")
        if self.stage == "hint":
            return View(self.scene_board, self.who.you, you if self.missed else foe, "game", "Tell me, or play it." if self.missed else f"Tell me, or move {self.who.foe}'s piece to show me.")
        return View(self.after, self.who.you)

    @property
    def later(self) -> bool:
        """They talk about it after the game; there is no move to keep any more."""
        return self.source == "review"

    def buttons(self) -> list[Button]:
        again, keep = ("Let me try again", "Next") if self.later else ("Take it back", "Keep my move")
        on = "Go on" if self.later else "Play on"
        match self.stage:
            case "ask" | "probe" | "split":
                return [Button("takeback", again), Button("play_on", keep)]
            case "why":
                return [Button("play_on", on, "primary")]
            case "then":
                return [Button("show", "Show me") if self.then.tries else Button("hint", "A hint"), Button("play_on", on)]
            case "simple":
                return [Button("hint", "A hint"), Button("back", "Back to my position", "primary")]
            case "retry":
                return [*([Button("show", "Show me")] if self.tries >= 2 or self.told else []), Button("play_on", keep if self.later else "Keep the old move")]
        more = Button("hint", "Another hint", "primary") if self.level < 3 else Button("show", "Show me", "primary")
        easier = [Button("simpler", "Fewer pieces")] if self.level >= 2 and not self.simple_done and self.v.idea.id != "quiet" else []
        return [more, *easier, Button("takeback", again), Button("play_on", keep)]

    # -- the question ---------------------------------------------------------------------------------------------------

    async def enter(self) -> None:
        v, store = self.v, self.room.store
        if self.row is None:
            self.row = memory.note(store, v, self.source, self.game, self.ms)
        store.set("mistakes", self.row, told=1)
        await self.room.look("leaning", True)
        known, secret = ladder(self.facts, 0)
        await self._tell(
            "ask", "ask", f"{'The game is over, and the two of you are looking at one move of it.' if self.source == 'review' else 'They have just played this move.'} Find out what they were thinking when they played it. You are curious, nothing more: do not say or hint that anything is wrong with the move, and do not comment on it.",
            facts=known, secret=secret, ask=True, words=22, forbid=GIVES_IT_AWAY, fallback=self._lines("ask"), cues=[[]])

    async def _tell(self, act: str, angle: str, job: str, *, cues=None, now: chess.Board | None = None, stage: str | None = None, blind: bool = False, **more):
        """Say something about this moment. `stage` is the one that begins when it has been said. `blind`: not about the board."""
        said = await self.room.tell(Brief(act=act, angle=angle, job=job, names=self.who, now=None if blind else now or self.after, before=None if blind else self.v.board, **more), cues=cues)
        if stage:
            self.stage = stage
            self.log.append(("stage", stage))
        self.room.face = "listening" if self.stage in ("ask", "probe", "split", "hint", "simple", "why") else "calm"
        await self.room.show()
        return said

    def _lines(self, kind: str, **more: str) -> tuple[str, ...]:
        b, m = self.v.board, self.v.move
        return compose.lines(kind, **{"move": words.say(b, m), "piece": chess.piece_name(b.piece_type_at(m.from_square)), "foe": self.who.foe, "he": self.who.he, "him": self.who.him, "his": self.who.his} | more)

    def _fresh_line(self, kind: str, **more: str) -> str:
        return compose.pick(self._lines(kind, **more), self.room.store.recent(n=60), self.room.rng)

    def _pick(self, options) -> str:
        return compose.pick(options, self.room.store.recent(n=80), self.room.rng)

    def _shuffled(self, kind: str) -> list[str]:
        return self.room.rng.sample(options := self._lines(kind), len(options))

    def _context(self) -> str:
        last = self.room.store.recent(n=1)
        return f"The student played {words.say(self.v.board, self.v.move)}. The tutor just said: \"{last[0] if last else ''}\""

    # -- what they say ----------------------------------------------------------------------------------------------------

    async def on_say(self, text: str) -> None:
        heard = await self.room.hear(text, self._context(), self.after, self.v.board)
        if self.stage not in ("ask", "probe"):
            diagnosis.later(self.diagnosis, heard, self.v)
        match self.stage:
            case "ask" | "probe":
                return await self._thinking(heard)
            case "split":
                return await self._was_it_seen(heard)
            case "why":
                return await self._in_their_words(heard)
            case "then":
                return await self._then_said(heard)
        if await self._wish(heard):
            return
        if (named := self._own_move(heard)) and (self.stage == "retry" or self.missed):
            return await self._again(named)
        if self.stage == "retry":
            return await talk.reply(self, heard)
        await self._answer(heard)

    def _own_move(self, heard: Heard) -> chess.Move | None:
        return next((m for x in heard.mentions for m in x.own_moves if m in self.v.board.legal_moves), None)

    def _foe_move(self, heard: Heard) -> chess.Move | None:
        return next((m for x in heard.mentions for m in x.foe_moves if m in self.after.legal_moves), None)

    async def _wish(self, heard: Heard) -> bool:
        """The student wants something other than to answer."""
        match heard.intent:
            case "takeback" | "play_on":
                await self.on_act(heard.intent, {})
            case "tell_me":
                await (self._show() if self.level >= 2 or self.stage == "retry" else self._hint(heard))
            case "simpler":
                await self._simpler(heard)
            case "hint" | "no_idea" | "was_it_ok" | "threat":
                await (self._nudge(heard) if self.stage == "retry" else self._hint(heard))
            case "why_not" if not self._own_move(heard) and not self._foe_move(heard) and not any(m.illegal for m in heard.mentions):
                await self._hint(heard)  # "why, what is wrong with it?"
            case "why_not" | "question" | "goal" | "quiet" | "resign" | "feeling" | "standing" | "progress":
                await talk.reply(self, heard)
            case _:
                return False
        return True

    async def _thinking(self, heard: Heard) -> None:
        """They have answered the question about their thinking, or have chosen not to."""
        if heard.intent in ("takeback", "play_on", "resign", "quiet", "goal") or (heard.intent == "question" and glossary.find(heard.text)) or (heard.intent == "why_not" and self._own_move(heard)):
            await self._wish(heard)
            return
        if heard.intent in ("was_it_ok", "threat", "standing") and not heard.reasons and not self.begged:
            self.begged = True
            return await self._tell("first_you", "ask", "", by_hand=True, fallback=self._lines("first_you"), cues=[[]], stage=self.stage)
        if not self.words and heard.reasons:
            self.words = heard.text
        self.reasons |= {k: q for k, q in heard.reasons.items() if k not in self.reasons}
        diagnosis.from_words(self.diagnosis, heard, self.v)
        self._save()
        # Perhaps they have seen it themselves while they were talking.
        if not self.missed and (heard.problem or self._foe_move(heard)):
            seen = await answers.assess(self.room.llm, self.v, heard, self._truth(), strict=True, names=self.who)
            if seen.verdict == "found":
                return await self._found(heard, alone=True, barred=seen.barred)
        if not self.probed and not self.diagnosis.clear and heard.mood not in ("frustrated", "tired") and heard.intent != "tell_me":
            self.probed = True
            known, secret = ladder(self.facts, 0)
            options = tuple(q.format(foe=self.who.foe, piece=chess.piece_name(self.v.board.piece_type_at(self.v.move.from_square))) for q in diagnosis.question(self.diagnosis))
            await self._tell("probe", "probe", f"You do not understand their thinking yet. Ask one short follow-up that settles this: {' / '.join(options[:2])} Do not say or hint that anything is wrong.",
                             facts=known, secret=secret, heard=heard.text, ask=True, words=24, forbid=GIVES_IT_AWAY, fallback=options, cues=[[]], stage="probe")
            return
        await self._hint(heard)

    # -- hints ------------------------------------------------------------------------------------------------------------

    def held_back(self) -> tuple[tuple[Fact, ...], tuple[Fact, ...]]:
        return ladder(self.facts, 4 if self.stage in ("retry", "then", "why") else self.level)

    def _truth(self) -> list[Fact]:
        """The answer in words, to compare the student's answer with."""
        return [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1] + [f for f in self.facts if f.reveals in (2, 3)]

    def _plainly(self) -> tuple[str, Memory | None]:
        """That the move fails is said straight away, and what it reminds her of or what was right about the idea. Why, and what
        instead, is theirs to find."""
        rng, recent = self.room.rng, self.room.store.recent(n=80)
        quiet = self.v.idea.id == "quiet"
        text = compose.pick(compose.UNUSED if quiet and self.missed else compose.UNEASY if quiet else compose.MISSED if self.missed else compose.FATAL if self.v.idea.gain >= MATE_GAIN else compose.COST, recent, rng)
        if past := self._reminds():
            return f"{text} {compose.connect(past, rng, recent)}", past
        if right := credit(self.v, self.reasons, self.who, self.words):  # they have been heard, and then comes the trouble
            return f"{self._fresh_line(right[0], **right[1])} {text}", None
        if self.share and self.share >= 30 and rng.random() < 0.5:
            share = _share(self.share)
            text += " " + compose.pick([x.format(share=share, Share=_cap(share)) for x in compose.SHARE], recent, rng)
        return text, None

    def _reminds(self) -> Memory | None:
        """An old mistake of the same kind, from another game. Once a game is enough; a tutor who says it every time is a nag."""
        if (self.v.kind != "allowed" or self.v.idea.id == "quiet") and not self.v.plain or self.game in self.room.recalled:
            return None
        past = next((m for m in memory.similar(self.room.store, self.v.plain or self.v.idea.id, self.game) if m.foe), None)
        if past:
            self.room.recalled.add(self.game)
        return past

    async def _hint(self, heard: Heard | None = None, part: bool = False, first: str = "") -> None:
        if self.stage == "simple":
            return await self._point()
        if self.level >= 3:
            return await self._show()
        self.level, self.hints = self.level + 1, self.hints + 1
        known, secret = ladder(self.facts, self.level)
        fresh = [f for f in known if f.reveals == self.level]
        first, past = self._plainly() if self.level == 1 else (first, None)
        job = {
            1: "They know now that their move fails. Give them one general thing to look for, from the facts, as a question they can answer by looking at the board.",
            2: "They are still looking. Give them a little more, and ask again in a different way.",
            3: "They are stuck. Tell them what the facts say and ask for the last step only.",
        }[self.level]
        if part:
            job = "They have found a part of it. Take what they said as true only as far as the facts say so, and ask for the part that is missing."
        if self.missed:
            job += " This is about a chance they had themselves, before they moved."
        await self._tell(f"hint{self.level}", "hint", job, first=first, recall=past, facts=tuple(fresh), known=known, secret=secret, must=tuple(f.id for f in fresh), need=_whole(fresh), heard=heard.text if heard else "", ask=True, words=26,
                         now=self.scene_board, cues=[[CLEAR], []] if first else [[CLEAR, *draw(fresh)] if self.level >= 2 else [CLEAR]], stage="hint")

    async def _answer(self, heard: Heard) -> None:
        """They say what the opponent can do, or what they walked past."""
        h, slip = heard.hearsay, ""
        if h and not h.true:  # they see something that is not there: that comes first
            a = answers.parts(self.v, h.meant) if h.meant and not self.missed else None
            if not a or not (a.targets or a.striker):
                return await talk.reply(self, replace(heard, intent="chat"))
            heard, slip = replace(heard, text=re.sub(re.escape(h.said.rstrip(".")), lambda _: h.meant, heard.text, flags=re.I), hearsay=None), h.fact  # the right square, and the wrong name for what stands on it
        if h and h.true and h.mine and not self.missed and self.level < 3:  # it is so, and it is their own side of the board again
            return await self._hint(heard, first=self._fresh_line("so_it_is"))
        back = None if self.missed else answers.takes_back(self.v, heard.text)
        if back and not answers.complete(self.v, back[1], answers.parts(self.v, back[1]), self.level >= 2):
            return await self._takes_back(*back)
        a = await answers.assess(self.room.llm, self.v, heard, self._truth(), shown=self.level >= 2, names=self.who)
        if a.verdict == "found":
            return await self._found(heard, barred=a.barred, slip=slip)
        if slip:
            return await self._half(a, slip) or await talk.reply(self, replace(heard, intent="chat", hearsay=h))
        if a.barred and not self.missed:
            return await self._barred(a.barred)
        if a.verdict == "partly" and await self._half(a):
            return
        if a.verdict == "partly" and self.level < 3:
            return await self._hint(heard, part=True)
        if (theirs := self._foe_move(heard)) and not self.missed:
            return await self._other(theirs, heard)
        await self._hint(heard, first=self._not_it(a) if a.verdict == "other" and "?" not in heard.text[:-1] and not heard.reasons and len(heard.text.split()) <= 24 else "")

    async def _takes_back(self, back: answers.Back, rest: str) -> None:
        """"I just take back with the pawn." Is there such a pawn? And if there is, who is ahead when the taking is over?"""
        square, piece = chess.square_name(back.square), chess.piece_name(back.kind or (back.can or (chess.PAWN,))[0])
        if self.level < 2 and square not in self.halves and back.square not in answers.parts(self.v, rest).targets:
            return await self._tell("back", "hint", "", by_hand=True, fallback=self._lines("back_where"), cues=[[CLEAR]], stage="hint")
        kind = "back_yes" if back.kind in back.can or back.can and not back.kind else "back_other" if back.can else "back_no" if back.kind else "back_none"
        text = self._fresh_line(kind, piece=piece, square=square, other=chess.piece_name(back.can[0]) if back.can else "")
        self.level = max(self.level, 2)
        self.halves.add(square)
        await self._tell("back", "hint", "", by_hand=True, facts=(Fact("back", "hint", text, 2, self.after.fen()),), fallback=(text,), now=self.scene_board,
                         cues=[[CLEAR, {"do": "ring", "squares": [square], "tone": "danger"}]], stage="hint")

    def _not_it(self, a: answers.Answer) -> str:
        """They name a piece that has nothing to do with it. If it is one of theirs, say why it is safe."""
        if a.safe and not self.missed and (why := safe_because(self.after, a.safe[0], self.who)):
            return why.text
        return self._fresh_line("not_it", piece=a.stray) if a.stray else ""

    async def _barred(self, why: Fact) -> None:
        """The piece they name is pinned, or its king is in check. That is worth knowing, and it is no reason for the next hint."""
        piece = chess.piece_name(self.after.piece_type_at(chess.parse_square(why.data["from"])))
        text = f"{self._fresh_line('barred', piece=piece, because=why.data['because'])} {self._fresh_line('who_else')}"
        await self._tell("barred", "hint", "", by_hand=True, facts=(why,), fallback=(text,), cues=[[CLEAR, *draw((why,))], []], stage="hint")

    async def _half(self, a: answers.Answer, slip: str = "") -> bool:
        """They have a part of the answer. Say that it is right, and ask for the other part."""
        board, blow = answers.scene(self.v)
        takes, pair = board.is_capture(blow), len(self.v.idea.targets) >= 2
        new = {chess.square_name(s) for s in a.targets} - self.halves
        if new and (self.level < 2 or pair):
            square = chess.parse_square(sorted(new)[0])
            piece = f"{chess.piece_name(board.piece_type_at(square))} on {chess.square_name(square)}"
            yes = self._fresh_line("half_pair" if pair else "half_target", piece=piece)
            more = self._fresh_line("what_else" if pair and a.striker else "who_takes" if takes and square == blow.to_square else "which_move")
            self.halves |= new
            cues = [[CLEAR, {"do": "ring", "squares": [chess.square_name(square)], "tone": "danger"}], []]
            if not pair:
                self.level = max(self.level, 2)  # they know by themselves now what the second hint would say
        elif a.striker and "striker" not in self.halves:
            self.halves.add("striker")
            piece = chess.piece_name(board.piece_type_at(blow.from_square))
            yes, more = self._fresh_line("half_striker", piece=piece), self._fresh_line("where_to")
            cues = [[CLEAR, {"do": "ring", "squares": [chess.square_name(blow.from_square)], "tone": "danger"}], []]
        else:
            return False
        await self._tell("half", "hint", "", by_hand=True, facts=tuple(ladder(self.facts, self.level)[0]), fallback=(f"{slip or yes} {more}",), now=self.scene_board, cues=cues, stage="hint")
        return True

    async def on_move(self, move: chess.Move, ms: int) -> None:
        if self.stage == "simple":
            return await self._simple_move(move)
        if self.stage == "then":
            return await self._then_move(move)
        if self.stage == "retry" or self.missed:
            return await self._again(move)
        if answers.by_board(self.v, move):
            return await self._found(None)
        await self._other(move, None)

    async def _other(self, move: chess.Move, heard: Heard | None) -> None:
        """They show another move of the opponent. Is it just as strong, does it hurt a little, or not at all?"""
        line = (await self.room.analyst.lines(self.after, 1, only=(move,)))[0]
        mine = 100 - line.win
        if mine <= self.v.win_after + 5:
            # Not the engine's first choice, but it does the same damage. Then it is a right answer.
            self.v = Verdict(self.v.board, self.v.move, self.v.win_before, mine, self.v.label, self.v.best, line, find_idea(self.after, line), "allowed", self.v.standing)
            self.facts = mistake_facts(self.v, self.who, self.ms)
            return await self._found(heard)
        harmless = mine >= self.v.win_before - 5
        told = _cap(words.say(self.after, move, self.who))
        why = safe_because(self.after, move.to_square, self.who) if harmless and self.after.is_capture(move) else None
        says = compose.lines("harmless_because", that=told, why=why.text) if why else compose.lines("harmless" if harmless else "weaker", that=told, he=self.who.he, him=self.who.him, his=self.who.his)
        await self._tell("not_that", "hint", "", by_hand=True, fallback=says,
                         facts=(Fact("other", "line", f"{told} is possible.", 1, self.after.fen(), data={"move": move.uci(), "win": mine, "harmless": harmless}),),
                         cues=[[CLEAR, play(self.after, move), {"do": "wait", "ms": 900}, place(self.after, "game")]], stage="hint")

    # -- found, or shown --------------------------------------------------------------------------------------------------

    async def _found(self, heard: Heard | None, alone: bool = False, barred: Fact | None = None, slip: str = "") -> None:
        """They have seen it. Confirm it; if it is still unclear how the move came about, ask the best question there is."""
        blow = [f for f in self.facts if f.reveals == 4 and "move" in f.data][:1]
        if self.missed:
            return await self._tell("found", "found", "They have seen what they had. Confirm it in a few words and let them play it on the board.", facts=tuple(self._truth()), heard=heard.text if heard else "", ask=None, words=20,
                                    now=self.v.board, fallback=self._lines("found"), cues=[[CLEAR]], stage="retry")
        unclear = not self.diagnosis.clear and not alone and self.words
        last, past = self._fresh_line("split" if unclear else "again"), self._reminds()
        if past:
            last = f"{compose.connect(past, self.room.rng, self.room.store.recent(n=80))} {last}"
        if barred:
            last = f"{self._fresh_line('barred_too', piece=chess.piece_name(self.after.piece_type_at(chess.parse_square(barred.data['from']))), because=barred.data['because'])} {last}"
        shown = heard is None and not alone  # they played it on the board: that needs no more than a nod
        # One move that hits two things is only half told when the second one is left out, unless they said it themselves.
        rest = [w for w in dict.fromkeys(_PIECES.findall(" ".join(re.split(r"(?<=\.) ", blow[0].text)[1:]))) if w not in (heard.text.lower() if heard else "")] if blow else []
        await self._tell("found", "found", "They have found it. Confirm it in a few plain words with the fact.", by_hand=shown, first=slip, forbid=HANDS_OVER, facts=tuple(blow), known=tuple(self.facts), recall=past, heard=heard.text if heard else "", ask=False,
                         praise="they saw it without any help" if alone else "", words=26 if rest else 20, last=last, need=(rf"\b{rest[0]}\b", f"say the second half of the fact too, about the {rest[0]}") if rest else ("", ""), fallback=tuple(f"{yes} {blow[0].text}" if blow else yes for yes in self._shuffled("found")),
                         cues=[[CLEAR, play(self.after, self.v.reply.moves[0]), *draw(blow)], [] if unclear else [CLEAR, place(self.v.board, "game")]], stage="split" if unclear else "retry")

    async def _was_it_seen(self, heard: Heard) -> None:
        if heard.intent in ("takeback", "play_on"):
            await self._wish(heard)
            return
        diagnosis.split(self.diagnosis, had_seen(heard))
        self._save()
        await self._hand_back("again")

    async def _show(self) -> None:
        """Play it out, move by move, and then let them try again. In the second try, show the better move."""
        if self.stage == "retry" or self.missed:
            return await self._show_better()
        self.told = True
        steps = [f for f in self.facts if f.reveals == 4 and f.kind in ("answer", "line", "count")]
        cues, after, board = [], [], self.after
        for f in steps:
            beat = [CLEAR]
            if (uci := f.data.get("move")) and (m := chess.Move.from_uci(uci)) in board.legal_moves:
                beat.append(play(board, m))
                board = board.copy()
                board.push(m)
            cues.append([*beat, *draw([f])])
            after.append(board)
        await self._tell("show", "tell", "", by_hand=True, steps=tuple(steps), facts=tuple(steps), after=tuple(after), cues=cues)
        await self._hand_back("again")

    async def _hand_back(self, how: str) -> None:
        """The pieces go back to before their move, and it is their turn."""
        await self._tell(how, "found", "", by_hand=True, now=self.v.board, fallback=self._lines(how), cues=[[CLEAR, place(self.v.board, "game")]], stage="retry")

    async def _show_better(self) -> None:
        self.told = True
        move = self.v.best[0].moves[0]
        better = tuple(f for f in self.facts if f.kind == "better") or (Fact("better", "better", f"{_cap(words.say(self.v.board, move))} was the better move.", 4, self.v.board.fen(), data={"move": move.uci()}),)
        after = self.v.board.copy()
        after.push(move)
        await self._tell("better", "tell", "They would like to know what you would have played. Tell them, with the reason if there is one in the facts.", facts=better, ask=False, words=30, lines=2, now=after, cues=[[CLEAR, play(self.v.board, move), *draw(better)], []])
        self.new = move
        await self._close()

    # -- the second try -----------------------------------------------------------------------------------------------------

    async def _again(self, move: chess.Move) -> None:
        if move == self.v.move and not self.missed:
            return await self._insists()
        second = await judge(self.room.analyst, self.v.board, move)
        if second.label in ("best", "good") or (second.label == "inaccuracy" and second.drop < 0.5 * self.v.drop):
            self.new, self.solved = move, True
            return await self._right()
        self.tries, self.second = self.tries + 1, second
        await self._nudge(None)

    async def _insists(self) -> None:
        self.tries += 1
        await self._tell("insists", "ask", "", by_hand=True, now=self.v.board, fallback=self._lines("insists"), cues=[[]], stage="retry")

    async def _nudge(self, heard: Heard | None) -> None:
        """They do not know what to play instead, or the second try has a hole of its own."""
        if self.second is None:
            facts = tuple(f for f in self.facts if f.reveals == 1)
            await self._tell("nudge", "hint", "They have the position before their move again and do not know what to play. Remind them what they have to deal with, and ask what they could do about it. Do not name a move.", facts=facts,
                             known=tuple(f for f in self.facts if f.kind != "better"), secret=tuple(f for f in self.facts if f.kind == "better"), heard=heard.text if heard else "", ask=True, words=28, now=self.after, cues=[[CLEAR]], stage="retry")
            return
        facts = mistake_facts(self.second, self.who, None)
        known, secret = ladder(facts, 1 if self.tries < 2 else 2)
        after = self.second.board.copy()
        after.push(self.second.move)
        fresh = tuple(f for f in known if f.reveals)
        await self._tell("nudge", "hint", "They know that their second try has a hole too. Point at it with the fact, without saying which move does it, and end with a question.", first=compose.pick(compose.AS_WELL, self.room.store.recent(n=80), self.room.rng),
                         facts=fresh, known=known, secret=secret, must=tuple(f.id for f in fresh), need=_whole(fresh), heard=heard.text if heard else "", ask=True, words=26, now=after,
                         cues=[[CLEAR, play(self.v.board, self.second.move)], [{"do": "wait", "ms": 700}, place(self.v.board, "game")]], stage="retry")
        self.second = None

    async def _right(self) -> None:
        """A move without a reason is worth little. Ask what they looked at this time; their own sentence goes into the notebook."""
        solved = await self._why_it_works(self.new)
        if self.then and self.room.mood not in ("frustrated", "tired"):
            return await self._and_then(solved)
        after = self.v.board.copy()
        after.push(self.new)
        said_before = self.room.store.value("select count(*) from said where act='why' and game is ? and game is not null", self.game)
        if self.room.mood in ("frustrated", "tired") or said_before >= 2:
            return await self._close(solved)
        lead = solved.text if solved else self._fresh_line("safe")
        if self.hints <= 1 and self.tries == 0 and not self.told and self.v.idea.gain >= 3:
            lead += f" {self._fresh_line('alone')}"
        await self._tell("why", "close", "", by_hand=True, facts=(solved,) if solved else (), now=after, fallback=(f"{lead}\n{self._fresh_line('why')}",), cues=[[CLEAR, play(self.v.board, self.new)], []], stage="why")

    async def _in_their_words(self, heard: Heard) -> None:
        if heard.intent in ("play_on", "no_idea", "tell_me", "feeling", "takeback") or len(heard.text.split()) < 3:
            return await self._close()
        if heard.intent in ("question", "why_not"):
            return await talk.reply(self, heard)
        sentence = compose.essence(heard.text, LOOKED)
        if not sentence or words.invented(sentence, self._boards(), self.who.you):  # still thinking aloud, or about a piece that is not there: nothing to keep
            return await self._close(heard=heard)
        s = self.room.store
        how = diagnosis.fact(self.diagnosis, self._pick)
        if self._same_again(heard):
            habit = how.data["habit"]
            s.add("notes", at=s.stamp(), kind="habit", text=habit, source=f"mistake {self.row}")
            await self._tell("close", "close", "", by_hand=True, fallback=compose.lines("still", habit=habit), cues=[[CLEAR]])
            return await self._done()
        s.add("notes", at=s.stamp(), kind="takeaway", text=sentence, source=f"mistake {self.row}")
        self._save()
        kept = self._fresh_line("kept")
        if how.data["clear"]:  # their sentence says how it is done; the other half is what went wrong the first time
            about = how.data["about"]
            kept += "\n" + self._fresh_line("named", about=about[:1].lower() + about[1:], family=compose.FAMILY[how.data["family"]])
        await self._tell("kept", "close", "", by_hand=True, facts=(how,), fallback=(kept,), cues=[[CLEAR]])
        await self._done()

    def _boards(self) -> list[chess.Board]:
        """Every position this talk can be about."""
        out = [self.v.board, self.after]
        for start, moves in ((self.after, self.v.reply.moves[:4]), (self.v.board, (self.new, *self.v.reply.moves[:1]) if self.new else ())):
            board = start.copy(stack=False)
            for m in moves:
                if m not in board.legal_moves:
                    break
                board.push(m)
                out.append(board.copy(stack=False))
        return out

    @staticmethod
    def _same_again(heard: Heard) -> bool:
        """They tell me again what they wanted, and nothing about whether it is safe."""
        return bool(heard.reasons) and set(heard.reasons) <= {"attack", "king", "own_side", "aimless", "vague", "first_look"} and not LOOKED.search(heard.text)

    async def _close(self, solved: Fact | None = None, heard: Heard | None = None) -> None:
        """One thought to keep, then the game goes on."""
        habit = diagnosis.fact(self.diagnosis, self._pick)
        self._save()
        s = self.room.store
        s.add("notes", at=s.stamp(), kind="habit", text=habit.data["habit"], source=f"mistake {self.row}")
        # Whatever else is said, first they hear that the new move is right.
        fresh = self.solved and self.stage not in ("why", "then")
        first = "" if not fresh else solved.text if solved else self._fresh_line("safe")
        await self._tell("close", "close", ("Tell them in plain words how their first move came about, and leave them one small habit against it, from the fact." if habit.data["clear"] else "Leave them one small habit, from the fact. Do not claim to know how their move came about.") + " This is a farewell to this moment: no question.",
                         first=first, facts=(habit,), must=(habit.id,), heard=heard.text if heard else "", ask=False, words=30, lines=2, fallback=(habit.text,), cues=[[CLEAR, play(self.v.board, self.new)] if fresh else [CLEAR], []])
        await self._done()

    async def _done(self) -> None:
        self._save()
        await self.room.pop(move=self.new, solved=self.solved)

    async def _why_it_works(self, move: chess.Move) -> Fact | None:
        """What has become of the blow, now that they play this instead?"""
        if self.missed:
            return next((f for f in self.facts if f.kind in ("better", "answer")), None) if move == self.v.best[0].moves[0] else None
        board = self.v.board.copy()
        board.push(move)
        blow = self.v.reply.moves[0]
        fact = await answered(self.room.analyst, self.room.rng, self.who, self.after, blow, board, self.v.win_before - 6)
        busy = VALUE.get(self.v.board.piece_type_at(move.to_square), 0) >= 3 and blow.to_square != move.to_square  # they have just lost a piece and will want to take back
        if fact and fact.data["legal"] and not busy:
            await self._prepare(board, blow)
        return fact

    # -- "and if he does it anyway?" -----------------------------------------------------------------------------------------

    async def _prepare(self, board: chess.Board, blow: chess.Move) -> None:
        """Is there something they have to know, in case the opponent does it all the same?"""
        there = board.copy()
        there.push(blow)
        if there.legal_moves.count() < 3:
            return
        lines = await self.room.analyst.lines(there, 3)
        idea = find_idea(there, lines[0])
        if lines[0].win - lines[1].win < 7 or idea.id == "quiet" or idea.gain < 1:
            return
        v = Verdict(there, lines[1].moves[0], lines[0].win, lines[1].win, "mistake", tuple(lines), Line(lines[1].moves[1:], None, None), idea, "missed")
        self.then = Then(there, lines[0], [f for f in mistake_facts(v, self.who, None) if f.reveals])

    async def _and_then(self, solved: Fact) -> None:
        """It can still be played, and it only fails to a good answer. Better they find that now than on the next move."""
        board = self.v.board.copy()
        board.push(self.new)
        await self._tell("then", "hint", "", by_hand=True, facts=(solved,), now=board, fallback=(f"{solved.data['still']}\n{self._fresh_line('then')}",),
                         cues=[[CLEAR, play(self.v.board, self.new)], [play(board, self.then.board.peek())]], stage="then")

    async def _then_said(self, heard: Heard) -> None:
        if move := next((m for x in heard.mentions for m in (*x.own_moves, *x.foe_moves) if m in self.then.board.legal_moves), None):
            return await self._then_move(move)
        if heard.intent in ("play_on", "takeback"):
            return await self._close()
        if heard.intent in ("question", "quiet", "goal", "resign"):
            return await talk.reply(self, heard)
        await (self._then_show() if self.then.tries or heard.intent == "tell_me" else self._then_hint())

    async def _then_move(self, move: chess.Move) -> None:
        t = self.then
        v = await judge(self.room.analyst, t.board, move)
        if v.label == "best" or v.drop < 4:
            answer = next(f for f in t.facts if f.reveals == 4)
            fact = answer if move == t.best.moves[0] else Fact("also", "verdict", self._fresh_line("as_good"), 4, t.board.fen())
            yes = f"{self._fresh_line('found')} {fact.text}" if fact is answer else fact.text
            await self._tell("then_found", "found", "", by_hand=True, facts=(fact,), known=tuple(t.facts), now=t.board, fallback=(yes,), cues=[[CLEAR, play(t.board, move), *draw((fact,))]])
            return await self._close()
        if t.tries:
            return await self._then_show()
        await self._then_hint(move)

    async def _then_hint(self, tried: chess.Move | None = None) -> None:
        """One hint is enough here: what kind of thing to look for."""
        t = self.then
        t.tries += 1
        hint = next(f for f in t.facts if f.reveals == 1)
        text = f"{hint.text} {compose.pick(hint.data['ask'], self.room.store.recent(n=60), self.room.rng)}"
        if tried:
            text = f"{self._fresh_line('look_again')}\n{text}"
        cues = [[CLEAR, play(t.board, tried), {"do": "wait", "ms": 500}, place(t.board, "whatif")], []] if tried else [[CLEAR]]
        await self._tell("then_hint", "hint", "", by_hand=True, facts=(hint,), known=(hint,), secret=tuple(f for f in t.facts if f.reveals > 1), now=t.board, fallback=(text,), cues=cues, stage="then")

    async def _then_show(self) -> None:
        t = self.then
        answer = next(f for f in t.facts if f.reveals == 4)
        await self._tell("then_shown", "tell", "", by_hand=True, facts=(answer,), known=tuple(t.facts), now=t.board, fallback=(answer.text,), cues=[[CLEAR, play(t.board, t.best.moves[0]), *draw((answer,))]])
        await self._close()

    # -- something simpler ----------------------------------------------------------------------------------------------------

    async def _simpler(self, heard: Heard | None = None) -> None:
        if self.stage == "simple":
            return await self._point()
        await self.room.look("thinking", True)
        self.simple = self.simple or await simplify(self.room.analyst, self.scene_board, self.v.best[0] if self.missed else self.v.reply, self.v.idea)
        if self.simple_done:  # they have solved it with fewer pieces; seeing it again does not help
            return await (self._hint(heard) if self.level < 3 else self._show())
        if self.simple is None:
            if self.v.idea.id == "quiet":
                return await self._hint(heard)
            self.simple = library(self.v.idea.id, self.scene_board.turn, self.room.rng.randrange(8))
        small = chess.Board(self.simple.fen)
        kind = ("simple" if self.simple.removed else "example") + ("_yours" if small.turn == self.who.you else "")
        await self._tell("simple", "hint", "", by_hand=True, now=small, fallback=compose.lines(kind, who=self.who.foe), cues=[[CLEAR, place(small, "simple")]], stage="simple")

    async def _point(self) -> None:
        """A hint in the simple position is a ring, not a speech."""
        targets = self.simple.idea.targets or (self.simple.line.moves[0].to_square,)
        await self._tell("point", "hint", "", by_hand=True, fallback=self._lines("point"),
                         cues=[[{"do": "ring", "squares": [chess.square_name(s) for s in targets], "tone": "danger"}]])

    async def _simple_move(self, move: chess.Move) -> None:
        small = chess.Board(self.simple.fen)
        if move != self.simple.line.moves[0] and (await self.room.analyst.lines(small, 1, only=(move,)))[0].win < self.simple.line.win - 5:
            return await self._point()
        self.level, self.simple_done = max(self.level, 2), True
        await self._tell("simple_found", "found", "", by_hand=True, now=self.scene_board, fallback=self._lines("simple_found"),
                         cues=[[CLEAR, play(small, move), {"do": "wait", "ms": 900}, place(self.scene_board, "game")]], stage="hint")

    # -- buttons ----------------------------------------------------------------------------------------------------------------

    async def on_act(self, name: str, args: dict) -> bool:
        match name:
            case "takeback" if self.stage not in ("retry", "why", "then"):
                await self._hand_back("takeback")
            case "play_on" if self.stage in ("why", "then"):
                await self._done()
            case "hint" if self.stage == "then":
                await self._then_hint()
            case "show" if self.stage == "then":
                await self._then_show()
            case "play_on":
                self.new, self.solved = None, False
                await self._tell("resume", "chat", "", by_hand=True, fallback=self._lines("leave_it" if self.later else "resume"), cues=[[CLEAR]])
                await self._done()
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
        d = self.diagnosis
        self.room.store.set("mistakes", self.row, family=d.family, error=d.error, words=self.words, hints=self.hints, solved=int(self.solved))

    async def resume(self, result: dict) -> None:
        """Back from trying something out."""
        await self.room.show()
