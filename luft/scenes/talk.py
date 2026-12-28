"""Talk that belongs to no particular scene: questions, small talk, moods, goals, "why not this move?"."""

from __future__ import annotations

from typing import TYPE_CHECKING

import chess

from luft.board.facts import position_facts
from luft.board.model import Fact
from luft.store import memory
from luft.tutor import compose, glossary
from luft.tutor.listen import Heard
from luft.tutor.speak import Brief

if TYPE_CHECKING:
    from luft.scenes.base import Scene


async def reply(scene: Scene, heard: Heard) -> None:
    """Answer the student and leave everything on the board as it is."""
    room, view = scene.room, scene.view()
    board, names = view.board, scene.names
    base = {"names": names, "now": board, "heard": heard.text}
    match heard.intent:
        case "why_not":
            from luft.scenes.explore import Explore

            start, move = _which(scene, heard)
            if move or not heard.mentions:
                return await room.push(Explore(room, start, move, names, game=scene.game_id))
            why = next((m.illegal for m in heard.mentions if m.illegal), "")
            fact = Fact("illegal", "move", f"That move is not possible: {why}." if why else "That move is not possible here.", 0, board.fen())
            await room.tell(Brief(act="illegal", facts=(fact,), ask=None, words=26, job="They ask about a move that the rules do not allow here. Tell them why, kindly and short.", fallback=(fact.text,), **base))
        case "question":
            entries = glossary.find(heard.text)
            facts = tuple(Fact(e.id, "general", e.text) for e in entries) or tuple(position_facts(board, names)[:4])
            job = "They have asked you something. Answer from the facts, in your own words, as short as it can be." if entries else (
                "They have asked you something. If the facts answer it, say so in your own words. If they do not, say plainly that you do not want to guess, and offer to look at the board together instead.")
            await room.tell(Brief(act="answer", facts=facts, ask=None, words=48, lines=2, job=job, fallback=tuple(e.text for e in entries) or ("I would rather not guess at that one.",), **base))
        case "goal":
            await room.tell(Brief(act="goal", ask=None, words=26, job="They have told you what they want from their chess. You are writing it in your notebook. Take it seriously, in a few words.", fallback=compose.lines("goal"), **base))
        case "quiet":
            room.store.put("settings", room.store.get("settings", {}) | {"interrupts": "few"})
            await room.tell(Brief(act="quiet", ask=False, words=14, job="They want you to talk less. Agree in a few words. No offence taken.", fallback=compose.lines("quiet"), **base))
        case "feeling" if heard.mood in ("frustrated", "tired"):
            await room.tell(Brief(act="care", ask=None, words=26, mood=heard.mood, fallback=compose.lines("care"), **base,
                                  job="They are frustrated or tired. Meet them as a person first: one plain sentence, no comfort phrases, no advice about chess. Then offer to make it smaller, or to stop for today."))
        case _:
            about = tuple(memory.notes(room.store, "goal", 1))
            await room.tell(Brief(act="chat", memories=about, ask=None, words=26, fallback=compose.lines("chat"), job="They are making conversation. Answer like a person who likes them and likes chess, in a sentence or two, and leave it there.", **base))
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
        for m in heard.mentions:
            for move in (m.own_moves if board.turn == you else m.foe_moves):
                if move in board.legal_moves:
                    return board, move
    return now, None
