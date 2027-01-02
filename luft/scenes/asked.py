"""What everybody asks at the board: was that a good move, who is better, what does he want? And away from it: how am I doing?

The engine knows the first three answers and code puts them into words, so they are true. What would spoil the lesson is held
back: a mistake is talked about and not marked, and somebody who asks for the threat gets a hint first. The last one is
answered from what is stored.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

import chess

from luft.board import lookup, words
from luft.board.facts import aloud, nothing_free, point, position_facts, purpose, threat_facts
from luft.board.judge import follow, judge, standing_threat
from luft.board.model import VALUE, Fact, Idea, Line, Names, Verdict
from luft.board.motifs import exchange, find_idea
from luft.lessons import homework, plan, skills, today
from luft.opponents.roster import REGULARS
from luft.scenes.base import CLEAR, draw
from luft.store import memory
from luft.tutor import compose
from luft.tutor.speak import Brief

if TYPE_CHECKING:
    from luft.scenes.base import Scene

THREAT = 8.0  # points of win chance: less than that is no threat worth the word
STANDS = ((88, "winning"), (70, "better"), (57, "bit_better"), (43, "level"), (30, "bit_worse"), (12, "worse"), (-1, "losing"))

_NTH = re.compile(r"\bmove (?:number |no\.? ?|nr\.? ?)?(\d{1,3}|[a-z]+)\b|\b(\d{1,3})(?:st|nd|rd|th) move\b", re.I)
_SWAP = re.compile(r"\b(?:exchang|trad|swap|captur|tak|took|recaptur)\w*\b[^.?!]{0,30}?\bon ([a-h][1-8])\b", re.I)
_GONE = re.compile(r"\b(?:lost|losing|dropp?(?:ed|ing)?|hung|hanging|blunder(?:ed|ing)?|gave (?:away|up)|giving (?:away|up)) (?:my |the |a |both )*(queen|rook|bishop|knight|horse|pawn)s?\b"
                   r"|\b(?!i\b)\w+ (?:just |simply |suddenly |then )?(?:took|takes|won|wins|captured|captures|grabbed|got|gets|picked up|picks up|ate|snatched|stole) (?:my |both my )(queen|rook|bishop|knight|horse|pawn)s?\b", re.I)
# "When he got a rook on the second rank", "when his queen came to h2": a piece that arrives somewhere.
_CAME = re.compile(r"\b(?:(my|his|her|their|\w+'s) |(i|he|she|they|\w+) (?:\w+ )?(?:got|get|had|put|brought|moved|played) (?:the |a |my |his |her |their )?)(queen|rook|bishop|knight|horse|pawn|king)\b[^.?!]{0,30}?"
                   r"\b(?:on|to|into|at|onto) (?:the |my |his |her |their )?(?:([a-h][1-8])\b|(first|second|seventh|eighth|back|last|[1278](?:st|nd|th)?) (?:rank|row)|([a-h])[- ]?file)", re.I)
_RANK = {"1": 0, "f": 0, "b": 0, "l": 0, "8": 0, "e": 0, "2": 1, "s": 1, "7": 1}  # how far from the edge; from whose side they count is anybody's guess
_MATED = re.compile(r"\b(?:he|she|it|\w+) (?:check)?mated me\b|\bi (?:got|was|am) (?:check)?mated\b|\bthe (?:check)?mate\b|\bat the (?:very )?end\b", re.I)
THEIRS = re.compile(r"\b(?:his|her|their|\w+'s) (?:last |first |next )?(?:\w+ )?move\b|\b(?:move|one) (?:by|of|from) (?:him|her|them|his|hers|theirs)\b|\bdid (?:he|she|they)\b", re.I)


def named(text: str, start: chess.Board, moves: Sequence[chess.Move], names: Names, curve: dict[int, int] | None = None) -> int | None:
    """Which move of the game do they mean? By its number, by what came off on a square, by the piece they lost, or by the
    move itself. When it fits several, the one that cost the most. An index into `moves`."""
    curve, text = curve or {}, text.replace("’", "'")
    nth, swap, gone, theirs = _NTH.search(text), _SWAP.search(text), _GONE.search(text), bool(THEIRS.search(text))
    if moves and _MATED.search(text):
        return len(moves) - 1
    if not nth and not gone and (i := _arrival(text, start, moves, names)) is not None:
        return i
    count = next((g for g in nth.groups() if g), "") if nth else ""
    lost = next(g for g in gone.groups() if g).lower().replace("horse", "knight") if gone else ""
    fits: list[int] = []
    b = start.copy()
    for i, move in enumerate(moves):
        mine = b.turn == names.you
        if count and mine != theirs and count.lower() in (str(b.fullmove_number), words.number(b.fullmove_number)):
            return i
        if gone and not mine and i and (b.piece_type_at(move.to_square) and chess.piece_name(b.piece_type_at(move.to_square))) == lost:
            fits += [k for k in (i - 1, i - 3) if k >= 0]  # often it was lost a move before it was taken
        elif swap and b.is_capture(move) and chess.square_name(move.to_square) == swap.group(1).lower() or not swap and not gone and any(len(x.own_moves if mine else x.foe_moves) <= 2 and move in (x.own_moves if mine else x.foe_moves) for x in words.read_moves(text, b, names)):
            fits.append(i)
        b.push(move)
    if not fits:
        return None
    own = [i for i in fits if (start.turn == names.you) == (i % 2 == 0)] if not theirs else []
    if swap and not gone:
        return min(own or fits)  # a trade is the move that began it
    return max(own or fits, key=lambda i: ((curve.get(i) or 0) - (curve.get(i + 1) or 0), i))


def _arrival(text: str, start: chess.Board, moves: Sequence[chess.Move], names: Names) -> int | None:
    """The first move that brings such a piece to that square, rank or file."""
    m = _CAME.search(text)
    if not m:
        return None
    whose, who, kind, square, rank, file = (g.lower() if g else "" for g in m.groups())
    side = names.you if whose == "my" or who == "i" else not names.you
    kind = chess.PIECE_NAMES.index(kind.replace("horse", "knight"))
    b = start.copy()
    for i, move in enumerate(moves):
        to, was = move.to_square, move.from_square
        far = chess.square_rank(to) if side == chess.BLACK else 7 - chess.square_rank(to)  # ranks from the other side's edge
        fits = (chess.square_name(to) == square if square else far == _RANK[rank[0]] and chess.square_rank(to) != chess.square_rank(was) if rank
                else chess.square_file(to) == ord(file) - 97 != chess.square_file(was))
        if b.turn == side and b.piece_type_at(was) == kind and fits:
            return i
        b.push(move)
    return None


def lost_piece(text: str) -> bool:
    """Do they speak of a piece that went? "I hung my queen." """
    return bool(_GONE.search(text.replace("\u2019", "'")))


def last_of(text: str, start: chess.Board, moves: Sequence[chess.Move], names: Names) -> int | None:
    """"Did I do something wrong? My queen is out early." The last move they have made with a piece of that kind."""
    kinds = {chess.PIECE_NAMES.index(k.lower().replace("horse", "knight")) for k in re.findall(r"\bmy (?:own |poor )?(king|queen|rook|bishop|knight|horse|pawn)\b", text, re.I)}
    if len(kinds) != 1:
        return None
    b, out = start.copy(), None
    for i, move in enumerate(moves):
        if b.turn == names.you and b.piece_type_at(move.from_square) in kinds:
            out = i
        b.push(move)
    return out


def points(text: str) -> bool:
    """Do they mean one particular move, or just the last one? "Was that okay?" names nothing."""
    return bool(_NTH.search(text) or _SWAP.search(text) or _GONE.search(text) or words.read_squares(text) or re.search(r"\b(?:king|queen|rook|bishop|knight|horse|pawn|castl\w*|trad\w*|exchang\w*|swap\w*)\b", text, re.I))


def line(scene: Scene, kind: str, **fill: str) -> str:
    n = scene.names
    return scene.room.pick(compose.lines(kind, foe=n.foe, he=n.he, him=n.him, his=n.his, **fill))


async def say(scene: Scene, act: str, text: str, facts: tuple[Fact, ...] = (), cues: list[dict] | None = None, now: chess.Board | None = None) -> None:
    await scene.room.tell(Brief(act=act, job="", by_hand=True, facts=facts, names=scene.names, now=now or scene.view().board, fallback=(text,)), cues=[[CLEAR, *cues]] if cues else None)
    await scene.room.show()


# -- was that a good move? -------------------------------------------------------------------------------------------------


def swapped(board: chess.Board, moves: Sequence[chess.Move]) -> str:
    """What came off on that square, for the side that began: 'an even trade', 'a knight for a pawn'."""
    run: list[chess.Move] = []
    for m in moves:
        if m.to_square != moves[0].to_square or run and len(run) >= 8:
            break
        run.append(m)
    return words.trade(board, run) if len(run) >= 2 and board.is_capture(run[0]) else ""


async def look(scene: Scene, before: chess.Board, move: chess.Move) -> Verdict:
    return await judge(scene.room.analyst, before, move)


def worth(scene: Scene, v: Verdict, came_off: str = "", over: bool = False) -> str:
    """What to say about a move that is no serious mistake. `over`: the game is finished, so the better move may be named."""
    if v.board.turn != scene.names.you:
        return line(scene, "foe_fine" if v.drop < 5 else "foe_slip")
    text = f"{line(scene, 'swapped', what=came_off)} " if came_off and not came_off.startswith("nothing") else ""
    if v.drop < 5:
        return text + line(scene, "move_best" if v.label == "best" and v.best[0].moves[0] == v.move else "move_fine")
    return text + (line(scene, "little_and_better", better=words.say(v.board, v.best[0].moves[0])) if over else line(scene, "move_little"))


# -- who is better? --------------------------------------------------------------------------------------------------------


WHY = re.compile(r"\bwhy\b|\bhow come\b|\bbecause\b|\breally (?:see|get|understand)\b|\bdon'?t (?:see|get|understand)\b|\bmore pieces\b|\bcounts? (?:for )?more\b|\bworth\b", re.I)


def in_points(scene: Scene, board: chess.Board) -> Fact:
    """Who has how much, counted in pawns: the answer to "why is that better?"."""
    yours, theirs = (sum(VALUE[p.piece_type] for p in board.piece_map().values() if p.color == side and p.piece_type != chess.KING) for side in (scene.names.you, not scene.names.you))
    return Fact("points", "count", line(scene, "in_points", yours=words.number(yours), theirs=words.number(theirs)), 0, board.fen(), data={"yours": yours, "theirs": theirs})


async def standing(scene: Scene, board: chess.Board, win: float | None = None, silent: bool = False) -> None:
    """`silent`: in a puzzle only what everybody can count is said. That somebody is winning would give it away."""
    count = next(f for f in position_facts(board, scene.names) if f.id == "material")
    if scene.room.store.last_act() == "standing" and not count.text.startswith("Both"):  # they ask again: then the same thing once more is no answer
        fact = in_points(scene, board)
        return await say(scene, "standing", fact.text, (fact,))
    if silent:
        return await say(scene, "standing", f"{count.text} {line(scene, 'rest_is_yours')}", (count,))
    if board.is_game_over():
        return await say(scene, "standing", line(scene, "it_is_over"))
    if win is None:
        win = (await scene.room.analyst.lines(board, 1, nodes=900_000))[0].win
        win = win if board.turn == scene.names.you else 100 - win
    kind = next(kind for floor, kind in STANDS if win > floor)
    even = count.text.startswith("Both")
    text = line(scene, f"stands_{kind}")
    if even and kind in ("winning", "losing", "better", "worse"):
        text += f" {line(scene, 'not_in_pieces')}"
    elif not even or kind == "level":
        text += f" {count.text}"
    await say(scene, "standing", text, (count, Fact("standing", "count", text, 0, board.fen(), data={"win": round(win)})))


# -- what does he want? ----------------------------------------------------------------------------------------------------


TACTICS = {"fork": "fork", "pin": "pin", "skewer": "skewer", "mate": "mate", "backrank": "mate", "discovered": "discovered attack"}


async def threat(scene: Scene, board: chess.Board, text: str = "") -> None:
    """Is there a threat? Then the first answer is a question that helps to find it, and each time they ask again it says a little more.
    `text`: "can he fork me?" is no when he can do something else."""
    room, names = scene.room, scene.names
    if board.is_check() and board.turn == names.you:
        return await say(scene, "threat", line(scene, "check_first"))
    if board.turn != names.you or board.is_game_over():
        return await say(scene, "threat", line(scene, "wait_for_it"))
    now = (await room.analyst.lines(board, 1))[0].win
    found = await standing_threat(room.analyst, board)
    passed = board.copy(stack=False)
    passed.push(chess.Move.null())
    meant = [chess.parse_square(s) for s in re.findall(r"\b[a-h][1-8]\b", text.lower())]
    real = bool(found) and found[0].win - (100 - now) >= THREAT
    if real and found[0].moves[0].to_square in meant:  # they have found it
        return await say(scene, "threat", line(scene, "threat_named"))
    aim = next((s for s in meant if board.color_at(s) == names.you and passed.is_attacked_by(not names.you, s) and exchange(passed, s, not names.you) <= 0), None)
    if aim is not None and not real and (who := lookup.look_up(f"what attacks {chess.square_name(aim)}?", board, names)):
        return await say(scene, "threat", f"{who.text} {line(scene, 'it_holds', square=chess.square_name(aim))}", (), [{"do": "arrow", "from": chess.square_name(a), "to": chess.square_name(b), "tone": "danger"} for a, b in who.arrows])
    if not found:
        does = purpose(board, names) if scene.asked != (board.fen(), 0) else None
        scene.asked = board.fen(), 0
        more = does.text if does else line(scene, "nothing_free") if nothing_free(passed) else ""
        return await say(scene, "threat", f"{line(scene, 'no_threat')} {more}".strip(), (does,) if does else (), draw((does,)) if does else [])
    if found[0].win - (100 - now) < THREAT:
        return await say(scene, "threat", line(scene, "small_threat"))
    steps = threat_facts(chess.Board(passed.fen()), *found, names)
    _expects(scene, steps, *found, False)
    meant = TACTICS.get(skills.named(text) or "")
    await _climb(scene, "threat", board, steps, "threat_yes", "if_he_could", line(scene, "not_that_but", what=meant) if meant and meant != TACTICS.get(found[1].id) else "")


def _expects(scene: Scene, steps: list[Fact], found: Line, idea: Idea, mine: bool) -> None:
    """What would be a right answer to the hint that comes now."""
    blow = next((f for f in steps if f.reveals == 4), None)
    scene.answer = ((*idea.targets, found.moves[0].from_square, found.moves[0].to_square), blow, mine) if blow else None


_PIECE = re.compile(r"\b(king|queen|rook|bishop|knight|horse|pawn)s?\b", re.I)


async def hint_answered(scene: Scene, text: str) -> bool:
    """"The bishop on c4?" after "For which piece is the answer no?" She asked, so she says whether it is right."""
    board = scene.view().board
    squares = [chess.parse_square(s) for s in re.findall(r"\b[a-h][1-8]\b", text.lower())]
    kinds = {chess.PIECE_NAMES.index(k.lower().replace("horse", "knight")) for k in _PIECE.findall(text)}
    if not scene.answer or len(text.split()) > 12 or not (squares or kinds) or re.match(r"^\W*(?:but |and |so )?(?:what|why|how|can|could|should|who|where|do|does|did|will|would|is (?!it\b|that\b)|are|isn't (?!it\b|that\b))", text, re.I):
        return False
    about, blow, mine = scene.answer
    if squares and kinds and not any(board.piece_type_at(s) in kinds for s in squares):
        return False  # there is no such piece there: that is for the ears to sort out
    if any(s in about for s in squares) if squares else any(board.piece_type_at(s) in kinds for s in about):
        if mine:
            await say(scene, scene.room.store.last_act(), line(scene, "hint_right_mine"))
        else:
            await say(scene, "hint_right", f"{line(scene, 'hint_right')} {blow.text} {line(scene, 'do_about_it')}", (blow,), draw((blow,)))
        return True
    await say(scene, scene.room.store.last_act(), f"{line(scene, 'hint_wrong')} {scene.room.pick(aloud(scene.pointed)) if scene.pointed.reveals >= 2 else scene.room.pick(scene.pointed.data['ask'])}", (scene.pointed,))
    return True


async def _climb(scene: Scene, act: str, board: chess.Board, steps: list[Fact], opens: str, tells: str, lead: str = "") -> None:
    """One step up a hint ladder each time they ask about the same position."""
    level = scene.asked[1] + 1 if scene.asked and scene.asked[0] == board.fen() else 1
    scene.asked = board.fen(), level
    if level >= 4 and tells:
        blow = next(f for f in steps if f.reveals == 4)
        return await say(scene, act, f"{line(scene, tells)} {blow.text}", (blow,), draw((blow,)))
    fact = next(f for f in steps if f.reveals == min(level, 3))
    scene.pointed = fact
    text = f"{lead or line(scene, opens)} {scene.room.first_hint(fact, scene.room.pick(fact.data['ask']))}" if level == 1 else f"{lead} {scene.room.pick(aloud(fact))}"
    await say(scene, act, text.strip(), (fact,), draw((fact,)) if level >= 2 else [])


BEST_MOVE = re.compile(r"\b(?:best|right|correct|good) (?:move|one)\b|\bwhat (?:should|do|must|would) (?:i|you) (?:play|move|do)\b|\bwhich (?:move|piece) (?:should|do|would) (?:i|you)\b|\btell me (?:the|a|what|which)\b", re.I)


async def think(scene: Scene, board: chess.Board, text: str = "") -> None:
    """"Help me think." What matters most here, as a question: something to find, something to stop, or a piece without a job.
    No move is ever suggested. `text`: who asks for a plan hears that something else comes before it."""
    room, names = scene.room, scene.names
    lead = line(scene, "before_a_plan") if re.search(r"\bplans?\b|\baim for\b", text, re.I) else line(scene, "no_move_from_me") if BEST_MOVE.search(text) else ""
    lines = await room.analyst.lines(board, 3)
    if len(lines) > 1 and lines[0].win - lines[1].win >= THREAT:
        first = await follow(room.analyst, board, lines[0])
        idea = find_idea(board, first)
        if idea.id != "quiet" and idea.gain >= 2:
            steps = threat_facts(board, first, idea, names)
            _expects(scene, steps, first, idea, True)
            return await _climb(scene, "think", board, steps, "think_chance", "", lead)
    found = await standing_threat(room.analyst, board)
    if found and found[0].win - (100 - lines[0].win) >= THREAT:
        passed = board.copy(stack=False)
        passed.push(chess.Move.null())
        steps = threat_facts(chess.Board(passed.fen()), *found, names)
        _expects(scene, steps, *found, False)
        return await _climb(scene, "think", board, steps, "think_threat", "if_he_could", lead)
    level = scene.asked[1] + 1 if scene.asked and scene.asked[0] == board.fen() else 0
    scene.asked = board.fen(), level
    options = _nothing_on(board, names)
    text, rings = options[level % len(options)]
    await say(scene, "think", f"{lead} {text if '?' in text and '{' not in text else line(scene, text)}".strip(), (), [{"do": "ring", "squares": [chess.square_name(s) for s in rings], "tone": "you"}] if rings else [])


def _nothing_on(board: chess.Board, names: Names) -> list[tuple[str, list[chess.Square]]]:
    """Questions for a position in which nothing is going on, the most useful first."""
    you, home = names.you, chess.BB_RANK_1 if names.you else chess.BB_RANK_8
    at_home = [s for s in chess.scan_forward((board.knights | board.bishops) & board.occupied_co[you] & home)]
    king, out = board.king(you), []
    if board.is_check():
        return [("think_check", [])]
    if at_home and board.fullmove_number <= 15:
        who = [f"your {chess.piece_name(board.piece_type_at(s))} on {chess.square_name(s)}" for s in at_home]
        out.append((f"Still at home: {words.join(who)}. {'Where should it go?' if len(who) == 1 else 'Which of them do you bring out next, and where to?'}", at_home))
    if not board.queens and max(sum(len(board.pieces(k, c)) for k in (chess.KNIGHT, chess.BISHOP, chess.ROOK)) for c in chess.COLORS) <= 2:
        out.append(("think_endgame", [king]))
    if board.has_castling_rights(you) and board.queens and board.fullmove_number >= 4:
        out.append(("think_king", [king]))
    idle = [r for r in board.pieces(chess.ROOK, you) if any(board.piece_type_at(q) == chess.PAWN and board.color_at(q) == you for q in chess.SquareSet(chess.BB_FILES[chess.square_file(r)]))]
    if idle and board.fullmove_number >= 8 and any(not board.pawns & f for f in chess.BB_FILES):
        out.append(("think_file", idle))
    if board.move_stack:
        was = board.copy()
        last = was.pop()
        if aim := point(was, last, names):  # what the move they have just seen is after, in so many words
            out.insert(0, (f"{aim.text} What do you do about it?", [s for _, s in aim.arrows[:1]]))
        else:
            out.append(("think_last", []))
    return [*out, ("think_lazy", []), ("think_two", [])]


# -- how am I doing? -------------------------------------------------------------------------------------------------------

WHO_NEXT = re.compile(r"\b(?:who|whom|which (?:one|opponent|player)|against who\w*) (?:should|shall|do|can|could|would|will) (?:i|you)\b[^.?!]*\b(?:play|face|take on|recommend|suggest)|\bwho(?:'s| is) (?:next|good for me|right for me)\b", re.I)
_LAST_TIME = re.compile(r"\blast (?:time|lesson|session|week|game)\b|\bdid we\b|\byesterday\b", re.I)
_WENT_WRONG = re.compile(r"\b(?:wrong|mistakes?|blunder\w*|happened|lost?|lose)\b.*\b(?:yesterday|last (?:time|game|lesson))\b|\b(?:yesterday|last (?:time|game))\b.*\b(?:wrong|mistakes?|blunder\w*|happened|lose|lost)\b", re.I)
_REMEMBER = re.compile(r"\bremember\b|\b(?:i|i've|have i) (?:told|said)\b|\bknow about me\b|\bmy goals?\b", re.I)
_BETTER = re.compile(r"\bbetter\b|\bimprov\w*|\bprogress\b|\bhow am i\b|\bstrong\w*|\bgood at\b|\bbest at\b", re.I)


async def progress(scene: Scene, text: str) -> None:
    """Questions about the student. Every number and every quote comes from the store, so code says it."""
    s = scene.room.store
    facts, memories = needs_work(s), []
    if WHO_NEXT.search(text):
        level = s.get("rating", 800)
        due = homework.owed(s)
        p = due or min(REGULARS, key=lambda p: abs(p.rating - level))
        facts = [Fact("foe", "memory", line(scene, "play_homework" if due else "play_next", who=p.name, rating=str(p.rating)), 0, data={"foe": p.id})]
    elif _WENT_WRONG.search(text) and (row := s.row("select m.id from mistakes m join games g on g.id = m.game where g.result is not null order by g.id desc, m.win_before - m.win_after desc limit 1")):
        was = memory.of(s, row["id"])
        habit = plan.GOALS.get(skills.of(was.data["idea"]), ("", ""))[1]
        return await say(scene, "progress", f"{was.text} {habit}".strip())
    elif _REMEMBER.search(text):
        memories = [*memory.notes(s, "goal", 1), *memory.notes(s, "about", 1), *memory.notes(s, "takeaway", 1)][:2]
    elif _LAST_TIME.search(text):
        memories = [m for m in (memory.last_lesson(s), _last_game(s)) if m]
        if not memories and not facts:
            return await say(scene, "progress", line(scene, "first_time"))
    elif _BETTER.search(text):
        facts = _map(s) + facts
        memories = [m for m in (_last_game(s),) if m] if not facts else []
    said = [told(m) for m in memories] or [f.text for f in facts][:2]
    if not said and scene.name == "lobby" and not s.row("select id from lessons where ended is not null limit 1"):  # "how do I get better?" That is what the first lesson finds out
        scene.room.offer = "start_lesson", {}
        return await say(scene, "offer", line(scene, "see_you_play"))
    await say(scene, "progress", " ".join(said) or line(scene, "know_nothing_yet"), tuple(facts))


def told(m: memory.Memory) -> str:
    """Their own words, with the day on which they said them."""
    if m.kind not in ("goal", "takeaway", "about"):
        return m.text
    day = m.when[:1].upper() + m.when[1:]
    return f"{day} you {'said what you are after' if m.kind == 'goal' else 'wrote' if m.kind == 'takeaway' else 'told me'}: \"{m.data['quote'].rstrip('.')}\"."


def needs_work(s) -> list[Fact]:
    """What costs them most at the moment, as soon as there is anything to go by."""
    if not s.value("select count(*) from mistakes") and not s.value("select count(*) from attempts"):
        return []
    goal = plan.next_goal(s)
    return [Fact("plan", "memory", f"What needs work most is {goal.what}. {goal.habit}", 0, data=goal.why.data)]


def free(scene: Scene) -> bool:
    """Nothing is going on that a wish would break off."""
    return scene.name == "lobby" or scene.name == "review" and (scene.over or not scene.moments) or scene.name == "game" and bool(scene.result) and not scene.lesson or scene.name == "cards" and not scene.inside and scene.at >= len(scene.tasks)


def gone_up(s) -> Fact | None:
    """The skill that has risen most on the map lately, if one has."""
    up = max((k for k in skills.everything(s) if k.n >= 4 and k.trend >= 30), key=lambda k: k.trend, default=None)
    return Fact("up", "memory", f"{up.name}: that has gone up on your map lately.", 0, data={"skill": up.id, "trend": round(up.trend)}) if up else None


def _map(s) -> list[Fact]:
    """What stands out on the skill map: what has gone up, and otherwise what is strongest."""
    if up := gone_up(s):
        return [up]
    best = max(skills.everything(s), key=lambda k: k.rating)
    return [Fact("best", "memory", f"{best.name}: nothing stands higher on your map.", 0, data={"skill": best.id})] if best.n >= 4 and best.rating > s.get("rating", 800) else []


def tally(scene: Scene, game: int) -> Fact | None:
    """How many of their moves gave nothing away: a number that can be looked up."""
    g = scene.room.store.row("select start_fen, moves, curve, you from games where id = ?", game)
    curve, whites = json.loads(g["curve"]), today.start(g).turn
    own = [i for i in range(len(json.loads(g["moves"]))) if (i % 2 == 0) == (whites == (g["you"] == "white")) and i + 1 < len(curve) and None not in (curve[i], curve[i + 1])]
    good = sum(curve[i] - curve[i + 1] < 5 for i in own)
    text = line(scene, "tally", good=words.number(good) if good else "none", all=words.number(len(own))) if own else ""
    return Fact("tally", "count", text, 0, data={"good": good, "all": len(own)}) if own else None


async def weakness(scene: Scene, skill: str, said: str, playing: bool = False) -> bool:
    """"I keep hanging pieces." They have named it themselves, so she takes them at their word."""
    if scene.name == "lobby" and memory.stranger(scene.room.store):  # the first lesson comes before any work on it
        return False
    what, habit = plan.GOALS[skill]
    memory.keep(scene.room.store, "about", said, "said")
    if playing:
        text = line(scene, "watch_for_it", habit=habit)
    else:
        scene.room.offer = "start_cards", {"skill": skill}
        text = line(scene, "work_on_it", what=what)
    await say(scene, "weakness", text)
    return True


def _last_game(s) -> memory.Memory | None:
    r = s.row("select id, foe, result, ended from games where result in ('won', 'lost', 'drawn') order by id desc limit 1")
    if not r:
        return None
    w, foe = memory.when(r["ended"], s.now()), memory.foe_name(r["foe"])
    how = {"won": f"You won against {foe}", "lost": f"You lost to {foe}", "drawn": f"You drew with {foe}"}[r["result"]]
    return memory.Memory(f"g{r['id']}", "game", f"{how} {w}.", w, foe, (r["id"],))
