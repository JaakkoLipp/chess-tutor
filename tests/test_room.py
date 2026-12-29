"""The whole room without a browser and without a language model: real rules, real engine, every line written by code."""

import asyncio
import json
import re

import chess
import numpy as np
import pytest
import pytest_asyncio

from luft.board.judge import judge
from luft.board.model import Names
from luft.engine.stockfish import Analyst
from luft.lessons.cards import due
from luft.room import Room
from luft.scenes.cards import Cards, Task, own
from luft.scenes.game import Game
from luft.scenes.lobby import Lobby
from luft.scenes.moment import Moment
from luft.store.db import Store
from luft.tutor import compose
from luft.tutor.llm import LLM

pytestmark = pytest.mark.asyncio(loop_scope="module")


class People:
    """Players who have no preferences."""

    def policy(self, board, *_):
        moves = list(board.legal_moves)
        return {m: 1 / len(moves) for m in moves}

    def by_rating(self, board, ratings, foe=None):
        moves = list(board.legal_moves)
        return moves, np.full((len(ratings), len(moves)), 1 / len(moves))


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def analyst():
    async with Analyst(slots=1) as a:
        yield a


class Desk:
    """What a browser would see and do."""

    def __init__(self, analyst):
        self.room = Room(Store(":memory:"), analyst, People(), LLM(), None, seed=1)
        self.room.tempo = 0
        self.got: list[dict] = []
        self.room.listeners.add(self._take)

    async def _take(self, msg):
        self.got.append(msg)

    async def quiet(self):
        while tasks := [t for t in self.room.tasks if not t.done()]:
            await asyncio.wait(tasks, timeout=20)

    async def game(self, moves: list[str], fen: str | None = None, you: str = "white") -> Game:
        await self.room.push(Lobby(self.room))
        id = self.room.store.add("games", started=self.room.store.stamp(), foe="tomasz", foe_rating=830, you=you, moves=moves, start_fen=fen)
        game = Game.again(self.room, id)
        await self.room.push(game)
        await self.quiet()
        return game

    async def move(self, uci: str):
        await self.room.handle({"t": "move", "uci": uci, "ms": 9000})
        await self.quiet()

    async def say(self, text: str):
        await self.room.handle({"t": "say", "text": text})
        await self.quiet()

    async def press(self, name: str):
        await self.room.handle({"t": "act", "name": name})
        await self.quiet()

    @property
    def acts(self) -> list[str]:
        return [m["act"] for m in self.got if m["t"] == "tutor"]

    @property
    def last(self) -> str:
        return " ".join(b["text"] for b in [m for m in self.got if m["t"] == "tutor"][-1]["beats"])

    @property
    def written(self) -> str:
        """The last beat as it stands in the program, without the short forms."""
        return self.room.store.recent(n=1)[0]


async def test_mating_move_ends_the_game_and_she_says_so(analyst):
    d = Desk(analyst)
    game = await d.game(["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6"])
    await d.move("h5f7")
    assert (game.result, game.reason) == ("won", "checkmate")
    assert d.acts[-1] == "game_over" and "checkmate" in d.last.lower() and not re.search("Tomasz (?:won|wins|has)", d.last)
    assert not d.room.busy
    curve = json.loads(d.room.store.value("select curve from games"))
    assert len(curve) == 8 and None not in curve and curve[-1] == 100  # no holes, and mate is a hundred for whoever gives it


async def test_being_mated_ends_the_game_too(analyst):
    d = Desk(analyst)
    game = await d.game([], "6k1/8/8/8/8/6q1/8/r5K1 w - - 0 1")  # it is mate already
    assert game.result == "lost" and d.acts[-1] == "game_over"


async def test_a_mistake_is_talked_about_until_it_is_understood(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    assert d.room.top.name == "moment" and d.acts == ["ask"] and "?" in d.last
    await d.say("i win a pawn and hit the queen")
    assert "e5" not in d.last  # nothing is given away yet
    while d.room.top.stage in ("ask", "probe"):
        await d.say("i win a pawn and hit the queen")
    await d.say("the bishop")
    assert d.acts[-1] == "half" and ("bishop" in d.last or "right piece" in d.last) and "queen" not in d.last  # that part is right, and the rest is still theirs to find
    await d.say("his queen takes the bishop")
    assert "found" in d.acts
    if d.room.top.stage == "split":
        await d.say("no, i did not see it")
    await d.move("e1c1")
    assert d.acts[-1] == "then"  # he can still take, and there is one good answer
    await d.move("f3f4")
    assert d.acts[-1] == "then_hint"
    await d.move("d1d5")
    assert {"then_found", "close"} <= set(d.acts)
    assert d.room.top.name == "game"
    assert d.room.store.value("select solved from mistakes") == 1


async def test_a_forbidden_move_is_explained_once(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    for _ in range(2):
        await d.room.handle({"t": "refused", "from": "e5", "to": "g7"})
    assert d.acts == ["refused"] and "between your king and Tomasz's queen" in d.last


async def test_after_the_game_she_asks_before_she_shows(analyst, monkeypatch):
    monkeypatch.setattr("luft.scenes.review.SHORT", 0)
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    await d.press("play_on")
    await d.press("resign")
    assert d.acts[-1] == "game_over" and "one moment" in d.last.lower() and d.last.endswith("?")
    await d.press("start_review")
    assert d.room.top.name == "review" and d.acts[-1] == "review" and d.last.endswith("?")
    await d.say("when i took on d5 with the knight")
    assert d.room.top.name == "moment" and "review_answer" in d.acts
    await d.press("play_on")
    assert d.room.top.name == "review" and d.acts[-1] == "review_end"


CARD = "r1bqkb1r/1pp2ppp/p1np1n2/4p3/2B1P3/P1N2N2/1PPP1PPP/R1BQK2R w KQkq - 0 6"  # they played Nd5, and Tomasz could take on e4


async def cards(analyst) -> Desk:
    """One old mistake of their own is due today."""
    desk = Desk(analyst)
    s = desk.room.store
    game = s.add("games", started=s.stamp(days=-1), foe="tomasz", foe_rating=830, you="white", moves=[], result="won")
    mistake = s.add("mistakes", game=game, at=s.stamp(days=-1), source="game", fen=CARD, played="c3d5", reply="f6e4", better="f3g5", idea="loose", kind="allowed", win_before=59, win_after=48)
    s.add("cards", mistake=mistake, fen=CARD, idea="loose", answer="f3g5", due=s.stamp(), created=s.stamp(days=-1))
    await desk.room.push(Lobby(desk.room))
    await desk.room.go(Cards(desk.room, [own(s, c) for c in due(s)]))
    await desk.quiet()
    return desk


async def test_an_old_mistake_is_right_when_the_blow_is_gone(analyst):
    desk = await cards(analyst)
    await desk.move("d2d3")  # not the sharpest move, but it protects the pawn
    assert desk.acts[-1] == "solved"
    assert "Tomasz's knight" in desk.last
    assert desk.room.store.row("select stage from cards")["stage"] == 1


async def test_a_question_about_a_move_is_an_answer_and_costs_nothing(analyst):
    desk = await cards(analyst)
    await desk.say("what about bishop takes f7?")
    assert desk.acts[-1] == "not_yet" and desk.room.top.wrong == 0
    await desk.say("what about knight to g5?")
    assert desk.acts[-1] == "solved" and "f7" in desk.last


async def _talk_about(d: Desk, fen: str, played: str, words: str, once: bool = False) -> None:
    """Straight into the conversation about one move, as in the talk after a game. They say the same until she stops asking, or only `once`."""
    import chess

    from luft.board.judge import judge
    from luft.board.model import Names
    from luft.scenes.moment import Moment

    await d.room.push(Lobby(d.room))
    board = chess.Board(fen)
    v = await judge(d.room.analyst, board, chess.Move.from_uci(played))
    await d.room.push(Moment(d.room, v, Names(board.turn, "Tomasz", "he", "him", "his"), ms=9000, source="review"))
    await d.quiet()
    while d.room.top.stage in ("ask", "probe"):
        await d.say(words)
        if once:
            break


async def test_it_is_the_queen_that_attacks_the_rook_as_well(analyst):
    """"Yes, the knight on c3. It also attacks your rook": the knight does nothing of the kind."""
    for seed in range(6):
        d = Desk(analyst)
        await _talk_about(d, "rnb1kb1r/p2pp1pp/2p5/qp4B1/8/1P1P1Q2/P1P2PPP/RN2K1NR w KQkq - 1 9", "b1c3", "it looked natural")
        d.room.rng.random = lambda seed=seed: 0.4 + seed / 10
        d.got.clear()
        await d.move("a5c3")
        said = [b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"]]
        if hits := [x for x in said if "rook on a1" in x]:
            assert not re.search(r"(?:knight|c3)[^.]*\. It also", hits[0]), hits
            return
    raise AssertionError("she never says what else it hits")


async def test_why_they_moved_is_no_guess_at_what_comes(analyst):
    """"I did not like that knight on c6." She has not asked yet what the trouble is."""
    d = Desk(analyst)
    await _talk_about(d, "r1bqkb1r/pppp1ppp/2n2n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w KQkq - 1 4", "g1f3", "I just didn't like that knight on c6 staring at me, so I got my knight out of there before it caused problems.")
    said = [b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"]]
    assert len(said) >= 2 and not any(re.search(r"\bnot (?:with )?(?:a|the) knight", x, re.I) for x in said), said


async def test_a_quiet_mistake_gets_a_plain_reason(analyst):
    d = Desk(analyst)
    await _talk_about(d, "rnbk1b1r/ppp1q1pp/8/4Q3/3P4/8/PPP2PPP/RNB2RK1 b - - 2 10", "b8c6", "i didnt know what to do so i developed the knight")
    top = d.room.top
    assert (top.v.idea.id, top.v.kind, top.v.plain) == ("quiet", "missed", "queens_off")
    assert "e5" not in d.last and "queen" not in d.last  # the first hint is general
    assert top.view().board.fen() == top.v.board.fen()  # it is about their own move, one move earlier
    await d.say("i could trade queens")
    assert top.solved and d.acts[-1] in ("why", "close")
    assert d.room.store.value("select plain from mistakes") == "queens_off"


async def _queen_lost_for_nothing(d: Desk):
    """Queen to g4, and the knight takes it. They see it, and play something else. This time she asks how they found it."""
    d.room.rng.random = lambda: 0.5
    await _talk_about(d, "rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3", "d1g4", "i only looked at my own attack, i wanted to take on g7")
    await d.say("his knight takes my queen")
    moment = d.room.top
    if moment.stage == "split":
        await d.say("no, i did not see it")
    await d.move("b1c3")
    assert moment.stage == "why" and moment.diagnosis.clear
    return moment


async def test_their_own_explanation_is_kept_and_answered(analyst):
    """They say what they looked at this time. If that is just what the first move had lacked, her answer is about that look."""
    from luft.tutor import compose

    d = Desk(analyst)
    moment = await _queen_lost_for_nothing(d)
    await d.say("um, honestly? i looked at what his knight could take before i moved")
    assert d.acts[-1] == "kept"
    assert d.room.store.value("select text from notes where kind='takeaway'") == "I looked at what his knight could take before i moved"
    assert d.written in moment._lines(f"look_{moment.diagnosis.error}"), d.last
    d = Desk(analyst)
    await _queen_lost_for_nothing(d)
    await d.say("honestly i was only staring at my own attack")
    assert d.written in compose.lines("knows_it"), d.last


async def test_a_sentence_about_a_piece_that_is_not_there_is_not_kept(analyst):
    d = Desk(analyst)
    await _queen_lost_for_nothing(d)
    await d.say("i looked at whether the knight on h5 was protected")
    assert d.acts[-1] == "close"
    assert not d.room.store.value("select count(*) from notes where kind='takeaway'")


async def test_she_does_not_claim_an_empty_notebook_after_a_talk(analyst):
    from luft.tutor import compose

    d = Desk(analyst)
    game = await d.game(["e2e4", "e7e5"])
    d.room.store.add("mistakes", game=game.id, ply=1, at=d.room.store.stamp(), source="game", fen=game.board.fen(), played="g1f3", better="b1c3", idea="loose", kind="allowed", win_before=60, win_after=30, solved=1, told=1)
    for m in ("g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6", "e1g1", "f8e7"):
        game.board.push_uci(m)
    await d.press("resign")
    assert not any(line in d.last for line in compose.lines("no_notes")), d.last


async def test_the_truth_may_come_out_at_the_end(analyst):
    """At first they only say what they wanted. When they explain the better move, they say what had slipped their mind."""
    from luft.tutor import compose, spoken

    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    board = chess.Board("r1b2rk1/p4pbp/5np1/2QNq1B1/8/8/PPP1BPPP/3R1RK1 b - - 1 16")
    talk = Moment(d.room, await judge(analyst, board, chess.Move.from_uci("e5e2")), Names(chess.BLACK, "Pekka", "he", "him", "his"), ms=9000)
    await d.room.push(talk)
    await d.say("the queen looked strong there and i wanted to grab that")
    while talk.stage in ("ask", "probe"):
        await d.say("i wanted to grab that")
    await d.say("the bishop takes my knight")
    if talk.stage == "split":
        await d.say("no")
    await d.move("f6d5")
    assert talk.stage == "why"
    await d.say("my queen was still guarding the knight on f6 the first time, and i forgot that")
    assert talk.diagnosis.error == "moved_the_guard" and any("still guarding" in quote for _, _, quote in talk.diagnosis.why)
    assert d.last in {spoken.spoken(x) for x in compose.lines("knows_it")}  # they have said it themselves


async def test_a_lesson_that_is_broken_off_does_not_swallow_the_homework(analyst):
    from luft.lessons import homework
    from luft.scenes.lesson import Lesson

    d = Desk(analyst)
    s = d.room.store
    await d.room.push(Lobby(d.room))
    s.add("lessons", number=1, started=s.stamp(days=-1), ended=s.stamp(days=-1), goal="fork", why="", takeaway="When I move, I look at the squares his knights can reach.")
    task = homework.give(s, 1, "fork", d.room.rng)
    s.add("attempts", at=s.stamp(), source="own", skill="fork", right=1)
    for _ in range(2):  # sat down, got up again, sat down once more
        await d.room.go(Lesson(d.room))
        assert d.acts[-1] == "recap" and "three positions" in d.last.lower() and "one" in d.last.lower()
        await d.room.home()
    new = homework.give(s, 2, "fork", d.room.rng)
    old = s.row("select * from homework where id = ?", task["id"])
    assert old["checked"] and old["done"] == 1 and homework.open_task(s)["id"] == new["id"]
    assert new["kind"] == "game"  # they alternate


BISHOP = "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11"  # after 11.Nxd5 the queen takes on e5 with check


async def test_an_objection_is_weighed_and_answered(analyst):
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.go(Cards(d.room, [Task(BISHOP, "own", "loose", card=None)]))
    await d.quiet()
    await d.move("c3d5")
    assert d.acts[-1] == "not_yet"
    await d.say("hmm. the knight hits the queen though?")  # so it does, and it does not help
    assert d.acts[-1] == "weighed" and "Tomasz" not in d.last and "queen takes your bishop on e5" in d.last
    await d.say("my knight protects the bishop on e5")
    assert d.acts[-1] == "weighed" and "knight on" in d.last and "doesn't defend" in d.last


async def test_a_recapture_that_does_not_exist_is_not_confirmed(analyst):
    d = Desk(analyst)
    await d.game([], BISHOP)
    await d.move("c3d5")
    while d.room.top.stage in ("ask", "probe"):
        await d.say("i win a pawn and hit the queen")
    await d.say("if he takes i take back with the pawn")  # nobody has named a square yet
    assert d.acts[-1] == "back" and d.last.endswith(("?", ".")) and "e5" not in d.last and d.room.top.level == 1
    await d.press("hint")
    await d.say("if he takes i take back with the pawn")
    assert d.acts[-1] == "back" and "pawn" in d.last and d.room.top.level == 2
    await d.say("the queen takes my knight on e5")  # the right square, and the wrong name for what stands on it
    assert d.acts[-1] == "found" and "On e5 stands your bishop, not a knight." in d.last


async def test_a_false_belief_is_put_right_without_giving_the_answer_away(analyst):
    d = Desk(analyst)
    await d.game([], BISHOP)
    await d.move("c3d5")
    await d.say("i win a pawn and hit the queen")
    while d.room.top.stage in ("ask", "probe"):
        await d.say("i win a pawn and hit the queen")
    assert d.room.top.stage == "hint" and d.room.top.level == 1
    await d.say("nothing can take my bishop on e5")
    assert d.acts[-1] == "weighed" and "queen" not in d.last and d.room.top.level == 1
    await d.say("my knight attacks his queen")  # true, but not what this is about: on to the next hint
    assert d.room.top.level == 2


async def test_a_game_that_is_not_lost_is_not_given_up_without_a_question(analyst):
    from luft.tutor import compose

    d = Desk(analyst)
    game = await d.game(["e2e4", "e7e5", "g1f3", "b8c6"])
    await d.press("resign")
    assert game.result is None and "?" in d.last or "level" in d.last
    assert [b.name for b in game.buttons()] == ["play_on", "resign"]
    await d.press("play_on")
    assert game.result is None and "resign" in [b.name for b in game.buttons()] and not game.unsure
    await d.press("resign")
    await d.press("resign")
    assert (game.result, game.reason) == ("lost", "resignation")
    assert any(d.last.startswith(x) for x in compose.lines("resigned_early", foe=game.foe.name, he=game.who.he)), d.last


async def test_a_lost_game_may_be_resigned_at_once(analyst):
    d = Desk(analyst)
    game = await d.game([], "3qk3/8/8/8/8/8/r6P/6K1 w - - 0 1")
    await d.press("resign")
    assert game.result == "lost"


async def test_a_word_to_the_person_comes_once_a_game(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    await d.say("sorry, i just wanted the pawn")
    said = [b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"]]
    assert sum(any(a in t for a in compose.LINES["aside_sorry"]) for t in said) == 1
    await d.say("sorry, no idea")
    said = [b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"]]
    assert sum(any(a in t for a in compose.LINES["aside_sorry"]) for t in said) == 1


async def test_why_is_that_better_gets_a_count_and_not_the_same_line(analyst):
    d = Desk(analyst)
    await d.game([], "rnbqk2r/pppp1ppp/8/4p3/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 5")
    await d.say("who is better here?")
    first = d.last
    await d.say("i dont really see why")
    assert d.last != first and "nine" in d.last and "thirty-nine" in d.last


async def test_a_move_that_was_just_played_out_is_not_news(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    await d.press("takeback")
    await d.say("why not queen takes a7?")
    assert d.room.top.name == "explore"
    await d.press("back")
    await d.move("a4a7")
    assert any(x in d.last for x in ("played out", "just seen", "a minute ago"))


async def test_what_it_costs_is_said_even_when_nothing_is_better(analyst):
    d = Desk(analyst)
    await d.game([], "r5k1/p1p2ppp/1p6/2p5/2q2B2/5Q2/PP4PP/4R1K1 b - - 1 18", you="black")
    await d.say("why not rook to d8?")
    assert d.room.top.name == "explore" and "c7" in d.last and "pawn" in d.last.split("c7")[1], d.last
    assert not any(x in d.last for x in ("That holds.", "That works.", "Nothing bad comes of it.")), d.last


async def test_a_vague_move_is_asked_about_and_not_played(analyst):
    d = Desk(analyst)
    await _talk_about(d, "rnbk1b1r/ppp1q1pp/8/4Q3/3P4/8/PPP2PPP/RNB2RK1 b - - 2 10", "b8c6", "i didnt know what to do so i developed the knight")
    await d.say("maybe push a pawn somewhere to get some space")
    assert d.room.top.name == "moment" and not d.room.top.solved and d.acts[-1] != "why", d.last


async def test_the_right_square_and_the_wrong_piece(analyst):
    d = Desk(analyst)
    await _talk_about(d, "8/1pr4p/4k1p1/p3p1P1/B2b4/1K5R/N7/8 w - - 2 36", "h3h7", "it was just standing there")
    top = d.room.top
    while top.stage in ("ask", "probe"):
        await d.say("it was just standing there")
    await d.say("his bishop just takes my rook on h7")
    assert "doesn't reach h7" in d.last and "found" not in d.acts and top.stage == "hint"
    await d.say("oh, his rook takes my rook")
    assert "found" in d.acts


async def test_a_chance_of_their_own_is_done_by_their_own_piece(analyst):
    d = Desk(analyst)
    await _talk_about(d, "rnbqkbnr/pp3ppp/2p5/3p4/2PP1N2/5N2/PP3PPP/R1BQKB1R b KQkq - 0 9", "d5c4", "fewer pieces, easier to play")
    top = d.room.top
    while top.stage in ("ask", "probe"):
        await d.say("fewer pieces, easier to play")
    assert top.v.kind == "missed" and chess.square_name(top.v.best[0].moves[0].from_square) == "f8"
    await d.say("i thought the bishop")
    assert "Tomasz's bishop" not in d.last


async def test_the_reply_they_expected_is_played_and_weighed(analyst):
    d = Desk(analyst)
    await _talk_about(d, "b6r/p2kbB1p/1p1p1npB/4p3/7N/3P4/PP3PPP/2R3K1 w - - 0 17", "h4g6", "i was sure he would play rook to c8")
    assert d.room.top.stage == "hint" and d.acts[-1] == "not_that" and d.room.top.level == 0  # rook to c8 does no harm, and there is something else
    assert "pawn" not in d.last and "g6" not in d.last


async def test_both_ends_of_the_line_are_taken_up(analyst):
    d = Desk(analyst)
    await _talk_about(d, "1k3b1r/ppp1qppp/8/3r4/3p4/5P1P/PPPPQP2/R1B1K2R w KQ - 0 15", "c2c4", "i wanted to hit his rook with the pawn")
    top = d.room.top
    assert top.v.idea.id == "pin" and top.stage == "hint"
    await d.say("the queen, my king is behind it")
    assert d.acts[-1] == "half" and "queen on e2" in d.last and "king on e1" in d.last and "not alone" not in d.last


async def test_what_becomes_of_the_threat_is_said_in_particular(analyst):
    import random

    import chess

    from luft.board.model import Names
    from luft.tutor.blow import answered

    who, was, rook = Names(chess.WHITE, "Tomasz", "he", "him", "his"), chess.Board("1k3b1r/ppp1qppp/8/3r4/3p4/5P1P/PPPPQP2/R1B1K2R w KQ - 0 15"), chess.Move.from_uci("d5e5")
    for new, must in (("e2e7", "your queen takes it"), ("e1d1", None)):
        before, now = was.copy(), was.copy()
        before.push_uci("c2c4")
        now.push_uci(new)
        for seed in range(6):
            fact = await answered(analyst, random.Random(seed), who, before, rook, now, 0, (chess.E2, chess.E1))
            assert "rook" in fact.text and (must or "king") in fact.text, fact.text


async def test_after_erasing_she_has_never_met_them(analyst):
    d = Desk(analyst)
    await d.game(["e2e4", "e7e5"])
    d.room.store.put("settings", {"name": "Kim", "pace": 0.9})
    await d.say("i wanted to attack")
    await d.room.erase()
    s = d.room.store
    assert d.room.top.name == "lobby" and not s.rows("select * from games") and not s.rows("select * from said")
    await d.quiet()
    assert d.room.settings["name"] == "" and d.room.settings["pace"] == 0.9
    assert {"t": "log", "entries": []} in d.got
    assert "Maren" in d.last  # she says who she is, as on the first day


async def test_the_whole_answer_ends_the_hints(analyst):
    """Both sentences are from talks. She said "You see that right" to the first one and "Which move with that knight would you like least?" to the second."""
    for fen, played, words in (
        ("r2k3r/p1pp3p/bp6/2b2p1P/2q3p1/3N2B1/1P2RPP1/3Q1RK1 w - - 1 25", "f1e1", "Oh wait \u2014 the queen can just take on d3, can't she. My knight's sitting there and I completely missed her."),
        ("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4PQ2/1B3N2/PPPP1PPP/RNB1K2R w KQ - 2 10", "f4h4", "Oh wait, her knight on e5 takes my f3 pawn and that's check on my king."),
        ("rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "g7g6", "Oh. The queen on h5 could just take the pawn on e5, and that's check on my king. And it's hitting my rook on h8 too, isn't it?"),
    ):
        d = Desk(analyst)
        await _talk_about(d, fen, played, "it looked ok I guess")
        assert d.room.top.stage == "hint"
        await d.say(words)
        assert "found" in d.acts and d.room.top.stage in ("split", "retry"), (words, d.last)
        told = " ".join(b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"])
        assert "f3 pawn" not in words or "On f3 stands your knight, not a pawn." in told and "takes your queen on h4" in told  # the slip, and what the check was for


async def test_a_fork_hits_the_knight_they_did_not_mean(analyst):
    d = Desk(analyst)
    await _talk_about(d, "r1bqk2r/pp3ppp/2nbpn2/1Np5/3pP3/1B1P1N2/PPP2PPP/R1BQK2R w KQkq - 2 8", "f3g5", "just moved it")
    await d.say("Queen to a5 is check, and it hits my knight on g5 too.")
    assert "found" in d.acts and any("knight on b5" in b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"]), d.last


async def test_a_guess_gets_a_word_before_the_next_hint(analyst):
    """"Is he hitting back with a pawn or something?" It is the queen. And "maybe the bishop?", when only the student has one, is still about the other side."""
    d = Desk(analyst)
    await _talk_about(d, "r1bqkbnr/2p1pppp/p1p5/4P3/3p4/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 6", "f3d4", "i saw a free pawn and took it")
    n = len(d.got)
    await d.say("Hmm, I'm not seeing anything scary yet. Is he hitting back with a pawn or something?")
    beats = [b["text"] for m in d.got[n:] if m["t"] == "tutor" for b in m["beats"]]
    assert "pawn" in beats[0] and any(x in beats[0] for x in ("Not with", "not a", "isn't what", "isn't a", "None of")) and len(beats) == 2, beats

    d = Desk(analyst)
    await _talk_about(d, "1kr2b1r/pp1q4/3p4/P2PpN1p/1P3p2/3Q1P2/6PP/R4RK1 b - - 0 23", "b7b6", "just moved it")
    top = d.room.top
    while top.level < 2:
        await d.say("hint")
    top.asking = "Which of Tomasz's pieces can get at that pawn?"  # and not what they could take back with
    await d.say("Maybe the bishop? I honestly didn't check.")
    assert d.last.startswith("Tomasz has no bishop any more."), d.last
    n = len(d.got)
    await d.say("Maybe the bishop?")
    assert not any("no bishop" in b["text"] for m in d.got[n:] if m["t"] == "tutor" for b in m["beats"])  # once is enough


async def test_after_a_few_moves_there_is_no_turning_point_to_ask_for(analyst):
    d = Desk(analyst)
    await d.game([], "r3kbnr/pp1nq1pp/8/2ppB3/Q7/2N2P1P/PPP2PP1/R3KB1R w KQkq - 2 11")
    await d.move("c3d5")
    await d.press("play_on")
    await d.press("resign")
    await d.press("start_review")
    assert d.room.top.name == "moment" and d.acts[-1] == "ask" and "d5" in d.last


ALONE = ("rnb1kbnr/ppp2ppp/8/8/3q4/8/PPK2PPP/RNBQ1BNR b kq - 1 7", "d4c4")  # the queen gives check, and the bishop takes her


async def test_what_they_own_up_to_is_taken_up(analyst):
    """Her second question is about one thinking error. Who admits it is answered on that, and not with a yes to something else."""
    d = Desk(analyst)
    await _talk_about(d, *ALONE, "I wanted my queen near their king. I never think about what they could do.", once=True)
    assert d.room.top.stage == "probe" and d.last.endswith("?")
    await d.say("That's the part I skipped. I didn't think about which other pieces could come and help.")
    assert any(line in d.last or line in " ".join(d.room.store.recent(n=2)) for line in compose.lines("so_attacked_alone", piece="queen", foe="Tomasz")), d.last
    assert "Yes" not in d.last and d.room.top.diagnosis.error == "attacked_alone"


async def test_who_says_it_at_once_is_not_asked(analyst):
    d = Desk(analyst)
    await _talk_about(d, *ALONE, "I just wanted to get my queen near his king and check him. I wasn't really thinking about what else I could bring in.", once=True)
    assert d.room.top.stage == "hint" and "probe" not in d.acts


async def test_why_taking_back_does_not_help_is_said_and_shown(analyst):
    d = Desk(analyst)
    await _talk_about(d, "r1bqkb1r/pp3ppp/2n2n2/3Pp3/2B5/5N2/PP3PPP/RNBQK2R b KQkq - 0 8", "f6d5", "I counted the attackers and defenders on d5.")
    await d.say("The bishop takes on d5. But the bishop was pinned to the king.")
    said = [m for m in d.got if m["t"] == "tutor"][-1]
    assert "No bishop was pinned to a king." in d.last and "queen takes your queen" in d.last
    assert [c["uci"] for b in said["beats"] for c in b["cues"] if c["do"] == "play"] == ["c4d5", "d8d5", "d1d5"]


async def test_the_right_square_with_a_pawn_on_it_that_is_not_there(analyst):
    d = Desk(analyst)
    await _talk_about(d, "4r1k1/p5pp/8/1pp1P3/4R1P1/8/P6P/2K5 b - - 0 23", "c5c4", "Nothing was going on, so I just moved something.")
    await d.say("no idea")
    await d.say("Oh, the king could take that f7 pawn, right?")
    assert d.last.startswith("There's no pawn on f7.") and "king" in d.last.split(".", 1)[1] and d.room.top.stage == "retry"


QUEEN_C4 = ("rnb1kbnr/ppp2ppp/8/8/3q4/8/PPK2PPP/RNBQ1BNR b kq - 1 7", "d4c4")
FORK_F7 = ("r1bqkbnr/2p1pppp/p1p5/4P3/3p4/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 6", "f3d4")


@pytest.mark.parametrize(("where", "hints", "guess", "answer"), [
    (QUEEN_C4, 2, "I don't see it. Maybe his knight?", "None of Tomasz's knights can take on c4."),
    (QUEEN_C4, 2, "no idea, is it the knight that's hanging?", "knight"),  # their own knight: not "none of Tomasz's knights"
    (QUEEN_C4, 1, "not sure, maybe my queen?", "queen"),
    (QUEEN_C4, 2, "I don't know... maybe he just pushes a pawn?", "pawn"),
    (FORK_F7, 1, "Hmm, maybe the pawn in front?", "pawn"),
])
async def test_a_shy_guess_gets_an_answer(analyst, where, hints, guess, answer):
    """Who is stuck often guesses a little, in half a sentence. The next hint alone would mean that nobody was listening."""
    d = Desk(analyst)
    await _talk_about(d, *where, "i just played it")
    while d.room.top.level < hints:
        await d.press("hint")
    await d.say(guess)
    said = [m for m in d.got if m["t"] == "tutor"][-1]["beats"]
    assert answer in said[0]["text"], d.last
    assert ("None of" in d.last) == answer.startswith("None of") and d.last.count("?") == 1


async def test_a_pawn_yes_but_which_one(analyst):
    d = Desk(analyst)
    await _talk_about(d, "1kr2b1r/pp1q4/3p4/P2PpN1p/1P3p2/3Q1P2/6PP/R4RK1 b - - 2 23", "b7b6", "i just played it")
    while d.room.top.level < 1:
        await d.press("hint")
    await d.say("no idea, maybe a pawn?")
    assert d.written in {line.format(piece="pawn") for line in compose.LINES["which_of_them"]}
    await d.say("the one on b6")
    assert "b6" in d.last or "pawn" in d.last


@pytest.mark.parametrize("words", ["maybe he just takes my knight on c3?", "oh, his knight takes my knight, check", "wait, he can take on c3"])
async def test_an_answer_before_the_first_hint_is_an_answer(analyst, words):
    """The blow is there only since their move. Whoever says it while she is still asking for their thinking has found it."""
    d = Desk(analyst)
    await _talk_about(d, "r1b1kb1r/pp1pqppp/n7/8/4nQ2/8/PPPP1PPP/RNB1KBNR w KQkq - 0 6", "b1c3", "I attack his knight on e4 again, and it develops my knight", once=True)
    assert d.room.top.stage in ("probe", "hint") and "hint1" not in d.acts
    await d.say(words)
    assert "found" in d.acts and "hint1" not in d.acts, d.last


QXG6 = ("2k1qr2/ppp1nNp1/3p2r1/2nPp2Q/2P1P3/1PN5/P4PPP/R4RK1 w - - 1 17", "h5g6")  # the rook has a protector: the knight
BG4 = ("rnbqkb1r/ppp2ppp/3p1n2/3Pp1B1/4P3/8/PPP2PPP/RN1QKBNR b KQkq - 2 4", "c8g4")  # Bxf6, and after the recapture Qxg4


async def test_the_reason_for_the_first_move_is_no_reason_for_the_second(analyst):
    d = Desk(analyst)
    await _talk_about(d, *QXG6, "I counted the attackers and defenders on g6, we have enough there")
    await d.say("knight takes g6")
    await d.move("f7g5")
    assert d.room.top.stage == "why", d.last
    await d.say("Counted who's attacking g6 and who's defending it, seemed like I had enough there.")
    assert "ueen takes g6" in d.written and "Counted, and not guessed" not in d.written


async def test_a_piece_that_can_be_recaptured_does_not_hang(analyst):
    d = Desk(analyst)
    await _talk_about(d, *BG4, "I wanted to attack her queen")
    await d.say("if the bishop takes on f6, I don't think I have anything to take back with. Did I leave the knight just hanging there?")
    assert "found" in d.acts and "though" in d.last and "can take back, and then" in d.last, d.last


async def test_who_sees_the_move_and_misses_the_protector_hears_both(analyst):
    """"With nobody guarding it": the bishop on g7 does."""
    d = Desk(analyst)
    await _talk_about(d, "r1b2rk1/p4pbp/5np1/2QNq1B1/8/8/PPP1BPPP/3R1RK1 b - - 1 16", "e5e2", "I was just looking at my queen")
    await d.say("Oh... her bishop can take on f6, can't it? And my knight's just sitting there with nobody guarding it anymore.")
    assert "bishop" in d.last and re.search(r"protect|defend", d.last) and "g7" in d.last, d.last


async def test_two_pieces_named_shyly_are_both_right(analyst):
    d = Desk(analyst)
    await _talk_about(d, "rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "g7g6", "I was worried about his knight on b1, so I pushed the pawn to head it off")
    assert "hint1" in d.acts
    await d.say("Can't say I see it. If it's one square hitting two of mine, my first instinct is the king and the rook, but that's just pattern-matching.")
    assert "king" in d.last and "rook on h8" in d.last and re.search(r"\b(?:right|yes)\b", d.last, re.I) and "I mean" not in d.last, d.last


async def test_a_loose_pawn_is_loose_and_still_not_what_she_means(analyst):
    d = Desk(analyst)
    await _talk_about(d, "8/R6p/4k3/8/3r4/6K1/PPP3PP/5r2 b - - 0 27", "e6f5", "I was looking where my king can go after")
    await d.say("I not see it. Maybe the pawn on the side? He is alone there, I think.")
    assert "pawn" in d.last and re.search("bigger|not what I mean", d.last), d.last


async def test_the_right_question_is_called_one(analyst):
    d = Desk(analyst)
    await _talk_about(d, *QXG6, "I counted the attackers and defenders on g6, we have enough there")
    await d.say("If it doesn't work, then somebody I counted as defending isn't actually doing it. Which piece am I overrating?")
    assert "question" in d.last or "looking for" in d.last or "find out" in d.last, d.last


async def test_a_queen_that_is_taken_with_check_is_not_much_of_a_check(analyst):
    from luft.board.credit import credit
    from luft.board.judge import judge
    from luft.board.model import Names

    b = chess.Board("r2qk2r/ppp2ppp/8/8/2B5/8/PPP2PPP/R2QK2R b KQkq - 0 1")
    v = await judge(analyst, b, chess.Move.from_uci("d8d1"))
    assert credit(v, ["king"], Names(b.turn, "Rosa"))[0] == "credit_check_only"


async def test_the_conversation_has_headings(analyst):
    """Read later, a lesson, a game and the talk after it are told apart. A heading is nobody's line, and it is never the last one said."""
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.handle({"t": "act", "name": "start_game", "args": {"opponent": "tomasz", "color": "white"}})
    await d.quiet()
    log = d.room.log()
    heads = [e for e in log if not e["who"]]
    assert [h["text"] for h in heads] == ["Game with Tomasz"] and heads[0]["at"] and not heads[0]["now"]
    assert any(m["t"] == "heading" and m["text"] == "Game with Tomasz" for m in d.got)
    assert "Game with Tomasz" not in d.room.store.recent(("maren", "you"))
    await d.press("leave")
    await d.press("start_lesson")
    assert [e["text"] for e in d.room.log() if not e["who"]] == ["Game with Tomasz", "Lesson"]
