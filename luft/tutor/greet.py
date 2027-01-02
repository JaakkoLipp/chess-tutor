"""Hello: the first thing she says when somebody comes in. How long they were away, and one thing she remembers.

Every sentence is written by hand and filled from the store. What there is to do now stands below her words on the page, and
so do the last game and the sentence they took home. She does not read any of that out.
"""

from __future__ import annotations

from datetime import datetime
from typing import NamedTuple

from luft.board import hints
from luft.lessons import skills
from luft.lessons.plan import GOALS
from luft.opponents.roster import EVERYONE
from luft.store import memory
from luft.store.memory import Memory, number
from luft.tutor import compose
from luft.tutor.speak import Brief

AWAY = 3  # hours after which coming back deserves a hello
BETTER = 25  # points a level has to have moved before it is worth a word


class Remark(NamedTuple):
    about: str
    options: tuple[str, ...]
    recall: Memory | None = None
    note: int | None = None


def hello(room) -> Brief | None:
    """Nothing if they were here a moment ago: then the talk just goes on."""
    s = room.store
    last = s.value("select max(at) from said")
    if last and last > s.stamp(hours=-AWAY):
        return None
    if memory.stranger(s):
        if not s.value("select count(*) from said where who = 'you'"):
            return Brief(act="hello", job="", by_hand=True, fallback=(room.pick(compose.LINES["hello_first"]),))
        goal = next(iter(memory.notes(s, "goal", 1)), None)  # they have talked, and nothing has been played yet: she does not tell them her name twice
        words = memory.quotable(goal.data["quote"]) if goal else ""
        text = room.pick(compose.lines("hello_met_goal", words=words, when=goal.when) if words else compose.LINES["hello_met"])
        return Brief(act="hello", job="", by_hand=True, recall=goal if words else None, fallback=(text,))
    now = s.now().astimezone()
    days = (now.date() - datetime.fromisoformat(last).astimezone().date()).days if last else 0
    away = "again" if days < 1 else "back" if days < 4 else "days" if days < 14 else "long"
    part = "night" if now.hour < 5 or now.hour >= 23 else "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
    name = room.settings["name"] or ""
    text = room.pick(hints.usable(compose.lines(f"hello_{away}", n=number(days), weeks=number(round(days / 7)), name=name), {part, "name"} if name else {part}))
    known = [r for r in _remarks(room) if r.about != s.get("hello_about")]
    if (it := _what_cost_most(room)) and it.about != s.get("hello_about"):
        s.put("hello_about", it.about)
        return Brief(act="hello", job="", by_hand=True, recall=it.recall, fallback=(f"{text}\n{room.pick(it.options)}",))
    if text.endswith("?") or not known or room.rng.random() < 0.2:
        return Brief(act="hello", job="", by_hand=True, fallback=(text,))
    r = room.rng.choice(known)
    s.put("hello_about", r.about)
    if r.note:
        s.put("hello_note", r.note)
    return Brief(act="hello", job="", by_hand=True, recall=r.recall, fallback=(f"{text}\n{room.pick(r.options)}",))


def _what_cost_most(room) -> Remark | None:
    """The dearest moment of the last game, if it was lost, and the question that would have helped."""
    row = room.store.row("select m.id, m.idea from mistakes m join games g on g.id = m.game where g.id = (select max(id) from games where result is not null and lesson is null) "
                         "and g.result = 'lost' and m.kind = 'allowed' and m.win_before - m.win_after >= 20 order by m.win_before - m.win_after desc limit 1")
    if not row or skills.of(row["idea"]) not in GOALS:
        return None
    was = memory.of(room.store, row["id"])
    return Remark(f"moment {row['id']}", compose.lines("hello_moment", was=was.text.rstrip("."), habit=GOALS[skills.of(row["idea"])][1]), was)


def _remarks(room) -> list[Remark]:
    """What she could come back to: the last game or a run of wins, the subject of the last lesson, how they have come on, and
    what they have told her about themselves."""
    s, out = room.store, []
    when = lambda at: memory.when(at, s.now())  # noqa: E731
    games = s.rows("select foe, result, ended from games where result in ('won', 'lost', 'drawn') order by id desc limit 9")
    if games and games[0]["foe"] in EVERYONE:
        g, foe, who, record = games[0], memory.foe_name(games[0]["foe"], inside=True), EVERYONE[games[0]["foe"]], memory.record(s, games[0]["foe"])
        run = next((i for i, x in enumerate(games) if x["result"] != "won"), len(games))
        out.append(Remark("run", compose.lines("hello_run", n=number(run)), record) if run >= 2
                   else Remark("game", compose.lines(f"hello_{g['result']}", foe=foe, when=when(g["ended"]), he=who.he, him=who.him), record))
    lesson = s.row("select goal, ended from lessons where ended is not null and number > 1 order by id desc limit 1")
    if lesson and lesson["goal"] in GOALS and when(lesson["ended"]) != "earlier today":
        out.append(Remark("lesson", compose.lines("hello_lesson", goal=GOALS[lesson["goal"]][0]), memory.last_lesson(s)))
    levels = s.get("levels", [])
    if up := [x for x in levels[:-1] if levels[-1]["level"] - x["level"] >= BETTER and x["at"] < s.stamp(days=-2)]:
        out.append(Remark("level", compose.lines("hello_level", n=str(int(round(levels[-1]["level"] - up[-1]["level"], -1))), when=when(up[-1]["at"]))))
    told = s.row("select id, text, at from notes where kind = 'about' and at < ? and id > ? order by id limit 1", s.stamp(days=-4), s.get("hello_note", 0))
    if told and (words := memory.quotable(told["text"])):
        out.append(Remark("about", compose.lines("hello_about", words=words, when=when(told["at"])), note=told["id"]))
    return out
