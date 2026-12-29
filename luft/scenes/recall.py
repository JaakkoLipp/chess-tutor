"""What they ask about their own time here: "how many games did I win?", "what was my homework?", "who beat me last?"

Every number is counted in the database at the moment they ask, so nothing can be remembered wrongly.
To add a question: a line in QUESTIONS, and the function that looks it up.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from luft.board import lookup
from luft.board.model import Fact
from luft.lessons import cards, homework, level
from luft.opponents.roster import EVERYONE
from luft.scenes import asked
from luft.store import memory
from luft.store.memory import number

if TYPE_CHECKING:
    from luft.scenes.base import Scene

LONGEST = 18  # words
DECIDED = "result in ('won', 'lost', 'drawn')"
PLAYED = "result is not null"  # with the short game in the first lesson, which she stops after ten moves
HOW = {"won": "won", "lost": "lost", "drawn": "drawn", "stopped": "stopped early"}


async def answer(scene: Scene, said: str) -> bool:
    if scene.name not in ("lobby", "game", "review", "explore") or len(said.split()) > LONGEST or not lookup.QUESTION.search(said):
        return False
    for pattern, look in QUESTIONS:
        if pattern.search(said) and await look(scene, said):
            return True
    return False


# -- the time they ask about -----------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Span:
    name: str = ""  # "yesterday", "this week"; empty: all the time they have been here
    start: str = ""
    end: str = "9999"


def span(said: str, now: datetime) -> Span:
    """In days of their own calendar, as the stamps in the database."""
    day = now.astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    monday, first = day - timedelta(days=day.weekday()), day.replace(day=1)

    def of(name: str, start: datetime, end: datetime | None = None) -> Span:
        return Span(name, *(t.astimezone(UTC).isoformat(timespec="seconds") for t in (start, end or day + timedelta(days=1))))

    low = said.lower()
    if "yesterday" in low:
        return of("yesterday", day - timedelta(days=1), day)
    if re.search(r"\btoday\b|\bthis (?:morning|afternoon|evening)\b", low):
        return of("today", day)
    if m := re.search(r"\b(this|last) (week|month)\b", low):
        start = monday if m[2] == "week" else first
        before = start - timedelta(days=7) if m[2] == "week" else (start - timedelta(days=1)).replace(day=1)
        return of(m[0], start) if m[1] == "this" else of(m[0], before, start)
    if m := re.search(rf"\b({'|'.join(memory.DAYS)})\b", low, re.I):
        back = (day.weekday() - [d.lower() for d in memory.DAYS].index(m[1])) % 7 or 7
        return of(f"on {m[1].capitalize()}", day - timedelta(days=back), day - timedelta(days=back - 1))
    return Span()


# -- games -----------------------------------------------------------------------------------------------------------------------


def _foe(said: str) -> str | None:
    return next((p.id for p in EVERYONE.values() if re.search(rf"\b{p.name.removeprefix('The ')}\b", said, re.I)), None)


def _result(said: str) -> str | None:
    return next((r for r, p in (("won", r"\b(?:wins?|won|beat(?:en)?|victor\w+|defeated)\b(?! me)"), ("lost", r"\b(?:los[et]|losses|loss|losing|defeats?|beat(?:en)? me)\b"), ("drawn", r"\b(?:draws?|drew|drawn|ties?|tied)\b")) if re.search(p, said, re.I)), None)


def _count(rows: list[dict]) -> str:
    """"Three won, four lost, one drawn", without the ones that did not happen."""
    return _and([f"{number(n)} {said}" for how, said in HOW.items() if (n := sum(r["result"] == how for r in rows))])


def _and(parts: list[str]) -> str:
    return f"{', '.join(parts[:-1])} and {parts[-1]}" if len(parts) > 1 else "".join(parts)


def _many(n: int, one: str) -> str:
    return f"{number(n)} {one}{'' if n == 1 else 's'}"


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


async def _record(scene: Scene, said: str) -> bool:
    """How many games, and how they ended: all of them, or those against somebody, or those of last week."""
    s, foe, time, how = scene.room.store, _foe(said), span(said, scene.room.store.now()), _result(said)
    rows = s.rows(f"select id, foe, result, ended from games where {PLAYED} and (? is null or foe = ?) and ended >= ? and ended < ? order by id", foe, foe, time.start, time.end)
    at = f" {time.name}" if time.name else ""
    if not rows:
        if foe:
            return await _say(scene, f"You have not played {memory.foe_name(foe, inside=True)}{at or ' yet'}.", (), "a_game_with", "start_game", opponent=foe)
        return await _say(scene, f"None{at}." if time.name else "None here yet.")
    against, last = f" against {memory.foe_name(foe, inside=True)}" if foe else "", memory.when(rows[-1]["ended"], s.now())
    if foe and how and not _HOW_MANY.search(said):  # "have I ever beaten Rosa?"
        fits = [r for r in rows if r["result"] == how]
        text = f"Yes, {memory.when(fits[-1]['ended'], s.now())}." if fits else "Not yet." if not at else "No."
        return await _say(scene, text + (f" {_cap(against.strip())}{at} it is {_count(rows)}." if len(rows) > 1 else ""), rows)
    if len(rows) == 1:
        return await _say(scene, f"One game{against}{at or f', {last}'}. {_ended(rows[0]['result'])}.", rows)
    if how and not foe:
        rest = [r for r in rows if r["result"] != how]
        n = len(rows) - len(rest)
        text = f"None of {number(len(rows))}" if not n else f"All {number(n)}" if not rest else f"{_cap(number(n))} of {number(len(rows))}"
        return await _say(scene, f"{text}{at}." + (f" The others: {_count(rest)}." if len(rest) > 1 else ""), rows)
    return await _say(scene, f"{_cap(_many(len(rows), 'game'))}{against}{at}: {_count(rows)}." + (f" The last one was {last}." if foe else ""), rows)


def _ended(result: str) -> str:
    return {"won": "You won it", "lost": "You lost it", "drawn": "It was a draw"}.get(result, "We stopped it early")


async def _last(scene: Scene, said: str) -> bool:
    """The last game, or the last one they won, or lost to somebody."""
    s, foe = scene.room.store, _foe(said)
    how = None if re.search(r"\b(?:did i|have i|if i) (?:win|won|lose|lost)\b[^?]*\blast\b", said, re.I) and not re.search(r"\b(?:when|who)\b", said, re.I) else _result(said)
    row = s.row(f"select id, foe, result, ended from games where {DECIDED} and (? is null or foe = ?) and (? is null or result = ?) order by id desc limit 1", foe, foe, how, how)
    if not row:
        against = f" against {memory.foe_name(foe, inside=True)}" if foe else ""
        return await _say(scene, f"You have not {how or 'played'} one{against} here yet.")
    name, when = memory.foe_name(row["foe"], inside=True), memory.when(row["ended"], s.now())
    text = {"won": f"You won against {name}", "lost": f"You lost to {name}", "drawn": f"You drew with {name}"}[row["result"]]
    return await _say(scene, f"{text} {when}.", [row])


async def lost_to(scene: Scene, foe: str) -> bool:
    """They say they have lost to somebody from here, and it was not lately."""
    s, name = scene.room.store, memory.foe_name(foe, inside=True)
    row = s.row("select id, ended from games where result = 'lost' and foe = ? order by id desc limit 1", foe)
    if not row:
        return await _say(scene, f"Not here. I have no game in which {name} beat you.")
    return await _say(scene, f"The last time you lost to {name} was {memory.when(row['ended'], s.now()).removeprefix('on ')}.", [row], "look_at_that", "start_review", game=row["id"])


async def _best(scene: Scene, said: str) -> bool:
    """Their best or worst game: by the share of moves that gave nothing away, in games that were long enough to say so."""
    s = scene.room.store
    found = [(t.data["good"] / t.data["all"], r, t) for r in s.rows(f"select id, foe, ended, result from games where {DECIDED} and moves <> '[]' order by id") if (t := asked.tally(scene, r["id"])) and t.data["all"] >= 10]
    if not found:
        return await _say(scene, asked.line(scene, "nothing_to_compare_yet"))
    pick = min if re.search(r"\bworst\b", said, re.I) else max
    _, row, count = pick(found, key=lambda x: x[0])
    text = f"The one against {memory.foe_name(row['foe'], inside=True)} {memory.when(row['ended'], s.now())}. {count.text}"
    return await _say(scene, text, [row], "look_at_that", "start_review", game=row["id"])


# -- homework, positions, lessons -----------------------------------------------------------------------------------------------------


async def _homework(scene: Scene, said: str) -> bool:
    s = scene.room.store
    task = homework.open_task(s)
    if not task:
        old = s.row("select * from homework order by id desc limit 1")
        text = "There is none at the moment. "
        return await _say(scene, text + (homework.check(s, old).text if old else "You get one at the end of a lesson."), [old] if old else ())
    done, target = homework.progress(s, task), task["target"]
    if done >= target:
        return await _say(scene, f"{homework.check(s, task).text} We begin the next lesson with it.", [task])
    if task["kind"] == "game":
        return await _say(scene, f"{task['text']} That game has not been played yet.", [task], "shall_we_now", "start_game", opponent=json.loads(task["data"])["foe"])
    left = "None of them is solved yet." if not done else f"{_cap(number(done))} of them {'is' if done == 1 else 'are'} solved."
    return await _say(scene, f"{task['text']} {left}", [task], "shall_we_now", "start_cards")


async def _positions(scene: Scene, said: str) -> bool:
    """Positions they have solved, or that are waiting for them."""
    s, time = scene.room.store, span(said, scene.room.store.now())
    if re.search(r"\b(?:waiting|due|left|open|to do|to go|remain\w*|today)\b", said, re.I) and not re.search(r"\b(?:did|have) i\b", said, re.I):
        n = cards.waiting(s)
        text = f"{_cap(_many(n, 'position'))} from your own games {'is' if n == 1 else 'are'} waiting." if n else "None is waiting at the moment."
        return await _say(scene, text, (), *(("shall_we_now", "start_cards") if n else ()))
    rows = s.rows("select id, at, right from attempts where at >= ? and at < ? order by id", time.start, time.end)
    at = f" {time.name}" if time.name else ""
    if not rows:
        last = s.value("select max(at) from attempts")
        return await _say(scene, f"None{at}. The last ones were {memory.when(last, s.now())}." if last else "None here yet.")
    right = sum(r["right"] for r in rows)
    return await _say(scene, f"{_cap(_many(len(rows), 'position'))}{at}, and you solved {'all of them' if right == len(rows) > 1 else 'it' if right == len(rows) else 'none of them' if not right else number(right)}.", rows)


async def _lessons(scene: Scene, said: str) -> bool:
    s = scene.room.store
    n, last = s.value("select count(*) from lessons where ended is not null"), memory.last_lesson(s)
    if not last:
        return await _say(scene, asked.line(scene, "first_time"))
    count = f"{_cap(_many(n, 'lesson'))}. " if _HOW_MANY.search(said) else ""
    took = s.value("select takeaway from lessons where id = ?", last.refs[0])
    more = f" What you took home from it: \"{took.rstrip('.')}\"." if took and not count else ""
    return await _say(scene, f"{count}{last.text}{more}", [{"id": last.refs[0]}])


# -- the two of them ------------------------------------------------------------------------------------------------------------------


async def _about_them(scene: Scene, said: str) -> bool:
    """What she knows: how strong they play, how it went so far, what they are after, what needs work."""
    s, lv = scene.room.store, level.read(scene.room.store)
    rows = s.rows(f"select id, result from games where {PLAYED}")
    here = " ".join(x for x in (f"{_cap(_many(len(rows), 'game'))} so far: {_count(rows)}." if rows else "", f"By your moves you play at about {round(lv.rating, -1)}." if lv.moves >= 10 else "") if x)
    theirs = " ".join(asked.told(m) for m in (*memory.notes(s, "goal", 1), *memory.notes(s, "about", 1)))
    work = " ".join(f.text for f in asked.needs_work(s))
    if not (text := "\n".join(x for x in (here, theirs, work) if x)):
        return await _say(scene, asked.line(scene, "know_nothing_yet"))
    return await _say(scene, text, rows)


async def _since(scene: Scene, said: str) -> bool:
    s = scene.room.store
    first = min(filter(None, (s.value(f"select min(ended) from games where {PLAYED}"), s.value("select min(ended) from lessons where ended is not null"))), default=None)
    if not first:
        return await _say(scene, asked.line(scene, "first_time"))
    return await _say(scene, f"We started {memory.when(first, s.now())}. {_did(s, Span())}")


def _did(s, time: Span) -> str:
    """What happened in that time: games, positions, lessons."""
    games = s.rows(f"select id, result from games where {PLAYED} and ended >= ? and ended < ?", time.start, time.end)
    tried = s.value("select count(*) from attempts where at >= ? and at < ?", time.start, time.end)
    lessons = s.value("select count(*) from lessons where ended >= ? and ended < ?", time.start, time.end)
    parts = [x for x in (_many(len(games), "game") if games else "", _many(lessons, "lesson") if lessons else "", _many(tried, "position") if tried else "") if x]
    at = "Since then" if not time.name else _cap(time.name)
    return f"{at}: {_and(parts)}." if parts else ""


async def _period(scene: Scene, said: str) -> bool:
    """"What did I do this week?" """
    s, time = scene.room.store, span(said, scene.room.store.now())
    if not time.name:
        return False
    if text := _did(s, time):
        return await _say(scene, text)
    last = max(filter(None, (s.value("select max(ended) from games where result is not null"), s.value("select max(at) from attempts"))), default=None)
    return await _say(scene, f"Nothing here{' ' + time.name if time.name != 'today' else ' yet today'}." + (f" The last time was {memory.when(last, s.now())}." if last else ""))


# -- how it is said ---------------------------------------------------------------------------------------------------------------------


async def _say(scene: Scene, text: str, rows=(), ask: str = "", act: str = "", **args) -> bool:
    """`rows` prove it. `ask` and `act` offer something to do, unless a game is going on."""
    facts = (Fact("recall", "memory", text, 0, data={"rows": [r["id"] for r in rows]}),)
    if act and asked.free(scene):
        scene.room.offer = act, args
        text = f"{text} {asked.line(scene, ask)}"
    await asked.say(scene, "recall", text, facts)
    return True


def _re(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


_PEOPLE = "|".join(p.name.removeprefix("The ") for p in EVERYONE.values())
_HOW_MANY = _re(r"\bhow (?:many|often)\b")

QUESTIONS: tuple[tuple[re.Pattern, Callable[[Scene, str], Awaitable[bool]]], ...] = (
    (_re(r"\b(?:what|which|was|is|do|have|did|any|how much|when|remind)\b[^.!]*\bhomework\b(?! (?:good|for\b))"), _homework),
    (_re(r"\b(?:my|the|our) (?:best|worst) (?:game|match|performance|one)\b|\bwhich (?:game|one|match) (?:was|did i play) (?:my |the )?(?:best|worst)\b"), _best),
    (_re(r"\bwho (?:did i|have i|beat me|won)\b[^?]*\blast\b|\bwhen (?:did|have) i last (?:play|win|won|lose|lost|beat)\w*\b|\bwhen (?:was|did i) (?:my|the|our)? ?(?:last|latest) (?:game|win|loss|defeat|victory)\b"
         r"|\b(?:did|have) i (?:win|won|lose|lost) (?:my |the )?(?:last|latest) (?:game|one|match)\b|\bmy last (?:opponent|game)\b[^?]*\b(?:go|end|was|against)\b|\b(?:who|what) was my last (?:opponent|game)\b"), _last),
    (_re(r"\bhow many lessons\b|\b(?:when|what)\b[^?]*\b(?:last|previous) lesson\b|\bwhat did we (?:do|work on|talk about|learn|practi[cs]e|look at)\b[^?]*\b(?:last time|last|yesterday|before)\b"), _lessons),
    (_re(r"\b(?:how many|did i|have i|are there|any)\b[^?]*\b(?:puzzles?|positions?|exercises?)\b[^?]*(?:\b(?:solved?|done|do|did|waiting|due|left|open|to (?:do|go)|right|today|yesterday|this week|last week|so far)\b|\?)"), _positions),
    (_re(rf"\bhow (?:many|often)\b(?!.*\b(?:pieces?|pawns?|points?|moves?|he|she|they|should|per|a (?:day|week)|need|takes?|until|to)\b)[^?]*\b(?:games?|matches|won|wins?|lost|lose|losses|beat(?:en)?|draws?|drawn|drew|played)\b|\b(?:my|our) (?:record|score|results|stat(?:istic)?s|balance)\b"
         rf"|\b(?:have|did) i (?:ever |already |actually )?(?:beat(?:en)?|won|win|lost|lose|drawn?|drew|play(?:ed)?|met|faced?)\b[^?]*\b(?:{_PEOPLE})\b|\bhow (?:did|do|have|am) i (?:do|done|doing|play|played|fare)\b[^?]*\b(?:{_PEOPLE})\b"
         rf"|\bremember\b[^?]*\b(?:{_PEOPLE})\b|\bmy (?:games?|record|score|results?) (?:with|against|versus|vs)\b[^?]*\b(?:{_PEOPLE})\b"), _record),
    (_re(r"\bwhat (?:do|did|have) you (?:already |actually |really )?(?:know|remember|learn(?:ed|t)?|notice[d]?|written|write|think|got)\b[^?]*\b(?:about|on) me\b|\bwhat do you know of me\b|\bdo you (?:still )?(?:know|remember) (?:me|who i am)\b|\bwho am i\b"), _about_them),
    (_re(r"\bhow long (?:have|did|do) (?:i|we)\b[^?]*\b(?:play(?:ed|ing)?|here|knows?|known|been|worked|working)\b|\bwhen did (?:we|i) (?:start|begin|meet|first)\b"), _since),
    (_re(r"\bwhat (?:did|have) (?:i|we) (?:do|done|did)\b|\b(?:did|have) i (?:play|played|practi[cs]ed?|train(?:ed)?|do(?:ne)? (?:anything|something|enough|much))\b|\bhow (?:was|is) my (?:week|day|month)\b|\bhow (?:much|many) (?:did|have) i\b"), _period),
)
