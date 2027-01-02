"""What people say between the moves: "he plays so fast", "my plan is to attack the king", "I only have ten minutes".

There is nothing to look up in most of it, and a person would still have an answer. The common ones are written by hand, so
nobody waits for them and nothing in them is made up. Where a remark says something about a game, code looks first whether
it is so. Whatever is not here goes on to the scene, and what is left there to the language model.

To add one: a line in REMARKS (where it can be said, what it looks like, what answers it) and its lines in tutor/compose.py.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import chess

from luft.board import lookup, words
from luft.board.facts import in_danger, safe_because
from luft.board.model import Fact
from luft.board.motifs import exchange
from luft.lessons import cards, level, plan, skills, today
from luft.opponents.roster import EVERYONE
from luft.scenes import asked, recall
from luft.scenes.base import arrow, ring
from luft.store import memory
from luft.tutor import glossary
from luft.tutor.diagnosis import AIMS, ERRORS, WITNESS
from luft.tutor.listen import LAUGH, by_keywords

if TYPE_CHECKING:
    from luft.scenes.base import Scene

Answer = Callable[["Scene", re.Match | None, str], Awaitable[bool]]

LONGEST = 16  # words. Whoever says more than that has more to say than a remark


async def answer(scene: Scene, said: str) -> bool:
    """True when it was one of these and has been answered."""
    if not (place := _place(scene)) or len(said.split()) > LONGEST:
        return False
    if place == "playing" and any(0 < len(m.own_moves) <= 2 for m in words.moves_in(said, [scene.view().board], scene.names)) and not _SHOULD.search(said):
        return False  # they are thinking about a move of theirs, and that is worth more than a remark
    for places, pattern, what in REMARKS:
        m = pattern.search(said) if places == "any" or place in places else None
        if m and await (_line(scene, what) if isinstance(what, str) else what(scene, m, said)):
            return True
    return not lookup.QUESTION.search(said) and by_keywords(said).intent in ("explains", "answers", "no_idea") and await follow_up(scene, said)


async def follow_up(scene: Scene, said: str) -> bool:
    """They have answered a question of hers. What she says then depends on what she asked."""
    what = FOLLOW.get(scene.room.store.last_act() or "")
    if not what or _place(scene) in ("", "asked"):
        return False
    return await (_line(scene, what) if isinstance(what, str) else what(scene, None, said))


def _place(scene: Scene) -> str:
    if scene.name == "game":
        return "playing" if not scene.result else "" if scene.lesson else "after"
    if scene.name == "review":
        return "after" if scene.over else "asked"  # she has just asked where the game turned, or what they were thinking
    return "lobby" if scene.name == "lobby" else ""


async def _line(scene: Scene, kind: str, **fill: str) -> bool:
    if kind == "then_decide" and scene.view().board.turn != scene.names.you:
        kind = "we_will_see"
    await asked.say(scene, kind, asked.line(scene, kind, **fill))
    return True


async def _offer(scene: Scene, text: str, act: str, **args) -> bool:
    """Something they only have to say yes to."""
    scene.room.offer = act, args
    await asked.say(scene, "offer", text)
    return True


# -- the student ---------------------------------------------------------------------------------------------------------------


async def _rated(scene: Scene, m: re.Match, said: str) -> bool:
    """They say how strong they are. Until she has seen them play, she takes their word for it."""
    room, given = scene.room, int(next(g for g in m.groups() if g))
    if not 100 <= given <= 3000 or re.search(r"\b(?:until|till|when|if|once|before|wish|want|think)\b", said[: m.start()], re.I):
        return False
    memory.keep(room.store, "about", said, "said")
    known = level.read(room.store)
    if known.moves >= 10:
        return await (_line(scene, "rated_fits") if abs(known.rating - given) <= 75 else _line(scene, "rated_known", rating=str(round(known.rating, -1))))
    elsewhere = re.search(r"\bchess\.? ?com\b", said, re.I)
    start = min(2200, max(600, given + (200 if elsewhere and given < 1800 else 0)))  # the numbers over there run lower at this level
    room.store.put("start_rating", start)
    room.store.put("rating", start)
    return await _line(scene, "rated_elsewhere" if elsewhere and start != given else "rated_start", n=str(given), mine=str(start))


async def _minutes(scene: Scene, m: re.Match, said: str) -> bool:
    """As much as fits into the time they have."""
    count = next((g.lower() for g in m.groups() if g), "")
    n = int(count) if count.isdigit() else next((i for i in range(1, 91) if words.number(i) == count), 5)
    first = today.offers(scene.room.store, scene.room.rating)[0]
    if n >= (15 if first["title"] == "The first lesson" else 10):
        return await _offer(scene, first["say"], first["act"], **first["args"])
    s = scene.room.store
    goal = plan.next_goal(s).skill
    return await _offer(scene, asked.line(scene, "short_time"), "start_cards", **({} if cards.waiting(s) else {"skill": goal if plan.materials(goal) else "loose"}))


async def _hello(scene: Scene, m: re.Match, said: str) -> bool:
    return await _and_now(scene, "hello_there")


async def _doing_well(scene: Scene, m: re.Match, said: str) -> bool:
    """The answer to her "and you?"."""
    return scene.room.store.last_act() == "how_are_you" and await _and_now(scene, "glad_to_hear")


async def _and_now(scene: Scene, kind: str) -> bool:
    first = today.offers(scene.room.store, scene.room.rating)[0]
    return await _offer(scene, f"{asked.line(scene, kind)} {first['say']}", first["act"], **first["args"])


async def _called(scene: Scene, m: re.Match, said: str) -> bool:
    name = m[1].strip()
    if name.lower() in _NO_NAMES:
        return False
    name = name[:1].upper() + name[1:]
    await scene.room.prefer(name=name)
    return await _line(scene, "called", name=name)


async def _worn_out(scene: Scene, m: re.Match, said: str) -> bool:
    if _place(scene) == "playing":
        return await _offer(scene, asked.line(scene, "tired_playing"), "leave")
    return await _line(scene, "tired_after" if _place(scene) == "after" else "bad_day")


async def _lost(scene: Scene, m: re.Match, said: str) -> bool:
    """A game they lost: here, and then she has seen it, or somewhere else, and then she asks."""
    s, foe = scene.room.store, next((p.id for p in EVERYONE.values() if re.search(rf"\b{p.name.lower().removeprefix('the ')}\b", said.lower())), None)
    if foe or not _ELSEWHERE.search(said) and not _RELATIVE.search(said):
        row = s.row("select id, foe from games where result = 'lost' and lesson is null and moves <> '[]' and (? is null or foe = ?) and ended > ? order by id desc limit 1", foe, foe, s.stamp(days=-3))
        if row:
            return await _offer(scene, asked.line(scene, "lost_here", who=memory.foe_name(row["foe"], inside=True)), "start_review", game=row["id"])
        if foe:
            return await recall.lost_to(scene, foe)
    if who := _RELATIVE.search(said):
        return await _line(scene, "lost_to", who=who[1].lower())
    return await _line(scene, "in_a_row" if _IN_A_ROW.search(said) else "lost_elsewhere")


_HABIT = re.compile(r"\b(?:always|keep|kept|again|every time|all the time|usually|often|constantly|never|once more|tend to)\b", re.I)
_TOO_GENERAL = {*AIMS, "unseen", "had_to", "fear"}  # they say too little about how somebody thought


async def _confessed(scene: Scene, m: re.Match, said: str) -> bool:
    """"I was only looking at my own attack." There is no board in front of her, but she has a memory: the last time it was the
    same, or else the last game with something to look at, where it may have happened."""
    s = scene.room.store
    if lookup.QUESTION.search(said) or s.last_act() in FOLLOW:  # they are answering a question of hers, and that is another matter
        return False
    if (skill := skills.named(said)) and _HABIT.search(said):
        return await asked.weakness(scene, skill, said)
    kind = next((k for k in by_keywords(said).reasons if k not in _TOO_GENERAL), None)
    error = max(WITNESS[kind], key=WITNESS[kind].get) if kind else ""
    if row := s.row("select m.game, m.at, g.foe from mistakes m join games g on g.id = m.game where m.error = ? and m.sure = 1 and m.words <> '' order by m.id desc limit 1", error):
        return await _offer(scene, asked.line(scene, "same_as_then", who=memory.foe_name(row["foe"], inside=True), when=memory.when(row["at"], s.now())), "start_review", game=row["game"])
    if row := s.row("select id, foe, ended from games g where result in ('won', 'lost', 'drawn') and ended > ? and exists (select 1 from mistakes where game = g.id and told = 0) order by id desc limit 1", s.stamp(days=-4)):
        return await _offer(scene, asked.line(scene, "that_was_in", who=memory.foe_name(row["foe"], inside=True), when=memory.when(row["ended"], s.now())), "start_review", game=row["id"])
    return await _line(scene, "in_which_game")


async def _hint_for_what(scene: Scene, m: re.Match, said: str) -> bool:
    return await _offer(scene, asked.line(scene, "hint_for_what"), "start_cards")


async def _tip(scene: Scene, m: re.Match, said: str) -> bool:
    """The habit that would have helped most lately, when she has seen them play."""
    row = scene.room.store.row("select text from notes where kind = 'habit' order by id desc limit 1")
    return await _line(scene, "tip_of_yours", habit=row["text"]) if row else await _line(scene, "tip")


async def _how_it_went(scene: Scene, m: re.Match, said: str) -> bool:
    """She asked how it was lost, and they name something she has positions for."""
    skill = skills.named(said) or ("loose" if asked.lost_piece(said) else None)
    return bool(skill) and await asked.weakness(scene, skill, said)


async def _no_or_yes(scene: Scene, m: re.Match, said: str) -> bool:
    """"A few positions, or nothing at all?" """
    return bool(re.search(r"\b(?:nothing|leave it|not today|no|nah|rather not|skip)\b", said, re.I)) and await _line(scene, "bye")


async def _stuck(scene: Scene, m: re.Match, said: str) -> bool:
    if up := asked.gone_up(scene.room.store):
        await asked.say(scene, "progress", f"{asked.line(scene, 'stuck_but')} {up.text}", (up,))
        return True
    return await _line(scene, "stuck_where")


async def _why_always(scene: Scene, m: re.Match, said: str) -> bool:
    """"Why do I always lose in the endgame?" What the stored games say about it, and otherwise a look at it."""
    s, skill = scene.room.store, skills.named(said)
    if not skill:
        return await _same_again(scene, m, said)
    what, why = plan.GOALS[skill][0], plan.reason(s, skill)
    text = asked.line(scene, "why_unseen", what=what) if why.kind == "general" else f"{why.text} {asked.line(scene, 'work_on_that', what=what)}"
    return await _offer(scene, text, "start_cards", skill=skill)


async def _same_again(scene: Scene, m: re.Match, said: str) -> bool:
    """"Why do I keep making the same mistake?" The thinking error that was behind most of them, if there is one."""
    row = scene.room.store.row("select error, count(*) as n from mistakes where words <> '' and sure = 1 and error is not null group by error order by n desc limit 1")
    if not row or row["n"] < 2 or row["error"] not in ERRORS:
        if work := asked.needs_work(scene.room.store):
            await asked.say(scene, "progress", work[0].text, tuple(work))
            return True
        return await _line(scene, "which_mistake")
    e = ERRORS[row["error"]]
    about = next((t for t in e["about_you"] if "|" not in t and "{" not in t), "")
    habit = next((t for t in e["habit"] if "|" not in t and "{" not in t), "")
    if not about:
        return False
    fact = Fact("errors", "memory", asked.line(scene, "most_often", n=memory.number(row["n"])), 0, data={"error": row["error"], "n": row["n"]})
    await asked.say(scene, "progress", f"{fact.text} {about}\n{habit}", (fact,))
    return True


async def _learned(scene: Scene, m: re.Match, said: str) -> bool:
    today_ = [n for n in memory.notes(scene.room.store, "takeaway", 1) if n.when == "earlier today"]
    if not today_:
        return await _line(scene, "learned")
    await asked.say(scene, "progress", asked.line(scene, "you_said_so", quote=today_[0].data["quote"].rstrip(".")))
    return True


async def _rather_play(scene: Scene, m: re.Match, said: str) -> bool:
    foe = today.near(scene.room.rating)
    return await _offer(scene, asked.line(scene, "rather_play", who=foe.name, rating=str(foe.rating)), "start_game", opponent=foe.id)


async def _play_her(scene: Scene, m: re.Match, said: str) -> bool:
    foe = today.near(scene.room.rating)
    return await _offer(scene, asked.line(scene, "play_her", who=foe.name, rating=str(foe.rating)), "start_game", opponent=foe.id)


async def _how_good(scene: Scene, m: re.Match, said: str) -> bool:
    """"Is he strong?" The one they are playing, compared with them."""
    foe, yours = EVERYONE.get(getattr(getattr(scene, "foe", None), "id", "")), scene.room.rating
    if not foe or foe.visitor:
        return bool(foe) and await _line(scene, "foe_visits", skill=skills.NAMES[foe.attacks].lower())
    far = foe.rating - yours
    return await _line(scene, "foe_level" if abs(far) <= 120 else "foe_above" if far > 0 else "foe_below", rating=str(foe.rating))


async def _good_number(scene: Scene, m: re.Match, said: str) -> bool:
    """"Is that good?", right after they have named their rating."""
    before = scene.room.store.recent("you", 2)
    if len(before) < 2 or not _RATING.search(before[1]):
        return False
    await asked.say(scene, "answer", next(e.text for e in glossary.ENTRIES if e.id == "rating"))
    return True


async def _who_is(scene: Scene, m: re.Match, said: str) -> bool:
    foe = next((p for p in EVERYONE.values() if p.name.lower().removeprefix("the ") == m[1].lower()), None)
    if not foe:
        return False
    text = f"{foe.name}, {foe.job}. {foe.line}" if foe.visitor else f"{foe.name}, {foe.job}, {foe.rating}. {foe.line}"
    if _place(scene) == "playing":
        await asked.say(scene, "answer", text)
        return True
    return await _offer(scene, f"{text} {asked.line(scene, 'a_game_with')}", "start_game", opponent=foe.id)


async def _a_draw(scene: Scene, m: re.Match, said: str) -> bool:
    """A question about a draw gets an answer, and whoever wants to offer one does so."""
    if scene.name != "game":
        return False
    if "?" in said or re.match(r"\W*(?:can|could|may|should|shall)\b", said, re.I):
        return await _offer(scene, asked.line(scene, "may_offer"), "offer_draw")
    await scene.room.act("offer_draw", {})
    return True


async def _their_style(scene: Scene, m: re.Match, said: str) -> bool:
    """"How does he play?" """
    foe = EVERYONE.get(getattr(getattr(scene, "foe", None), "id", ""))
    if not foe:
        return False
    await asked.say(scene, "answer", f"{foe.line} {asked.line(scene, 'foe_visits', skill=skills.NAMES[foe.attacks].lower())}" if foe.visitor else foe.line)
    return True


async def _nobody(scene: Scene, m: re.Match, said: str) -> bool:
    """"Can I play Magnus?" """
    if next(g for g in m.groups() if g).lower() in _NOBODY:
        return False
    foe = today.near(scene.room.rating)
    return await _offer(scene, asked.line(scene, "nobody_like_that", who=foe.name, rating=str(foe.rating)), "start_game", opponent=foe.id)


# -- the game that is going on ---------------------------------------------------------------------------------------------------


async def _pace(scene: Scene, m: re.Match, said: str) -> bool:
    who, pace = ((m[a] or m[b]).lower() for a, b in (("who", "who2"), ("pace", "pace2")))
    if who in ("i", "we", "you", "to", "and", "always", "me", "should", "can", "not", "please"):
        return False
    return await _line(scene, "fast_foe" if pace.startswith(("fast", "quick")) else "slow_foe")


async def _a_plan(scene: Scene, m: re.Match, said: str) -> bool:
    """A plan without a move in it. Who takes part, and what does the other side do meanwhile?"""
    if lookup.QUESTION.search(said):
        return False
    helpers = re.findall(r"\b(?:queen|rook|bishop|knight|horse|pawn)s?\b", said, re.I)
    return await _line(scene, "with_whom" if _ATTACK.search(said) and not helpers else "and_meanwhile")


async def _scared(scene: Scene, m: re.Match, said: str) -> bool:
    """"I am scared of his bishop." """
    return await _look_at(scene, m["piece"] or m["piece2"])


async def _look_at(scene: Scene, piece: str) -> bool:
    """What does this piece of the other side look at? Then the fear has a square."""
    board, kind = scene.view().board, piece.lower().replace("horse", "knight")
    if kind == "king" or not board.pieces(chess.PIECE_NAMES.index(kind), not scene.names.you):
        return False
    look = lookup.look_up(f"what does his {kind} attack?", board, scene.names)
    if not look:
        return False
    hits = {b for a, b in look.arrows if board.color_at(b) == scene.names.you}
    hurt = any(exchange(board, s, not scene.names.you) > 0 for s in hits if board.piece_type_at(s) != chess.KING)
    pool = "scared_of" if hurt or len(hits) > 1 else "scared_one" if hits else "scared_not"
    await asked.say(scene, pool, f"{look.text} {asked.line(scene, pool)}", cues=[*(arrow(a, b) for a, b in look.arrows), *([ring(look.squares)] if look.squares else [])])
    return True


async def _taken_care_of(scene: Scene, m: re.Match, said: str) -> bool:
    """She asked how well their piece is protected, and it is. Unless they have said so themselves, she says who does it."""
    b, last = scene.view().board, scene.room.store.recent(n=1)[0]
    fact = next((f for s in re.findall(r"\byour \w+ on ([a-h][1-8])", last) if (f := safe_because(b, chess.parse_square(s), scene.names))), None)
    keeper = b.piece_type_at(fact.arrows[0][0]) if fact and fact.arrows else None
    told = f"{fact.text} " if fact and not (keeper and re.search(rf"\b{chess.piece_name(keeper)}\b", said, re.I)) else ""
    await asked.say(scene, "then_yours", f"{told}{asked.line(scene, 'then_yours')}")
    return True


async def _the_piece(scene: Scene, m: re.Match, said: str) -> bool:
    """She asked what annoys them, and they point at a piece."""
    piece = _PIECE.search(said)
    return bool(piece) and await _look_at(scene, piece[1]) or await _line(scene, "do_about_it")


async def _own_piece(scene: Scene, m: re.Match, said: str) -> bool:
    """"I hate where my knight stands." Where should it be?"""
    return not re.search(r"\bcheck\w*|\bpin\w*", said, re.I) and await _line(scene, "where_would_you_like_it")


async def _that_square(scene: Scene, m: re.Match, said: str) -> bool:
    """"On e4." What is the matter with that square?"""
    b, square = scene.view().board, chess.parse_square(m[1].lower())
    if b.color_at(square) != scene.names.you:
        return False
    fact = in_danger(b, square, scene.names) or safe_because(b, square, scene.names)
    if not fact:
        return False
    await asked.say(scene, "looked", fact.text, cues=[*(arrow(a, x) for a, x in fact.arrows), ring([square])])
    return True


async def _sure(scene: Scene, m: re.Match, said: str) -> bool:
    return scene.room.store.last_act() not in ("aloud", *FOLLOW) and await _line(scene, "quite_sure")


async def _why_fine(scene: Scene, m: re.Match, said: str) -> bool:
    """"Why?", after she has said that a move was all right."""
    return scene.room.store.last_act() == "was_it_ok" and await _line(scene, "why_fine")


async def _their_own_verdict(scene: Scene, m: re.Match, said: str) -> bool:
    """"That was a stupid move." Was it? The board knows."""
    if re.search(r"\b(?:his|her|their|he|she|they|\w+'s)\b", said, re.I) or scene.name != "game":
        return False
    await scene.was_it_ok(said)
    return True


async def _nod(scene: Scene, m: re.Match, said: str) -> bool:
    """"Okay." There is nothing to answer, only something to go on with."""
    if _place(scene) != "playing":
        return await _line(scene, "whenever")
    return await _line(scene, "your_move" if scene.view().board.turn == scene.names.you else "we_will_see")


async def _opening(scene: Scene, m: re.Match, said: str) -> bool:
    board = scene.view().board
    look = lookup.look_up("what is this opening called?", board, scene.names)
    if board.is_game_over() or not look or not board.move_stack:
        return False
    win = (await scene.room.analyst.lines(board, 1))[0].win
    win = win if board.turn == scene.names.you else 100 - win
    stands = next(kind for floor, kind in asked.STANDS if win > floor)
    fine = f" {asked.line(scene, 'nothing_wrong_with_it')}" if stands in ("level", "bit_better", "better", "winning") else ""
    await asked.say(scene, "looked", f"{look.text} {asked.line(scene, f'stands_{stands}')}{fine}")
    return True


# -- the game that is over ---------------------------------------------------------------------------------------------------------


async def _that_move(scene: Scene, m: re.Match, said: str) -> bool:
    """She asked which move they liked, and they name one. The board has an opinion as well."""
    if scene.name != "game" or not asked.points(said):
        return False
    await scene.was_it_ok(said)
    return True


async def _keep_it(scene: Scene, m: re.Match, said: str) -> bool:
    """What they take with them, in their own words. It stands in the notebook from now on."""
    if len(said.split()) < 3 or LAUGH.search(said):
        return False
    memory.keep(scene.room.store, "takeaway", said, "said")
    return await _line(scene, "noted")


async def _kept_quiet(scene: Scene, m: re.Match, said: str) -> bool:
    """"I lost my bishop, and you said nothing." She had seen it, and there is something to show for it."""
    row = scene.room.store.row("select id, told, words from mistakes where game = ? order by id desc limit 1", scene.game_id)
    if not row:
        return await _line(scene, "nothing_to_stop_for")
    if row["told"] or row["words"]:  # that one has been talked about
        return await _line(scene, "you_are_quiet")
    if _place(scene) == "after":
        return await _offer(scene, asked.line(scene, "saw_it_after"), "start_review")
    return await _offer(scene, asked.line(scene, "saw_it"), "look_back", id=row["id"])


async def _worst(scene: Scene, m: re.Match, said: str) -> bool:
    """"What was my worst move?" The one that cost most, by the numbers that were stored while they played."""
    s = scene.room.store
    row = s.row("select id, fen, played, win_before - win_after as cost from mistakes where game = ? order by cost desc limit 1", scene.game_id)
    if not row:
        return await _line(scene, "no_worst")
    b, move = chess.Board(row["fen"]), chess.Move.from_uci(row["played"])
    text = asked.line(scene, "the_worst", n=str(b.fullmove_number), move=words.say(b, move))
    if scene.name == "game":
        return await _offer(scene, f"{text} {asked.line(scene, 'look_at_that')}", "start_review")
    return await _offer(scene, f"{text} {asked.line(scene, 'look_at_that')}", "moment", id=row["id"])


async def _compared(scene: Scene, m: re.Match, said: str) -> bool:
    """"Did I play better than last time?" Two numbers of the same kind."""
    s = scene.room.store
    old = s.row("select id from games where id < ? and result is not null and lesson is null and moves <> '[]' order by id desc limit 1", scene.game_id)
    now, then = asked.tally(scene, scene.game_id), asked.tally(scene, old["id"]) if old else None
    if not now or not then or min(now.data["all"], then.data["all"]) < 8:
        return await _line(scene, "nothing_to_compare")
    (good, all_), (good2, all2) = ((words.number(f.data["good"]) if f.data["good"] else "none", words.number(f.data["all"])) for f in (now, then))
    text = asked.line(scene, "compared", good=good, all=all_, good2=good2, all2=all2)
    await asked.say(scene, "tally", text, (now, then))
    return True


async def _show(scene: Scene, m: re.Match, said: str) -> bool:
    """"Yes, show me", after a game."""
    if scene.name != "game":
        return False
    await scene.room.act("start_review", {})
    return True


async def _tally(scene: Scene, m: re.Match, said: str) -> bool:
    """"I played so badly." A number that can be looked up says more than comfort."""
    fact = asked.tally(scene, scene.game_id)
    if not fact or fact.data["all"] < 8:
        return False
    left = scene.room.store.value("select count(*) from mistakes where game = ? and solved = 0", scene.game_id)
    more = f" {asked.line(scene, 'the_others' if left > 1 else 'the_other')}" if left and scene.name == "game" else ""
    if left and scene.name == "game":
        scene.room.offer = "start_review", {}
    text = asked.line(scene, "tally_all", all=words.number(fact.data["all"])) if fact.data["good"] == fact.data["all"] else fact.text
    await asked.say(scene, "tally", text + more, (fact,))
    return True


async def _one_more(scene: Scene, m: re.Match, said: str) -> bool:
    if _place(scene) == "after":
        return await _offer(scene, asked.line(scene, "one_more"), "rematch")
    return await _and_now(scene, "glad_to_hear")


async def _should_have(scene: Scene, m: re.Match, said: str) -> bool:
    """"I should have taken the rook." When could they have? Then it goes on the board. And if they never could, she says so."""
    found = missed_chance(scene, said)
    if found is None:
        return False
    board, move, kind = found
    if move is None:
        on = next(iter(words.read_squares(said)), None)
        await asked.say(scene, "review_answer", asked.line(scene, "never_could_castle" if kind == "castle" else "never_could", what=kind if on is None else f"{kind} on {chess.square_name(on)}"))
        return True
    from luft.scenes.explore import Explore

    await scene.room.push(Explore(scene.room, board, move, scene.names, game=scene.game_id))
    return True


def missed_chance(scene: Scene, said: str) -> tuple[chess.Board, chess.Move | None, str] | None:
    """The best moment of this game in which the student could have done what they regret not having done. Only for captures and
    castling: other moves are found by their names. The move is None when there was no such moment."""
    take, castle = _TAKE.search(said), re.search(r"\bcastl\w*", said, re.I)
    row = scene.room.store.row("select start_fen, moves, curve from games where id = ?", scene.game_id) if scene.game_id else None
    if not (take or castle) or not row or not (played := [chess.Move.from_uci(u) for u in json.loads(row["moves"])]):
        return None
    you, curve = scene.names.you, json.loads(row["curve"])
    kind = "castle" if castle else take["what"].lower().replace("horse", "knight")
    where, board = set(words.read_squares(said)), today.start(row)
    best = None
    for i, was in enumerate(played):
        if board.turn == you:
            fits = [x for x in board.legal_moves if (board.is_castling(x) if castle else board.is_capture(x) and board.piece_type_at(x.to_square) == chess.PIECE_NAMES.index(kind) and (not where or x.to_square in where))]
            done = board.is_castling(was) if castle else any(x.to_square == was.to_square for x in fits)
            if fits and not done:
                fell = (curve[i] - curve[i + 1]) if i + 1 < len(curve) and None not in (curve[i], curve[i + 1]) else 0
                x = max(fits, key=lambda x: (0 if castle else exchange(board, x.to_square, you, first=x.from_square), -(board.piece_type_at(x.from_square) or 0)))
                worth = (0 if castle else exchange(board, x.to_square, you, first=x.from_square), fell, i)
                if best is None or worth > best[0]:
                    best = worth, board.copy(), x
        board.push(was)
    return (best[1], best[2], kind) if best else (board, None, kind)


# -- which is which ------------------------------------------------------------------------------------------------------------------


def _re(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


_VERY = r"(?:(?:so|very|really|too|a bit|a little|quite|pretty|just|awfully|rather|such|an?|kind of|always|still|being|getting) )*"
_THE = r"(?:the |his |her |their |that |a |an |my |\w+'s )?"
_RELATIVE = _re(r"\bmy ((?:little |big |older |younger )?(?:brother|sister|dad|father|mom|mum|mother|son|daughter|kid|wife|husband|partner|girlfriend|boyfriend|friend|boss|colleague|co-?worker|neighbou?r|uncle|aunt|cousin|grandpa|grandfather|grandma|grandson|granddaughter|nephew|niece|roommate|flatmate))\b")
_ELSEWHERE = _re(r"\b(?:lichess|chess\.? ?com|online|club|tournament|school|work|phone|app|blitz|bullet|rapid|ot[bh]|against a|to a)\b")
_IN_A_ROW = _re(r"\b(?:three|four|five|six|seven|eight|nine|ten|[3-9]|\d\d|all|every) (?:\w+ ){0,2}(?:games?|times|matches|in a row)\b|\bin a row\b|\bstreak\b|\bkeep losing\b|\bone after (?:the|an)other\b")
_ATTACK = _re(r"\battack\w*|\bmate\b|\bgo(?:ing)? (?:for|after)\b|\bking\b")
_SHOULD = _re(r"\bi (?:really )?(?:should|could|might)(?:'ve| have| of|a)\b(?! (?:not|never))|\bwhy didn'?t i\b|\b(?:if only|i wish) i(?:'d| had)\b")
_TAKE = _re(rf"\b(?:tak(?:e|en|ing)|took|captur\w*|grab\w*|won|snatch\w*|eaten) {_THE}(?:(?:free|loose|hanging|other) )?(?P<what>queen|rook|bishop|knight|horse|pawn)\b")
_NO_NAMES = {"sorry", "stupid", "tired", "good", "fine", "ready", "back", "here", "done", "white", "black", "winning", "losing", "bored", "new", "not", "a", "an", "the", "it", "that", "this", "you", "me", "later", "when", "if", "crazy", "old"}
_NOBODY = set("chess now again white black him her them this that someone somebody anybody anyone you me more faster slower better well game games today tonight first next one blitz bullet rapid online opening openings computer computers engine human humans people friends friend alone here something it slow fast too another real rated longer shorter lesson".split())
_NOD = _re(r"^\W*(?:(?:ok|okay|k|right|alright|all right|fine|i see|got it|sure|cool|mhm|mm+|hm+|nice|great|good|yes|yeah|yep|aha|oh|let'?s go|here we go|i'?m back|back)\W*)+$")
_PIECE = _re(r"\b(queen|rook|bishop|knight|horse|pawn)s?\b")
_RATING = _re(r"\bmy (?:\w+ ){0,2}(?:rating|elo) (?:is|was|on [\w.]+ (?:is|was))(?: \w+){0,2}? (\d{3,4})\b|\bi(?:'m| am)(?: (?:about|around|at|like|only|just|roughly|maybe|rated|an?|currently|something))* (\d{3,4})\b(?! ?(?:years|minutes|games|times|percent|%))"
              r"|\bi(?:'ve got|'m sitting| have| got)(?: (?:about|around|like|only|just|roughly))* (\d{3,4}) (?:on|at|in|elo|rating|points)\b")

# What she says when they have answered one of her questions.
FOLLOW: dict[str, str | Answer] = {
    "with_whom": "and_meanwhile", "and_meanwhile": "then_decide", "like_it_there": "chase_away", "chase_away": "then_decide", "scared_of": "do_about_it", "do_about_it": "then_decide",
    "scared_one": _taken_care_of, "then_yours": "and_meanwhile", "annoying_foe": _the_piece, "boring_position": "with_which_move", "with_which_move": "and_meanwhile", "fell_for_it": "and_meanwhile",
    "where_would_you_like_it": "how_to_get_there", "how_to_get_there": "then_decide", "assume_so": "if_it_is_stopped", "if_it_is_stopped": "then_decide", "so_your_move": "then_decide", "slow_foe": "and_what_then",
    "good_game": _that_move, "understood": _keep_it, "learned": _keep_it, "and_you_saw": "worth_the_look",
    "lost_elsewhere": _how_it_went, "in_a_row": _how_it_went, "lost_to": _how_it_went, "bad_day": _no_or_yes,
}

OPEN = ("lobby", "playing", "after")  # anywhere, unless she has just asked them something about a game
REMARKS: tuple[tuple[str | tuple[str, ...], re.Pattern, str | Answer], ...] = (
    # about the student
    (("lobby", "after"), _RATING, _rated),
    (("lobby",), _re(r"\b(?:only|just) (?:have |got |a )*(\w+) min(?:ute)?s?\b|\bi(?:'ve got| have| got)(?: (?:about|only|just|like|around))* (\w+) min(?:ute)?s?\b|\b(?:a )?few minutes\b|\b(?:not much|no|little|not a lot of|short on) time\b|\bin a (?:hurry|rush)\b"), _minutes),
    ("any", _re(r"^\W*(?:(?:hi|hello|hey|well|ok|okay|by the way|btw)\W+)*(?:my name is|my name's|call me|you can call me|i(?:'m| am) called) ([a-z][\w'-]{1,19})\W*$"), _called),
    (("lobby",), _re(r"^\W*(?:hi|hello|hey|hiya|good (?:morning|afternoon|evening|day)|morning|evening)(?: (?:there|maren|again|to you))*\W*$"), _hello),
    (("lobby", "after"), _re(r"^\W*(?:(?:i'?m |i am |doing |pretty |very |quite |all |not |too |feeling |yes |oh |thanks |just )*)(?:good|fine|well|great|bad|okay|ok|alright|right|better|fantastic|wonderful)(?:[\s,.!]+(?:too|thanks|thank you|today|maren|and you|myself|as well))*\W*$"), _doing_well),
    (("lobby", "after", "playing"), _re(rf"\b(?:my head (?:hurts|aches|is (?:spinning|full|empty))|headache|(?:bad|rough|hard|terrible|awful|long|horrible|stressful) (?:day|week|night)|i(?:'m| am) {_VERY}(?:tired|exhausted|sleepy|knackered|worn out|stressed|sick|ill)|i can'?t (?:think|concentrate|focus)|enough for today)\b"), _worn_out),
    (("lobby",), _re(r"\b(?:i(?:'ve| have)? (?:just |already )?lost\b(?! (?:track|count|sight|interest|my|the queen|a)\b)|beat(?:s|en)? me\b|(?:keep|kept) losing\b|losing streak)"), _lost),
    (("lobby", "after"), _re(r"\bnot (?:getting (?:any )?better|improving|making (?:any )?progress)\b|\bi(?:'m| am| feel) (?:\w+ )?stuck\b|\bnever (?:get|getting) (?:any )?better\b|\bgetting (?:worse|nowhere)\b|\bno progress\b|\bplateau\w*\b"), _stuck),
    (("lobby", "after"), _re(r"\bhow long\b[^?]*\b(?:until|till|before|to (?:get|become|reach)|does it take|will it take)\b|\bwhen will i (?:be|get|become|reach)\b"), "how_long"),
    (("lobby", "after"), _re(r"\b(?:can|could|will|do you think|am i able|is it possible)\b[^?]*\b(?:i|me)\b[^?]*\b(?:reach|get to|make it to|hit|become|be|get)\b[^?]*(?:\b\d{3,4}\b|\b(?:good|better)(?: at (?:this|it|chess))?\W*$|\ba (?:good|strong|decent|real) player\b|\bmaster\b|\bgrandmaster\b)"), "no_promises"),
    (("lobby", "after"), _re(r"\bwhy (?:do|did|am|can'?t|don'?t) i (?:always|keep|kept|never|constantly|every time|still|often|so often|ever)\b|\bwhy (?:do|am) i\b[^?]*\b(?:always|all the time|every time|again and again|so (?:often|bad|much))\b"), _why_always),
    (("lobby", "after"), _re(r"\bsame (?:old |stupid |dumb |kind of )?mistakes?\b[^?]*\?|\bwhy\b[^?]*\bsame (?:\w+ )?mistakes?\b|\bmost (?:common|often|frequent|typical) (?:mistake|error|blunder)s?\b|\bwhat (?:kind of |sort of )?(?:mistakes?|errors?|blunders?) do i\b"), _same_again),
    (("lobby",), _re(r"\b(?:give|need|want|have|get|got|like|any)\b[^.?!]{0,16}\bhints?\b|^\W*(?:a )?hint\W*(?:please)?\W*$"), _hint_for_what),
    (("lobby", "after"), _re(r"\b(?:give|need|want|have|got|any|some|a|one|best|good|your)\b[^.?!]{0,16}\b(?:tips?|advice)\b"), _tip),
    (("lobby",), _re(r"\bi (?:was (?:only|just|too busy|mostly) (?:look|think|watch|star|focus)\w*|(?:just |simply |completely |totally |again )*(?:did not|didn'?t|never|forgot|missed|overlooked|blundered|hung|rushed|ignored|miscounted|miscalculated)\b"
                     r"(?! (?:want|like|know|mean|think so|sleep|have time|understand|get it|get that)\b)|(?:moved|played) (?:way |far |much )?too (?:fast|quickly)|should have\b)"), _confessed),
    ("any", _re(r"\bwhat (?:did|have|do|can|should) (?:i|we) (?:just )?(?:learn(?:ed|t)?|take (?:away|with me|from))\b(?!.*\b(?:last|yesterday|week|month|before|earlier)\b)"), _learned),
    (("lobby", "after"), _re(r"\bi (?:do not|don'?t|never|can'?t) (?:really )?(?:like|enjoy|stand|want|do) (?:\w+ )?(?:puzzles?|exercises?|tactics)\b|\bi hate (?:\w+ )?(?:puzzles?|exercises?|tactics)\b|\b(?:puzzles?|exercises?) (?:are|is) (?:so |really )?(?:boring|stupid|annoying|not (?:my|for me))"), _rather_play),
    ("any", _re(r"^\W*(?:(?:ok|okay|great|good|nice|cool|perfect|right|oh|well|yes|ah)\W+)*(?:many )?(?:thanks|thank you|thx|cheers)(?:\W+(?:a lot|so much|very much|maren|again|anyway|then|for (?:that|this|(?:the|your|all the) \w+)|(?:that|this|it|you) (?:really |was |were |is )?(?:helped|helps|helpful|useful|good|great|nice|fun|a lot)(?: (?:a lot|me))?))*\W*$"), "aside_thanks"),
    (OPEN, _re(r"(?<!do )(?<!did )(?<!can )(?<!should )(?<!would )\bi (?:think i |finally |now )?(?:understand|get|got|see) (?:it|that|this)(?: (?:now|better))?\W*$|\b(?:that|it) makes sense\b|\bnow i (?:see|get it|understand)\b"), "understood"),
    (OPEN, _re(r"\b(?:i|this time i|today i) (?:really |actually |even )?(?:looked|checked(?! (?:him|her|them|his|the king))|asked myself|counted|remembered|took my time)\b(?!.*\b(?:but|and|because|so|nothing|found|saw|lost|missed)\b)"), "and_you_saw"),
    # about her, and about people
    (("playing", "after"), _re(r"\byou (?:just |have |had |all |even |only )*(?:said|say|told me|tell me|did|do) (?:nothing|not (?:a|one) word)\b|\b(?:you (?:just |even )?(?:did not|didn'?t|never)|why (?:did not|didn'?t|did) you(?: not| never)?|why (?:do not|don'?t) you(?: ever)?) (?:even |just )?"
                              r"(?:say (?:anything|something|a word|so|that)|warn|tell me|stop me|mention|speak up|help)\b|\bwhat (?:are|were) you (?:\w+ ){0,3}for\b|\byou (?:could|should|might)(?: have|'ve) (?:\w+ )?(?:said|told|warned|stopped|mentioned|helped)\b"), _kept_quiet),
    ("any", _re(rf"\byou(?:'re| are) {_VERY}(?:quiet|silent)\b|\bwhy (?:are you|so) {_VERY}(?:quiet|silent)\b|\byou (?:don'?t|do not|never) (?:say|talk|speak) (?:much|a lot|anything)\b"), "you_are_quiet"),
    ("any", _re(rf"\byou(?:'re| are) {_VERY}(?:funny|hilarious)\b|\bthat(?:'s| was) {_VERY}funny\b"), "you_are_funny"),
    ("any", _re(rf"\byou(?:'re| are) {_VERY}(?:nice|kind|great|good|lovely|sweet|wonderful|amazing|the best|cool|patient|helpful|smart|clever)\b|\bi like (?:you|talking to you)\b|\bgood teacher\b"), "you_are_kind"),
    ("any", _re(r"\btell (?:me|us) (?:a|another|one more|some) (?:\w+ )?jokes?\b|\bknow (?:any|a|some) (?:good )?(?:\w+ )?jokes?\b|\bmake me laugh\b"), "joke"),
    (("lobby", "after"), _re(r"\bplay (?:a game )?(?:against|with) you\b|\byou (?:and me|play (?:against )?me|against me)\b|\b(?:can|could|will|would|do) you (?:want to )?play (?:against |with )?me\b|\bcan (?:i|we) play you\b|^\W*do you (?:also |still |ever )?play\b|\bbeat you\b"), _play_her),
    ("any", _re(r"\b(?:who|what)(?:'s| is| kind of player is) (?:the )?([a-z]+)\W*$|\btell me (?:something |more )?about (?:the )?([a-z]+)\W*$"), _who_is),
    (("lobby", "after"), _re(r"\b(?:can|could|may|let) (?:i|me|us|we) (?:play|face|fight|challenge)(?: against)? (?:the )?([a-z]{3,})\W*$|\bi(?:'d| would)? (?:want|wanna|like|love) to (?:play|face|fight|challenge)(?: against)? (?:the )?([a-z]{3,})\W*$"), _nobody),
    ("any", _re(r"^\W*(?:are you (?:still )?(?:there|here|listening|awake)|(?:can|do) you hear me|you there|hello\W+anybody there)\W*$"), "i_am_here"),
    ("any", _re(r"\bbrb\b|\b(?:i'?ll be |be )?right back\b|\bback in a (?:minute|moment|second|bit)\b|\b(?:get|getting|need|make|grab) (?:a |some |myself (?:a |some )?)?(?:coffee|tea|water|drink|snack)\b|\bphone(?:'s| is) ringing\b"), "be_right_back"),
    ("any", _re(rf"\bchess is {_VERY}(?:hard|difficult|complicated|complex|tough)\b|\bthis game is {_VERY}(?:hard|difficult|complicated)\b"), "chess_is_hard"),
    (("lobby",), _re(r"^\W*(?:(?:and|but|so) )?(?:is|was) (?:that|it|this) (?:any |a )?(?:good|bad|ok|okay|normal|high|low|decent)(?: \w+)?\W*$"), _good_number),
    (("playing", "after"), _re(r"^\W*(?:(?:and|but|so|hm+|really) )*why(?: (?:is that|is it|not|so|fine|was it ok))?\W*$"), _why_fine),
    (OPEN, _re(r"^\W*(?:(?:hm+|really|wait|but)\W+)*(?:are you (?:\w+ )?(?:sure|certain)(?: about (?:that|this|it))?|is that (?:really )?true|you sure)\W*$"), _sure),
    (OPEN, _re(r"\bi (?:do not|don'?t) (?:really )?(?:believe|agree with) (?:you|that|it|this)\b|\bthat(?:'s| is) (?:not|wrong|n't) ?(?:true|right|correct|so)?\W*$|\byou(?:'re| are) (?:wrong|mistaken)\b"), "doubt"),
    ("any", _re(r"^\W*(?:(?:ha)+h*|(?:he)+h*|lol|lmao|rofl|:-?\)|😂+|🤣+)\W*$"), "laughs"),
    # while they play
    (("playing", "after"), _SHOULD, _should_have),
    (("playing",), _re(r"\bdo you think (?:he|she|they|\w+) (?:saw|sees|noticed|notices|spotted|knows|realis\w+|realiz\w+)\b|\b(?:maybe|hope|hopefully|i think|i bet) (?:he|she|they) (?:did not|didn'?t|does not|doesn'?t|won'?t|will not) (?:see|notice|spot|realis\w+|realiz\w+)\b"), "assume_so"),
    (("playing",), _re(r"\b(?:is|how) (?!(?:this|that|it|my|your|the|there|a)\b)\w+ (?:\w+ )?(?:good|strong|any good|better than me|stronger than me)\W*$|\bhow (?:good|strong) is (?:he|she|\w+)\b|\b(?:his|her|their|\w+'s) (?:rating|elo|level)\b"), _how_good),
    (("playing",), _re(r"\b(?:offer\w*|propos\w*|suggest\w*|agree (?:to|on)|settle for|want|like|ask (?:\w+ )?for|have|make it|call it|take) (?:\w+ ){0,3}draw\b|^\W*(?:a )?draw\W*$|\bhow about a draw\b"), _a_draw),
    (("playing",), _re(r"\b(?:his|her|their|\w+'s) (?:playing )?style\b|\bhow does (?:he|she|(?!(?:this|that|it|my|the|a|one|your)\b)\w+) (?:usually |normally |like to )?play\W*$|\bwhat (?:kind|sort) of player\b"), _their_style),
    (("playing",), _re(r"\bmy (?:queen|rook|bishop|knight|horse|king)s? (?:is|are|has|looks?|feels?|does|do) (?:\w+ ){0,3}?(?:stuck|trapped|bad|useless|passive|nothing|no squares?|nowhere|sad|sleeping|asleep|lazy|locked in|shut in)\b|\b(?:don'?t|do not) (?:like|know what to do with) my (?:queen|rook|bishop|knight|horse)\b"), _own_piece),
    (("playing",), _re(r"^\W*(?:(?:the |my )?(?:one|pawn|piece) )?(?:on )?([a-h][1-8])\W*$"), _that_square),
    (("playing",), _re(rf"\b(?P<who>\w+) (?:is |are |just |always |really )*(?:play|move|answer|repl(?:y|ie)|respond|think|go|take)(?:s|es|ing)?\b[^.?!]{{0,16}}?\b(?P<pace>fast|quick(?:ly)?|slow(?:ly)?|forever|(?:so |very |too )long|ages)\b|\b(?P<who2>he|she|they)(?:'s| is| are|'re) {_VERY}(?P<pace2>fast|quick|slow)\b"), _pace),
    (("playing",), _re(rf"\b(?:scared|afraid|worried|frightened|nervous|terrified|fear|don'?t like|hate|annoying|annoys|bothers|dangerous|scary|strong|worries)\b.*\b(?:his|her|their|that|the|\w+'s) (?P<piece>queen|rook|bishop|knight|horse|pawn)\b|\b(?:his|her|their|that|\w+'s) (?P<piece2>queen|rook|bishop|knight|horse|pawn)s? (?:\w+ ){{0,2}}(?:looks?|is|are|seems?|scares?|worries|bothers|annoys) {_VERY}(?:scary|dangerous|annoying|strong|me|nasty|bad|threatening)\b"), _scared),
    (("playing",), _re(rf"\b(?:this is|that's|he's|she's|they're|is|are) {_VERY}(?:annoying|irritating)\b|\bi hate (?:this|that|his|her|him|them|it)\b|\bannoy(?:s|ing) me\b|\bso annoying\b"), "annoying_foe"),
    (("playing",), _re(rf"\b(?:i(?:'m| am)|this is|it(?:'s| is)|that(?:'s| is)|feeling) {_VERY}(?:bored|boring|dull)\b|\bnothing(?:'s| is)? (?:\w+ )?happen(?:s|ing)\b"), "boring_position"),
    (("playing",), _re(r"\b(?!(?:i|we) )\w+ (?:fell|walked|ran) (?:for|into|right into|straight into) (?:it|my trap|the trap)\b|\bgotcha\b|\bgot (?:him|her|them|you)\b|\b(?:it|that|my trap|my plan) worked\b|\btook the bait\b"), "fell_for_it"),
    (("playing",), _re(rf"\bi (?:really )?(?:like|love) (?:my|having my|where my) (?:\w+ )?(?:queen|rook|bishop|knight|horse|pawn|king|position)s?\b|\bmy (?:queen|rook|bishop|knight|horse|pawn|king)s? (?:looks?|is|are|stands?) {_VERY}(?:good|great|nice|strong|well|happy|beautiful|lovely)\b"), "like_it_there"),
    (("playing",), _re(r"\bmy (?:plan|idea) is\b|\bi(?:'m| am) (?:going to|gonna|planning to|trying to|about to) (?!resign|bed|sleep|stop|lose|give up)\w+|\bi (?:want|wanna|plan|would like|'d like) to (?:attack|mate|checkmate|go (?:for|after)|push|open|trap|get|put|bring|win|control|build)\b|\blet's attack\b"), _a_plan),
    (("playing", "after"), _re(rf"\b(?:that|this|it|what a) (?:was |is |just )?{_VERY}(?:stupid|dumb|bad|terrible|horrible|silly|awful|idiotic|careless|good|great|nice|brilliant) (?:move|one|idea)\b(?! ?\?)(?: (?:by|of|from) me)?|\bi (?:just )?(?:blundered|messed (?:it |that )?up|screwed (?:it |that )?up)\b|\bthat was {_VERY}(?:stupid|dumb|careless)(?: of me)?\W*$"), _their_own_verdict),
    (("playing",), _re(r"^\W*(?:(?:ok|okay|hm+|no|yes|sorry|please)\W+)*(?:wait|hang on|hold on|one (?:second|sec|moment|minute)|give me (?:a|one) (?:second|sec|moment|minute)|let me think|i(?:'m| am) (?:still )?thinking|just thinking|i need (?:a (?:moment|minute)|to think|time))\b"), "thinking"),
    (("playing",), _re(r"\b(?:this|that|the|my) (?:opening|defen[cs]e)\b[^?]*\b(?:any good|good|ok|okay|bad|fine|sound|playable|right)\b|\b(?:good|bad|ok|okay|sound|decent) (?:opening|defen[cs]e)\b[^?]*\?|\bwhat do you think (?:of|about) (?:this|the|my) opening\b"), _opening),
    (("playing",), _NOD, _nod),
    # after the game
    (("after",), _re(rf"^\W*(?:(?:wow|well|ok|okay|yes|yeah|hey)\W+)*(?:gg|good game|(?:that|this|it) was {_VERY}(?:good|great|nice|exciting|interesting|close|tough) (?:game|one|fight)|what a game|(?:good|great|nice|close) (?:game|one|fight))\b"), "good_game"),
    (("after",), _re(r"\bworst (?:move|mistake|blunder|moment)\b|\bbiggest (?:mistake|blunder|error)\b"), _worst),
    (("after",), _re(r"\bbest move\b.*\?|\bwhich (?:move|one) (?:was|of mine was) (?:my |the )?best\b"), "your_best"),
    (("after",), _re(r"\b(?:better|worse|as (?:good|bad)|improve\w*) (?:than|as|since) (?:the )?(?:last|before|yesterday|previous)\b"), _compared),
    (("after",), _re(r"^\W*(?:(?:yes|ok|okay|please|sure)\W+)*show me(?: (?:the game|what|it|that|them|please))?\W*$"), _show),
    (("after",), _re(rf"\bi (?:was|played|did) {_VERY}(?:badly|bad|terribl[ey]|awful(?:ly)?|horribl[ey]|poorly|like (?:an idiot|crap|a beginner|garbage)|well|good|okay|ok|worse|better|alright)\b|\bhow (?:did|do) i (?:do|play)\b|\bso many mistakes\b"), _tally),
    (("after",), _re(rf"\b(?:he|she|they|i|\w+) (?:was|were|got|just got) {_VERY}(?:lucky|unlucky)\b|\b(?:pure|just|only|lots of|dumb|bad) luck\b"), "lucky"),
    (("after",), _re(rf"\bi (?:got|was|became|felt|am) {_VERY}(?:nervous|scared|anxious|stressed|panicky|excited)\b|\bi panicked\b|\bmy hands (?:were shaking|shook)\b"), "nervous"),
    (("lobby", "after"), _NOD, _nod),
    (("after",), _re(rf"\b(?:that|this|it) was {_VERY}(?:fun|cool|enjoyable)\b|\bi (?:really )?(?:enjoyed|liked|loved) (?:that|it|this)(?: game)?\b|^\W*(?:that was )?fun\W*$"), _one_more),
)
