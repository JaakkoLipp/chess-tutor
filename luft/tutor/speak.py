"""The language model's second job: put checked facts into Maren's words.

The director writes a `Brief`: what this moment needs, which facts and memories may be used, what must stay secret, and
true lines composed by code to fall back on. The model writes, code checks every line. A line that says something false,
gives something away, invents a past, praises for nothing or repeats itself is sent back once with the reasons. If the
second attempt fails too, the composed line is used. The student never sees an unchecked sentence.
"""

from __future__ import annotations

import logging
import random
import re
from collections import Counter
from dataclasses import dataclass, field

import chess

from luft.board import claims
from luft.board.model import Fact, Names
from luft.opponents.roster import VISITORS
from luft.store import memory
from luft.store.memory import Memory
from luft.tutor import compose, persona, style
from luft.tutor.llm import LLM
from luft.tutor.spoken import agree

log = logging.getLogger("luft.speak")

MOODS = {
    "calm": "",
    "curious": "They are curious. You can take your time.",
    "unsure": "They are unsure of themselves. Be plain and steady; make the next step small.",
    "frustrated": "They are frustrated. Slow right down: fewer words, softer, nothing about what went wrong unless the job needs it, and make the next step easy. No comfort phrases.",
    "tired": "They are tired. Be very short.",
    "amused": "They are in a good mood. A dry remark is welcome.",
    "pleased": "They are pleased. Do not add praise; share the moment with one dry word if it fits.",
}

# "After that your queen is lost" is about a position that is not on the board, so the board cannot confirm it. Such a
# sentence may only say what the facts say already.
_LATER = re.compile(r"\b(?:after (?:that|this|which|it|the|your|his|her|their|[a-z]+ (?:takes|to|goes))|then|once|if|when|as soon as|next move|in the end|sooner or later|soon|will|would)\b|'(?:ll|d)\b", re.I)
_ABOUT_CHESS = re.compile(r"\b(?:kings?|queens?|rooks?|bishops?|knights?|pawns?|pieces?|[a-h][1-8]|castl\w+|mate|check|(?:he|she|they|you) can|position|exchange)\b", re.I)


# "It is The Locksmith's rook": inside a sentence the article is small.
_VISITOR = re.compile(rf"(?<=[\w,;:'\u2019)] )The (?=(?:{'|'.join(p.name.removeprefix('The ') for p in VISITORS)})\b)")


def beyond_the_board(text: str, facts: list[str]) -> str | None:
    """The first sentence that looks ahead and says something the facts do not say."""
    given = {w[:4] for f in facts for w in style.template(f)} | {w[:4] for w in style._DULL}
    squares = set(re.findall(r"\b[a-h][1-8]\b", " ".join(facts)))
    for sentence in re.split(r"(?<=[.!?;:])\s+", text):
        if sentence.endswith("?") or not (_LATER.search(sentence) and _ABOUT_CHESS.search(sentence)):
            continue
        rest = [w for w in style.template(_LATER.sub(" ", sentence)) if w[:4] not in given and not w.startswith("<")]
        if rest or set(re.findall(r"\b[a-h][1-8]\b", sentence)) - squares:
            return sentence
    return None


_NOTES = re.compile(r"\b(?:I|we)(?:'ll| will|'ve| have|'m| am| are|'re)? (?:\w+ ){0,2}(?:writ(?:e|ing|ten)|wrote|not(?:e|ed|ing)|jot\w*|put)\b[^.?!]*\b(?:down|page|list|notebook|that|it)\b|\bnotebook\b|\bon (?:my|the|your) (?:list|page)\b", re.I)

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["lines"],
    "properties": {"lines": {"type": "array", "items": {
        "type": "object", "additionalProperties": False, "required": ["say", "uses"],
        "properties": {"say": {"type": "string"}, "uses": {"type": "array", "items": {"type": "string"}, "description": "ids of the facts and memories this line restates"}}}}},
}


@dataclass
class Brief:
    act: str  # what kind of line this is; stored with it, and used by the tests
    job: str  # what the line has to achieve
    angle: str = "chat"  # which set of angles in persona.py
    facts: tuple[Fact, ...] = ()  # what this line is about
    known: tuple[Fact, ...] = ()  # what else has been said already and may be repeated
    memories: tuple[Memory, ...] = ()
    secret: tuple[Fact, ...] = ()  # must not be given away
    forbid: tuple[str, str] = ("", "")  # a pattern that must not appear, and why not; for example words that would tell them it was a mistake
    heard: str = ""  # what the student just said
    steps: tuple[Fact, ...] = ()  # when showing something: exactly one line per step, in this order
    fallback: tuple[str, ...] = ()  # true lines composed by code
    ask: bool | None = None  # True: must end in a question. False: must not ask. None: free
    must: tuple[str, ...] = ()  # ids of facts of which at least one has to be used
    like: str = ""  # a line in the right tone, never to be copied
    praise: str = ""  # why praise is earned here; empty means none
    words: int = 32  # per line
    lines: int = 1  # at most
    exactly: bool = False  # exactly that many lines
    mood: str = "calm"
    names: Names = field(default_factory=lambda: Names(chess.WHITE))
    now: chess.Board | None = None  # the position the student is looking at
    before: chess.Board | None = None  # the position before their move, if this is about a move
    played: chess.Move | None = None  # and that move
    after: tuple[chess.Board, ...] = ()  # positions along the line that is being shown
    then: chess.Board | None = None  # the position the last line is about, when that is another one
    by_hand: bool = False  # nothing here needs a model: take one of the fallback lines, at once
    first: str = ""  # a line written by code that is said before the model's
    last: str = ""  # and one that is said after it
    recall: Memory | None = None  # the memory inside `first` or `last`
    noted: bool = False  # what they said is being written down, so she may say that it is
    echo: bool = False  # it answers what they say about themselves, so their own words may come back in it
    need: tuple[str, str] = ("", "")  # a pattern that has to appear, and what to tell the model when it does not


@dataclass
class Said:
    text: str
    facts: tuple[Fact, ...] = ()
    memories: tuple[Memory, ...] = ()
    step: int | None = None
    source: str = "model"  # model, second try, composed, by hand


class Writer:
    def __init__(self, llm: LLM, seed: int | None = None):
        self.llm, self.rng = llm, random.Random(seed)
        self.used: list[str] = []  # angles
        self.tally: Counter[str] = Counter()
        self.rejected: list[tuple[str, str, str]] = []  # act, text, reason; kept short, for tuning

    async def write(self, b: Brief, recent: list[str], told: str = "") -> list[Said]:
        """The lines for this brief, all checked. `recent` are Maren's latest lines, newest first; `told` is what the student said lately."""
        said = [Said(b.first, (), (b.recall,) if b.recall and not b.last else (), None, "by hand")] if b.first else []
        said += await self._words(b, [*(s.text for s in said), *recent], told)
        if b.last:
            said.append(Said(b.last, (), (b.recall,) if b.recall else (), None, "by hand"))
        for s in said:
            s.text = _VISITOR.sub("the ", agree(s.text) if b.names.he == "they" and s.source in ("by hand", "composed") else s.text)
        return said

    async def _words(self, b: Brief, recent: list[str], told: str) -> list[Said]:
        if b.by_hand:
            self.tally["by hand"] += 1
            return self._compose(b, recent, "by hand")
        far, recent = recent, recent[:60]
        angle = persona.angle(b.angle, self.used, self.rng)
        trouble: list[str] = []
        for attempt in ("model", "second try"):
            out = await self.llm.json(persona.MAREN, self._prompt(b, angle, recent, trouble), SCHEMA, temperature=0.85, max_tokens=120 + 90 * max(b.lines, len(b.steps)))
            if out is None:
                break
            said, trouble = self._check(b, out["lines"], recent, told)
            if said is not None:
                self.tally[attempt] += 1
                for s in said:
                    s.source = attempt
                return said
        self.tally["composed"] += 1
        return self._compose(b, far, "composed")

    # -- the question to the model --------------------------------------------------------------------------------------

    def _prompt(self, b: Brief, angle: str, recent: list[str], trouble: list[str]) -> str:
        parts = []
        if b.heard:
            parts.append(f'THE STUDENT JUST SAID: "{b.heard}"')
        facts = list(b.steps) + [f for f in b.facts if f not in b.steps]
        parts.append("FACTS (all you know about the board):\n" + ("\n".join(f"[{f.id}] {f.text}" for f in facts) or "none; so say nothing about the position"))
        if older := [f for f in b.known if f not in facts and f.reveals]:
            parts.append("ALREADY SAID (true, do not repeat it):\n" + "\n".join(f"- {f.text}" for f in older[:4]))
        if b.memories:
            parts.append("MEMORIES (all you know about their past; use the same day and names):\n" + "\n".join(f"[{m.id}] {m.text}" for m in b.memories))
        if b.first:
            parts.append(f'YOU HAVE JUST SAID: "{b.first}" Go on from there; do not say it again.')
        parts.append(f"YOUR JOB NOW: {b.job}")
        if b.last:
            parts.append(f'AFTER YOUR LINE YOU WILL SAY: "{b.last}" So do not say that yourself.')
        if b.steps:
            parts.append(f"You are moving the pieces while you talk. Write exactly {len(b.steps)} lines, one for each of these facts in this order: {', '.join(f.id for f in b.steps)}. Each line says only its own fact.")
        else:
            parts.append(f"Write {'one line' if b.lines == 1 else f'exactly {b.lines} lines' if b.exactly else f'one to {b.lines} lines'}.")
        if (seeds := [q for f in b.facts for q in f.data.get("ask", ())]) and b.ask:
            parts.append("Questions that are true and fitting here. Take the one that answers best what they just said, keep its meaning, and put it your way: " + " / ".join(self.rng.sample(seeds, min(3, len(seeds)))))
        if like := b.like or (self.rng.choice(b.fallback) if len(b.fallback) >= 4 else ""):
            parts.append(f"One way to put it, only for the tone; do not copy it: {like.lstrip('~')}")
        if len(b.must) == 1:
            parts.append(f"Use the fact [{b.must[0]}] in any case.")
        limits = [f"at most {b.words} words per line, often far fewer", "a listener who has not read any of this must understand every line at once"]
        limits.append("end with exactly one question" if b.ask else "no question" if b.ask is False else "at most one question")
        limits.append(f"praise is earned, once and without superlatives, because {b.praise}" if b.praise else "no praise of any kind")
        parts.append("LIMITS: " + "; ".join(limits) + ".")
        parts.append(f"THIS TIME: {angle}")
        if MOODS.get(b.mood):
            parts.append(MOODS[b.mood])
        if recent:
            parts.append("YOU SAID THESE LATELY. Do not reuse their openings, phrases or sentence shapes:\n" + "\n".join(f"- {r}" for r in recent[:10]))
        if trouble:
            parts.append("YOUR FIRST ATTEMPT CANNOT BE SAID:\n" + "\n".join(f"- {t}" for t in trouble[:6]) + "\nWrite it again, simpler.")
        return "\n\n".join(parts)

    # -- the checks ------------------------------------------------------------------------------------------------------

    def _check(self, b: Brief, lines: list[dict], recent: list[str], told: str = "") -> tuple[list[Said] | None, list[str]]:
        lines = [x for x in lines if x.get("say", "").strip()]
        trouble: list[str] = []
        if b.steps and len(lines) != len(b.steps):
            return None, [f"write exactly {len(b.steps)} lines"]
        if not lines or len(lines) > max(b.lines, len(b.steps)) or (b.exactly and len(lines) != b.lines):
            return None, [f"write {'exactly' if b.exactly else 'at most'} {b.lines} lines"]
        said, seen = [], list(recent)
        for i, x in enumerate(lines):
            text = " ".join(x["say"].split()).replace(" — ", ", ").replace("—", ", ")
            text = text if text.count('"') == 2 and text[:1] != '"' else text.replace('"', "")  # a quote in the middle may stay
            text = text[:1].upper() + text[1:]
            uses = {u.strip("[] ") for u in x["uses"]}
            facts = (b.steps[i],) if b.steps else tuple(f for f in b.facts if f.id in uses)
            memories = tuple(m for m in b.memories if m.id in uses)
            problems = self._claims(text, self._context(b, i, last=0 < i == len(lines) - 1))
            given = [*(f.text for f in (*b.facts, *b.steps, *b.known)), *((b.heard,) if b.echo else ())]
            problems += memory.check(text, list(b.memories), b.names.foe, f"{b.heard} {told}", " ".join(given))
            if b.act != "close" and (ahead := beyond_the_board(text, given)):  # a closing habit is advice, not a claim
                problems.append(f'"{ahead}" is about a position that is not on the board yet; say only what the facts say about it, or ask')
            questions = 0 if b.ask is False or (b.steps and i < len(b.steps) - 1) else 1
            problems += style.check(text, seen, bool(b.praise), questions, b.words, given)
            if not b.noted and (hit := _NOTES.search(text)):
                problems.append(f'you are not writing anything down now; leave out "{hit.group(0)}"')
            if b.forbid[0] and (hit := re.search(b.forbid[0], text, re.I)):
                problems.append(f'do not use "{hit.group(0)}": {b.forbid[1]}')
            if problems:
                trouble += problems
                for p in problems:
                    self._note(b.act, text, p)
            said.append(Said(text, facts, memories, i if b.steps else None))
            seen.insert(0, text)
        if b.must and not any(f.id in b.must for s in said for f in s.facts):
            trouble.append(f"use one of these facts: {', '.join(b.must)}")
        if b.need[0] and not any(re.search(b.need[0], s.text, re.I) for s in said):
            trouble.append(b.need[1])
            self._note(b.act, said[-1].text, b.need[1])
        if b.ask and "?" not in said[-1].text:
            trouble.append("the last line must be a question")
            self._note(b.act, said[-1].text, "no question")
        return (None, trouble) if trouble else (said, [])

    def _context(self, b: Brief, step: int = 0, last: bool = False) -> claims.Context:
        now = b.after[min(step, len(b.after) - 1)] if b.steps and b.after else b.then if b.then and last else b.now
        return claims.Context(names=b.names, now=now, before=b.before,
                              line=b.after, cited=(*b.facts, *b.steps, *b.known), secret=b.secret, played=b.played)

    def _claims(self, text: str, context: claims.Context) -> list[str]:
        """A sentence the checker cannot get through is not said."""
        try:
            return [p.why for p in claims.check(text, context)]
        except Exception:
            log.exception("the checker failed on %r", text)
            return ["say it in plainer words"]

    def _note(self, act: str, text: str, why: str) -> None:
        self.rejected.append((act, text, why))
        del self.rejected[:-400]
        log.debug("rejected (%s) %r: %s", act, text, why)

    # -- without a model -------------------------------------------------------------------------------------------------

    def _compose(self, b: Brief, recent: list[str], source: str) -> list[Said]:
        """True lines written by code. Prefers one that does not repeat what was said lately. A line break starts a new line."""
        if b.steps:
            return [Said(f.text, (f,), (), i, source) for i, f in enumerate(b.steps)]
        options = list(b.fallback) or (b.ask is not False and [q for f in b.facts for q in f.data.get("ask", ())]) or [f.text for f in b.facts] or ["Go on."]
        return [Said(line, tuple(b.facts[:1]) if i == 0 else (), (), None, source) for i, line in enumerate(compose.pick(options, recent, self.rng).split("\n"))]
