"""Talk that belongs to no particular scene: questions, small talk, moods, goals, "why not this move?"."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import TYPE_CHECKING

import chess

from luft.board import lookup, words
from luft.board.facts import position_facts
from luft.board.hearsay import Hearsay
from luft.board.leaks import given_away
from luft.board.model import Fact
from luft.lessons import plan, skills
from luft.scenes import asked, remarks
from luft.scenes.base import CLEAR, draw
from luft.store import memory
from luft.tutor import compose, glossary
from luft.tutor.listen import LAUGH, Heard
from luft.tutor.speak import Brief

if TYPE_CHECKING:
    from luft.scenes.base import Scene


def weighed(scene: Scene, h: Hearsay) -> tuple[str, list[dict]]:
    """They have said something about the board. Is it so? What would give the answer away stays out of it. Also what to draw."""
    room, names = scene.room, scene.names

    def line(kind: str) -> str:
        return room.pick(compose.lines(kind, foe=names.foe, he=names.he, his=names.his))

    if h.true:
        if h.fact:  # who looks at a piece and who protects it says more than a yes
            known, secret = scene.held_back()
            return (line("find_out" if h.asked else "look_at_his"), []) if given_away(h.fact, names, h.board, None, known, secret) else (h.fact, _drawn(h))
        yes = line("yes_asked" if h.asked else "so_it_is")
        if reply := scene.answer_to_it():
            return f"{yes} {line('his_turn')} {reply.text}", draw((reply,))
        return (yes, []) if h.asked else (f"{yes} {line('and_then')}", [])
    known, secret = scene.held_back()
    there = h.ghost or h.not_theirs or h.meant  # where a piece stands and whose it is: that is no secret
    if not h.fact or not there and given_away(h.fact, names, h.board, None, known, secret):
        return line("find_out" if h.asked else "look_at_his" if h.his else "look_closer"), []
    return f"{line('no_asked' if h.asked else 'not_so')} {h.fact}", _drawn(h)


def _drawn(h: Hearsay) -> list[dict]:
    """Rings on the pieces a correction speaks of, and arrows from those that attack."""
    squares = [m.group(0) for m in re.finditer(r"\b[a-h][1-8]\b", h.fact) if h.board.piece_at(chess.parse_square(m.group(0)))]
    if not squares:
        return []
    if " is attacked by " in h.fact:
        return [{"do": "ring", "squares": squares[:1], "tone": "danger"}, *({"do": "arrow", "from": s, "to": squares[0], "tone": "danger"} for s in squares[1:])]
    return [{"do": "ring", "squares": squares[:2], "tone": "idea"}]


HOW_I_LOSE = re.compile(r"\b(?:los(?:e|ing|t)|hang(?:ing)?|blunder\w*|throw\w* (?:\w+ ){0,3}away|drop\w*|g[ia]ve\w* (?:\w+ ){0,2}(?:back|away)|miss\w*|r[ua]n(?:ning)? out of|collaps\w+|f[ae]ll apart|(?:get|got|getting) mated)\b", re.I)
_ABOUT_THE_BOARD = re.compile(r"\b(?:kings?|queens?|rooks?|bishops?|knights?|horses?|pawns?|pieces?|squares?|[a-h][1-8]|castl\w+|check\w*|mate|threat\w*|attack\w*|defend\w*|protect\w*|trad\w+|swap\w*|take[sn]?|taking|took|captur\w*|centre|center|(?:king|queen)side)\b", re.I)
_SAY_IT = re.compile(r"\b(?:tell|show|give) me\b|\bmy (?:progress|level|rating|stats|weak\w*|strong\w*|strengths?)\b|\bhow (?:am )?i(?:'m| am)?\b", re.I)  # asked for without a question mark
_LATER = re.compile(r"^\W*(?:(?:and|but|so|hm+|ok|okay|wait),? )*(?:after|if|once|when)\b[^?]*\b(?:is|are|can|could|would|will|does|do)\b[^?]*\?", re.I)


def _ending(scene: Scene) -> tuple[Fact, ...]:
    """How this game ended. Nobody may say afterwards that the other one resigned."""
    g = scene.room.store.row("select result, reason from games where id = ? and result is not null", scene.game_id) if scene.game_id else None
    if not g:
        return ()
    winner, loser = ("You", scene.names.foe) if g["result"] == "won" else (scene.names.foe, "You")
    text = "The game was a draw." if g["result"] == "drawn" else f"{f'{loser} resigned. ' if g['reason'] == 'resignation' else ''}{loser} lost. {winner} won."
    return (Fact("ending", "result", text, 1),)


_NOT_HERS = (r"\b(?:we|you)(?:'ll|'re going| will| can| could| should| are going)\b|\blet(?:'s| us)\b|\bI(?:'ll|'ve| will| have| had| once| used| remember| know| was)\b|\bme,? too\b|\bwith me\b|\bmy\b|\bmine\b|\bwhere (?:we|to|you) (?:start|begin)\b|\b(?:start|begin|try|remember) (?:with|by|to|at)\b|\busually\b|\ba sign\b",
             "only what you make of their words: no plan, no advice, no theory about them, and nothing about your own past")


async def take_up(scene: Scene, heard: Heard, job: str) -> None:
    """An answer to what they have said about themselves. Where they name a trouble she knows, the
    answer is a first rule for it. Anything else needs somebody who understands them: that is for the model."""
    if (skill := skills.named(heard.text)) in plan.GOALS and not joking(heard):
        what, habit = plan.GOALS[skill]
        return await asked.say(scene, "taken_up", asked.line(scene, "first_rule", what=what, What=what[:1].upper() + what[1:], habit=habit))
    await scene.room.tell(Brief(act="taken_up", job=f"{job} Take it up in one short line, like somebody who has listened: say what you make of it, not what they said once more. No advice, no question, nothing about a position.",
                                heard=heard.text, noted=True, echo=True, ask=False, words=16, lines=1, forbid=_NOT_HERS, fallback=compose.lines("noted")))


def joking(heard: Heard) -> bool:
    """A joke, and not an answer that somebody gives with a laugh."""
    return bool(LAUGH.search(heard.text)) and heard.mood in ("amused", "pleased", "calm", "curious") and not heard.reasons and not heard.problem and not heard.hearsay and not any(m.own_moves or m.foe_moves for m in heard.mentions)


async def joke(scene: Scene, heard: Heard) -> None:
    """Who makes a joke wants somebody to have noticed it."""
    scene.room.aside = ""
    await scene.room.tell(Brief(act="joke", job="They have made a joke. Play along with it in one short, dry line, at most twelve words: stay inside their picture. Do not explain it, do not say that it is funny, no question, no chess.",
                                heard=heard.text, mood="amused", ask=False, words=14, lines=1, forbid=_NOT_HERS, fallback=compose.lines("their_joke")))


async def _otherwise(scene: Scene) -> bool:
    """She has just read out this very paragraph. Saying it again helps nobody, so she comes back to what she was asking."""
    if text := scene.rephrase():
        await asked.say(scene, "again", text)
    return bool(text)


async def reply(scene: Scene, heard: Heard) -> None:
    """Answer the student and leave everything on the board as it is."""
    room, view = scene.room, scene.view()
    board, names = view.board, scene.names
    base = {"names": names, "now": board, "heard": heard.text, "known": _ending(scene)}
    if heard.hearsay and (heard.intent in ("chat", "answers", "explains", "question", "why_not", "no_idea") or heard.intent == "threat" and not heard.hearsay.asked):
        text, cues = weighed(scene, heard.hearsay)
        await room.tell(Brief(act="weighed", job="", by_hand=True, fallback=(text,), **base), cues=[[CLEAR, *cues]] if cues else [[]])
        return await room.show()
    if scene.on_board and room.store.last_act() == "standing" and heard.intent != "why_not" and asked.WHY.search(heard.text):  # "why is that better?"
        return await asked.standing(scene, board)
    if heard.intent in ("question", "why_not") and scene.on_board and _LATER.search(heard.text) and not any(m.own_moves or m.foe_moves for m in heard.mentions) and not glossary.find(heard.text):
        from luft.scenes.explore import (
            Explore,  # "after the trade, is my knight safe there?" That is best seen on the board
        )

        return await room.push(Explore(room, board, None, names, game=scene.game_id))
    if glossary.about_her(heard.text) or (scene.name in ("lobby", "lesson") and asked.WHO_NEXT.search(heard.text)):
        heard = replace(heard, intent="question" if glossary.about_her(heard.text) else "progress")
    match heard.intent:
        case "why_not":
            from luft.scenes.explore import Explore

            start, move = _which(scene, heard)
            if move or not heard.mentions or words.open_ended(heard.mentions, start):
                return await room.push(Explore(room, start, move, names, game=scene.game_id))
            why = next((m.illegal for m in heard.mentions if m.illegal), "")
            text = room.pick(compose.lines("illegal", why=why)) if why else "That move is not possible here."
            await room.tell(Brief(act="illegal", job="", by_hand=True, facts=(Fact("illegal", "move", text, 0, board.fen()),), fallback=(text,), **base))
        case "standing" if scene.game_id:
            return await asked.standing(scene, board)
        case "threat" if scene.game_id:
            return await asked.threat(scene, board, heard.text)
        case "progress" if lookup.QUESTION.search(heard.text) or _SAY_IT.search(heard.text):
            return await asked.progress(scene, heard.text)
        case "question" | "was_it_ok" | "standing" | "threat":
            entries = glossary.find(heard.text)
            if not entries and heard.intent == "question" and not (scene.name == "moment" and scene.stage == "hint") and (near := await glossary.nearest(room.llm, heard.text)):
                entries = [near]
            if entries:  # word for word: half a rule is a wrong one
                e = room.explained = entries[0]
                if e.text in room.store.recent(n=4) and not e.more and not e.ways and await _otherwise(scene):
                    return
                await room.tell(Brief(act="answer", job="", by_hand=True, facts=(Fact(e.id, "general", e.text),), fallback=(e.text, *e.more, *e.ways), **base))
                return await room.show()
            known, secret = scene.held_back()
            seen = [f for f in position_facts(board, names) if not given_away(f.text, names, board, None, known, secret)] if scene.on_board else []
            await room.tell(Brief(act="answer", facts=tuple(seen[:4]), ask=None, words=48, lines=2, fallback=compose.lines("no_answer"), **base,
                                  job="They have asked you something. If the facts answer it, say so in your own words. If they do not, say in a few plain words that you do not know that one, without excuses."))
        case "goal":
            memory.keep(room.store, "goal", heard.goal or heard.text.strip(), "said")  # she says that she writes it down, so she does
            await room.tell(Brief(act="goal", noted=True, ask=None, words=26, job="They have told you what they want from their chess. You are writing it in your notebook. Take it seriously, in a few words.", fallback=compose.lines("goal"), **base))
        case "quiet":
            room.store.put("settings", room.store.get("settings", {}) | {"interrupts": "few"})
            await room.tell(Brief(act="quiet", job="", by_hand=True, fallback=compose.lines("quiet"), **base))
        case "feeling" if heard.mood in ("frustrated", "tired"):
            await room.tell(Brief(act="care", ask=None, words=26, mood=heard.mood, fallback=compose.lines("care"), **base,
                                  job="They have told you how they feel, or about something that bothers them. Answer that one thing, the way a friend at the table would: a few plain words about what they said, or one short question about it. Do not comfort, do not name their feeling, and do not offer a break, a smaller step, an easier task or anything else."))
        case _:
            if await remarks.follow_up(scene, heard.text):
                return
            if joking(heard):
                await joke(scene, heard)
                return await room.show()
            if scene.name == "game" and not scene.result and not lookup.QUESTION.search(heard.text) and _ABOUT_THE_BOARD.search(heard.text):
                return await asked.say(scene, "so_your_move", asked.line(scene, "so_your_move"))  # they talk chess, and she has nothing to look up
            about = tuple(memory.notes(room.store, "goal", 1))
            await room.tell(Brief(act="chat", memories=about, ask=None, words=26, fallback=compose.lines("chat"), job="They are making conversation. Pick up one concrete thing they have said and answer that, like a person who likes them and likes chess: one or two short sentences, or one real question about it. No advice, no offer.", **base))
    await room.show()


def _which(scene: Scene, heard: Heard) -> tuple[chess.Board, chess.Move | None]:
    """The position the question is about, and the move in it. "Why not X" is usually about the move they have just made."""
    now = scene.view().board
    past = now.copy()
    you = scene.names.you
    while past.move_stack and past.turn != you:
        past.pop()
    if past.move_stack and now.turn == you:
        past.pop()
        while past.move_stack and past.turn != you:
            past.pop()
    looking_back = any(w in heard.text.lower() for w in ("instead", "should i have", "could i have", "had i", "would have", "had played", "why didn't", "not have"))
    for board in ([past, now] if looking_back else [now, past]):
        if move := words.definite(heard.mentions, board):
            return board, move
    return now, None
