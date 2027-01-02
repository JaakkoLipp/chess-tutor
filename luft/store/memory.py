"""What the tutor remembers about the student.

A memory is a sentence built by code from a stored row, and it keeps the ids of that row. Maren may only mention what is in
the memories she is handed, and `check` compares her words with them before the student hears anything.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import datetime

import chess

from luft.board.cause import Cause, cause
from luft.board.model import Verdict
from luft.opponents.roster import EVERYONE
from luft.store.db import Store

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

# What went wrong, as the end of the sentence "On Tuesday, against Rosa, ...".
# What was wrong in an old moment, for the end of a sentence. {a} and {b} are pieces with their squares, from the stored row.
HAPPENED = {
    "loose": ("your {a} could be taken, and you got too little for it", "you left your {a} where it could be taken", "you left a piece where it could be taken"),
    "fork": ("one move hit your {a} and your {b} at once", "your {a} and your {b} were hit by one and the same move", "your {a} and your {b} could be attacked with a single move", "one enemy move hit two of your pieces at once"),
    "pin": ("your {a} was pinned and could not help you", "your {a} was tied to its line", "your {a} could not leave its line", "a pinned piece could not help you"),
    "skewer": ("your {a} had to step aside, and there was something behind it", "your bigger piece had to step aside and the one behind it fell"),
    "backrank": ("your king was stuck on the back rank", "your back rank had no air", "your king had no square off the back rank"),
    "mate": ("your king ran out of squares", "your king had nowhere left to go", "your king could not get away any more"),
    "discovered": ("a piece stepped aside and the one behind it hit your {a}", "a piece stepped aside and the one behind it hit you"),
    "trapped": ("your {a} had no way out", "your {a} ran out of squares", "one of your pieces had no way out"),
    "defender": ("the piece that protected your {a} was pulled away", "the piece that held your position together was pulled away"),
    "promotion": ("you let a pawn run through", "a pawn ran away from you"),
    "quiet": ("your plan did not fit the position", "there was a better plan in the position"),
    # mistakes without a tactic, by their plain reason (luft/board/plans.py)
    "chased": ("one of your pieces was chased around", "you spent your moves running with one piece"),
    "mate_threat": ("you let a threat of mate in",),
    "cannot_castle": ("there was a check that could cost you castling", "a check could take castling away from you"),
    "hunted": ("your king was chased from check to check",),
    "strong_square": ("a knight settled down on your side of the board",),
    "their_free_pawn": ("a free pawn started to walk, and nobody stood in its way",),
    "traded_behind": ("you traded although you had less on the board",),
    "trade_when_ahead": ("you were ahead and went past a trade", "you had more on the board and kept everything on it"),
    "queens_off": ("your king stood in the open and you kept the queens on",),
    "which_takes": ("you had two ways to take back and chose the other one",),
    "their_king": ("you had a check that would have shaken the other king",),
    "their_piece": ("you could have made a threat and played something else",),
    "castle": ("your king stayed in the middle", "you put off castling"),
    "at_home": ("half of your pieces were still at home", "you moved something else while your pieces were still at home"),
    "centre": ("you left the middle of the board alone",),
    "free_pawn": ("you had a free pawn and left it standing",),
    "king_joins": ("your king stayed away from the fight",),
}


def happened(idea: str | None, pieces: list) -> tuple[str, ...]:
    """All the ways to say it that the stored row allows. Those that name the pieces come first; the general ones are for rows without them."""
    said = [f"{piece} on {square}" for piece, square in pieces]
    if idea == "defender":
        said.reverse()  # the one that fell is stored last
    named = [t.format(a=said[0], b=said[1] if len(said) > 1 else "") for t in HAPPENED[idea or "quiet"] if "{a}" in t and said and ("{b}" not in t or len(said) > 1)]
    return tuple(named) or tuple(t for t in HAPPENED[idea or "quiet"] if "{a}" not in t)


@dataclass(frozen=True)
class Memory:
    id: str
    kind: str  # mistake, count, solved, game, goal, takeaway, homework, trend, about
    text: str
    when: str = ""  # "on Tuesday", exactly as it may be said
    foe: str = ""
    refs: tuple[int, ...] = ()  # row ids that prove it
    data: dict = field(default_factory=dict, hash=False, compare=False)


def when(at: str | datetime, now: datetime) -> str:
    """How a person would name that day, in the student's own time zone."""
    then = datetime.fromisoformat(at) if isinstance(at, str) else at
    then, today = then.astimezone(now.astimezone().tzinfo), now.astimezone()
    days = (today.date() - then.date()).days
    if days <= 0:
        return "earlier today"
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"on {DAYS[then.weekday()]}"
    if days < 14:
        return "last week"
    if days < 45:
        return f"{NUMBERS[min(10, round(days / 7))]} weeks ago"
    return f"in {MONTHS[then.month - 1]}"


def ahead(at: str, now: datetime) -> str:
    """How a person would name a day that is still to come."""
    zone = now.astimezone().tzinfo
    then = datetime.fromisoformat(at).astimezone(zone)
    days = (then.date() - now.astimezone(zone).date()).days
    if days <= 0:
        return "today"
    if days == 1:
        return "tomorrow"
    return f"on {DAYS[then.weekday()]}" if days < 7 else f"in {number(days)} days" if days < 21 else f"in {number(round(days / 7))} weeks"


def number(n: int) -> str:
    return NUMBERS[n] if 0 <= n <= 10 else str(n)


def _cap(s: str) -> str:
    return s[:1].upper() + s[1:]


def foe_name(foe: str | None, inside: bool = False) -> str:
    """`inside` a sentence it is "the Locksmith"."""
    name = EVERYONE[foe].name if foe in EVERYONE else (foe or "")
    return re.sub(r"^The ", "the ", name) if inside else name


def _mistake(store: Store, row: dict) -> Memory:
    w, foe = when(row["at"], store.now()), foe_name(row["foe"])
    against = f", against {foe}," if foe else ","
    what = happened(row.get("plain") or row["idea"], json.loads(row.get("pieces") or "[]"))
    text = f"{_cap(w)}{against} {what[0]}."
    board = chess.Board(row["fen"])
    move = chess.Move.from_uci(row["played"])
    return Memory(f"m{row['id']}", "mistake", text, w, foe, (row["id"],), {
        "idea": row["idea"], "what": what, "cause": _cause(board, move, row.get("reply")), "family": row["family"], "game": row["game"], "fen": row["fen"], "move_number": board.fullmove_number,
        "san": board.san(move) if move in board.legal_moves else row["played"], "solved": bool(row["solved"])})


def _cause(board: chess.Board, move: chess.Move, reply: str | None) -> Cause | None:
    if not reply or move not in board.legal_moves:
        return None
    after, blow = board.copy(), chess.Move.from_uci(reply)
    after.push(move)
    return cause(board, move, blow) if blow in after.legal_moves else None


def same_way(store: Store, idea: str, kind: str, not_game: int | None = None) -> Memory | None:
    """An earlier mistake that really has something in common with this one. Two forks have, and two weak back ranks. That a piece
    was not protected well enough says nothing yet: then the way it came about (`kind`, luft/board/cause.py) has to be the same."""
    for m in similar(store, idea, not_game, 12):
        old = m.data["cause"]
        if m.foe and m.refs[0] not in linked(store) and (idea not in ("loose", "quiet") or old and old.kind == {"made": "before"}.get(kind, kind)):
            return m
    return None


def similar(store: Store, idea: str, not_game: int | None = None, limit: int = 1) -> list[Memory]:
    """Earlier mistakes with the same idea, or the same plain reason, newest first, from other games than the one on the board."""
    rows = store.rows(
        """select m.*, g.foe from mistakes m left join games g on g.id = m.game
           where (m.idea = ? and m.idea <> 'quiet' and m.kind = 'allowed' or m.plain = ?) and (m.game is null or m.game is not ?) order by m.at desc limit ?""", idea, idea, not_game, limit)
    return [_mistake(store, r) for r in rows]


def alike(store: Store, error: str, not_game: int | None = None) -> Memory | None:
    """The last time the same thinking error was behind a move, in another game, with what they said about it then
    (`data["quote"]`). Only talks in which it was clear what the error was."""
    rows = store.rows("select m.*, g.foe from mistakes m join games g on g.id = m.game where m.error = ? and m.sure = 1 and m.words <> '' and m.game is not ? order by m.at desc limit 5", error, not_game)
    for r in rows:
        if r["id"] not in linked(store) and (quote := quotable(r["words"])):
            m = _mistake(store, r)
            return replace(m, text=f"{m.text[:-1]}. You said: \"{quote}\"", data=m.data | {"quote": quote})
    return None


def linked(store: Store) -> list[int]:
    """The old mistakes she has brought up lately. Nobody wants to hear about the same one twice."""
    return store.get("linked", [])


def link(store: Store, m: Memory) -> None:
    store.put("linked", [*linked(store), *m.refs][-20:])
    store.put("linked_at", store.value("select max(id) from said") or 0)


def just_linked(store: Store, lines: int = 40) -> bool:
    """She has spoken of an old game a moment ago. Once more, and it becomes a habit."""
    at = store.get("linked_at")
    return at is not None and store.value("select count(*) from said where id > ? and who = 'maren'", at) < lines


def quotable(said: str) -> str:
    """Their first sentence, if it can stand alone weeks later. What they called themselves in anger stays out of it."""
    first = re.split(r"(?<=[.!?…])\s+", " ".join(said.split()))[0].strip(" .,;!…")
    fits = 3 <= len(first.split()) <= 16 and not re.search(r"[?\"“”]|\b(?:stupid|idiot\w*|dumb|hate|sorry|sucks?|shit|damn|fuck\w*)\b", first, re.I)
    return re.sub(r"\bi\b(?=$|[ '\u2019])", "I", first) if fits else ""


def of(store: Store, mistake: int) -> Memory:
    """One particular old mistake."""
    return _mistake(store, store.row("select m.*, g.foe from mistakes m left join games g on g.id = m.game where m.id = ?", mistake))


def count(store: Store, idea: str, days: int = 30) -> Memory | None:
    """How often this idea has cost the student something lately. Only worth saying from two games on."""
    rows = store.rows("select id, game from mistakes where idea=? and kind='allowed' and at >= ? and game is not null", idea, store.stamp(days=-days))
    games = {r["game"] for r in rows}
    if len(games) < 2:
        return None
    return Memory(f"c-{idea}", "count", f"In the last month this kind of thing decided a moment in {number(len(games))} of your games.",
                  data={"idea": idea, "games": len(games)}, refs=tuple(r["id"] for r in rows))


def note(store: Store, v: Verdict, source: str, game: int | None, ms: int | None) -> int:
    """Write a mistake down, with everything that a later talk about it needs."""
    from luft.board.facts import victims

    return store.add("mistakes", game=game, ply=v.board.ply(), at=store.stamp(), source=source, fen=v.board.fen(), played=v.move.uci(), reply=v.reply.moves[0].uci() if v.reply.moves else None,
                     better=v.best[0].moves[0].uci(), idea=v.idea.id, kind=v.kind, win_before=v.win_before, win_after=v.win_after, ms=ms, pieces=victims(v), plain=v.plain or None)


def moments(store: Store, game: int) -> list[dict]:
    """The mistakes of one game, one for each position. After a take-back the same one can be made twice; the last time counts."""
    return list({r["fen"]: r for r in store.rows("select * from mistakes where game = ? order by id", game)}.values())


def record(store: Store, foe: str) -> Memory | None:
    """The score against one opponent."""
    rows = store.rows("select id, result from games where foe=? and result in ('won', 'lost', 'drawn') order by id", foe)
    if not rows:
        return None
    won, lost = sum(r["result"] == "won" for r in rows), sum(r["result"] == "lost" for r in rows)
    drawn = len(rows) - won - lost
    name = foe_name(foe)
    text = f"Against {name} you have won {number(won)} and lost {number(lost)}" + (f", with {number(drawn)} drawn." if drawn else ".")
    return Memory(f"r-{foe}", "game", text, foe=name, refs=tuple(r["id"] for r in rows), data={"won": won, "lost": lost, "drawn": drawn, "last": rows[-1]["result"]})


def last_lesson(store: Store) -> Memory | None:
    """That there was one, when, and what it was about."""
    from luft.lessons.plan import GOALS

    r = store.row("select * from lessons where ended is not null order by id desc limit 1")
    if not r:
        return None
    w = when(r["ended"], store.now())
    about = f", and it was about {GOALS[r['goal']][0]}" if r["goal"] in GOALS and r["number"] > 1 else ""
    return Memory(f"l{r['id']}", "lesson", f"Your last lesson was {w.removeprefix('on ') if w.startswith('on ') else w}{about}.", w, refs=(r["id"],), data={"goal": r["goal"]})


def keep(store: Store, kind: str, text: str, source: str) -> None:
    """A sentence of theirs for the notebook, once: what stands there already is not written down again."""
    text = about_them(text) or text if kind == "about" else text
    if kind == "goal" and (text.rstrip().endswith("?") or re.match(r"\W*(?:how|what|why|which|where|when|can|should|do|is)\b", text, re.I)):
        return  # a question wants an answer. It is nothing to read back to them as their goal
    new = " ".join(re.findall(r"\w+", text.lower()))
    for r in store.rows("select text from notes where kind = ? order by id desc limit 60", kind):
        old = " ".join(re.findall(r"\w+", r["text"].lower()))
        if new in old or old in new:
            return
    store.add("notes", at=store.stamp(), kind=kind, text=text, source=source)


_NOT_ABOUT_CHESS = re.compile(r"\b(?:told me (?:about|to)|recommended|found (?:this|you)|heard (?:of|about)|my name)\b", re.I)


def about_them(text: str) -> str:
    """Of what somebody says when they come in, the sentences about how they play. How they got here is nothing for the notebook."""
    return " ".join(s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if re.search(r"\b(?:i|my|me)\b", s, re.I) and not _NOT_ABOUT_CHESS.search(s))


def stranger(store: Store) -> bool:
    """Nothing has been played yet, and there has been no lesson."""
    return not store.value("select count(*) from games where result is not null") and not store.value("select count(*) from lessons where ended is not null")


def notes(store: Store, kind: str, limit: int = 3) -> list[Memory]:
    """Goals, takeaways and things the student said about themselves, in their own words."""
    lead = {"goal": "You said you want to: ", "takeaway": "Your takeaway was: ", "about": "You told me: "}[kind]
    rows = store.rows("select * from notes where kind=? order by id desc limit ?", kind, limit)
    return [Memory(f"n{r['id']}", kind, f"{_cap(when(r['at'], store.now()))}: {lead}\"{r['text']}\"", when(r["at"], store.now()), refs=(r["id"],), data={"quote": r["text"]}) for r in rows]


# -- checking -----------------------------------------------------------------------------------------------------------

_DAY = re.compile(r"\b(?:on |last |this )?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", re.I)
_PAST = re.compile(
    r"\b(yesterday|earlier today|this morning|last (?:week|time|month|game|session|lesson)|(?:a|one|two|three|four|five|six|\d+) (?:days?|weeks?|months?|games?) ago|"
    r"the other day|same (?:\w+ ){0,3}(?:problem|mistake|thing|story|pattern) (?:as|again)|same (?:\w+ ){0,3}as (?:on|last|in (?:your|the)|yesterday|earlier)|(?:once|yet) again|(?:this|that|it|happens?|happened) again|(?:second|third|fourth|fifth) time|twice|"
    r"you (?:always|never|often|usually|tend to|keep)|every time|(?:in|from) (?:your|our) (?:last|previous|earlier)|back when|we (?:saw|talked|worked|looked))\b", re.I)
_COUNT = re.compile(r"\b(two|three|four|five|six|seven|eight|nine|ten|\d+) (?:of your |of the |of our )?(?:last \w+ )?(games?|times)\b", re.I)


_TOLD = re.compile(
    r"(?<!\bdid )(?<!\bdo )(?<!\bif )(?<!\bif, )(?<!\bwould )(?<!\bcould )(?<!\bshould )(?<!\bcan )(?<!\bwhen )(?<!\bwhat )(?<!\bbefore )(?<!\bhad )(?<!\bhave )"
    r"\byou(?:'ve| have|'d| had)? (?:just |also |already |only )?(?:said|say|told me|tell me|mentioned|mention|wrote|write|called it|call it|described|admitted|admit|claimed|claim|promised)\b"
    r"(?! (?:nothing|it|so|that|that one|yes|no)\b\s*(?:[.,?!]|$))([^.?!]*)", re.I)
_ECHO = re.compile(r"(?:^|(?<=[.?!] ))([^.?!]{2,70}), you (?:just )?(?:said|say|told me|called it)\b(?!:)", re.I)  # "Ordinary, you said."
_QUOTE = re.compile(r"[\"“']([^\"”']{3,})[\"”'](?=[\s.,?!:;]|$)")
_COMMON = frozenset(("a an the and or but so to of in on at for with from by as is are was were be been it its this that these those there here i you he she they we me my your his her their our him them "
                     "do does did done have has had will would can could should not no yes just only also then when what which who how why if about like want wants wanted going go get got some any all one thing move moves moved "
                     "already possible").split())


def _stems(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[a-z]+", text.lower().replace("'", "")) if w not in _COMMON}


def overlap(sentence: str, text: str) -> float:
    """How much of the sentence comes back in the text, by its words that mean something."""
    want = _stems(sentence)
    return len(want & _stems(text)) / len(want) if want else 0.0


def _told(text: str, words: str) -> list[str]:
    """"You said ..." is a claim about the student. What follows must be what they said, here or in a memory."""
    for m in _TOLD.finditer(text):
        said = m.group(1)
        quotes = _QUOTE.findall(said) or _QUOTE.findall(text)
        plain = " ".join(re.findall(r"[a-z]+", words.lower().replace("'", "")))
        if any(" ".join(re.findall(r"[a-z]+", q.lower().replace("'", ""))) not in plain for q in quotes):
            return [f'"{m.group(0).strip()}": those are not their words']
        if not quotes and (new := _stems(said) - _stems(words)) and len(new) * 2 > len(_stems(said)):
            return [f'"{m.group(0).strip()}": they did not say that']
        if not quotes and not _stems(said) and said.strip():
            return [f'"{m.group(0).strip()}": do not tell them what they said']
    if (m := _ECHO.search(text)) and _stems(m.group(1)) - _stems(words):
        return [f'"{m.group(0)}": those are not their words']
    return []


def check(text: str, cited: list[Memory], here: str = "", told: str = "", facts: str = "") -> list[str]:
    """Every mention of the past must be covered by a cited memory. Returns reasons, empty when all is well.

    `here` is the opponent of the current game: their name alone is no reference to the past. `told` is what the student has
    said lately, so that "you said ..." can be compared with it. `facts` are the facts this line may use.
    """
    problems = _told(text, " ".join([told, *(m.text for m in cited)]))
    words = " ".join(m.text + " " + m.when for m in cited).lower()
    for d in _DAY.finditer(text):
        if d.group(1).lower() not in words + told.lower():
            problems.append(f'"{d.group(0)}" is not in any memory you were given')
    past = next((m for m in _PAST.finditer(text) if m.group(0).lower() not in told.lower()), None)
    if past and not cited:
        problems.append(f'"{past.group(0)}" talks about the past, but you were given no memory')
    elif past and cited:
        said = past.group(0).lower()
        for dated in ("yesterday", "earlier today", "last week", "weeks ago", "last month"):
            if dated in said and dated not in words:
                problems.append(f'"{said}" does not match the day of the memory')
    if (m := re.search(r"\bsame (?:habit|reason|thinking|thought|way of thinking)\b", text, re.I)) and not any("quote" in x.data for x in cited):
        problems.append(f'"{m.group(0)}": the memory says what happened, not how they thought')
    for p in EVERYONE.values():
        name = p.name.removeprefix("The ")  # "the Magpie" stands in the middle of a sentence
        if re.search(rf"\b{re.escape(name)}\b", text) and p.name != here and name not in facts and not any(m.foe == p.name for m in cited):
            problems.append(f"nothing you were given mentions {p.name}")
    for c in _COUNT.finditer(text):
        n = c.group(1).lower()
        if c.group(0).lower() not in words + facts.lower() and n not in words:
            problems.append(f'the number in "{c.group(0)}" is not in any memory you were given')
    return problems
