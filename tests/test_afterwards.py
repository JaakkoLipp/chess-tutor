"""What the student says when a position is over, in the middle of a game, or to somebody they have only just met."""

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board.judge import judge
from luft.board.model import Names
from luft.scenes.cards import Cards, Task
from luft.scenes.lobby import Lobby
from luft.scenes.moment import Moment
from luft.store import memory
from luft.tutor import answers, compose, diagnosis, glossary
from luft.tutor.listen import Heard

# ruff: noqa: F811
pytestmark = pytest.mark.asyncio(loop_scope="module")

QUIET = "3q3r/p4pk1/1p1b2pp/3p4/3P4/1Q6/PP1B1PPP/2R3K1 w - - 0 1"  # Qxd5 falls to Bxh2+
PINNED = "r4k1r/p2p2p1/n2P1p1p/q1pP4/1p6/1P2QN2/P4PPP/R1B1K2R b KQ - 0 1"  # Re8 wins the queen


async def one(analyst, fen: str, skill: str, quick: bool = True) -> Desk:
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.push(Cards(d.room, [Task(fen, "quiet" if skill == "quiet" else "theme", skill), Task(QUIET, "quiet", "quiet")], inside=1, quick=quick))
    await d.quiet()
    return d


@pytest.mark.parametrize("words", ["Oh no. What should I have played then?", "what is a good move here instead of Qxd5?", "show me", "what was the right move?"])
async def test_what_would_have_been_better(analyst, words):
    d = await one(analyst, QUIET, "quiet")
    await d.move("b3d5")
    assert "try it again" in d.last or "another go" in d.last
    await d.say(words)
    assert d.acts[-1] == "show" and d.room.top.name == "cards" and "takes d5" not in d.written, d.last
    assert "nobody has won or lost" not in d.written


async def test_why_can_he_not_just_take_it(analyst):
    """It is about the position after the capture, and it can be seen on the board."""
    d = await one(analyst, QUIET, "quiet")
    await d.move("b3d5")
    await d.say("why can the king not just take the bishop?")
    assert d.room.top.name == "explore" and d.written in compose.LINES["best_and_yet"]
    await d.press("back")
    assert d.room.top.name == "cards" and d.room.top.done


async def test_another_try_that_does_not_count(analyst):
    d = await one(analyst, QUIET, "quiet")
    await d.move("b3d5")
    await d.say("can i try that again?")
    top = d.room.top
    assert not top.done and top.board.fen() == chess.Board(QUIET).fen()
    await d.move("c1c6")
    assert top.done and top.right == 0 and len(top.log) == 1 and not top.log[0]["right"]


async def test_a_question_about_a_move_is_no_answer(analyst):
    d = await one(analyst, PINNED, "pin")
    for words in ("why not Kf7?", "but why not Qb5, it stops castling?"):
        await d.say(words)
        assert d.room.top.name == "explore", d.last
        assert "You can do that" not in d.written and "leaves you" not in d.written
        await d.press("back")
    assert not d.room.top.done and not d.room.top.log
    await d.move("a8e8")
    assert d.acts[-1] in ("goes_on", "solved")


BISHOP = ("r1bqkb1r/ppp4p/5pp1/3Bp1NQ/3n4/8/PPPP1PPP/RNB1K2R w KQkq - 0 9", "h5h4")  # the knight on g5 stands between the queen and d5


async def test_right_about_the_bishop_and_wrong_about_the_queen(analyst):
    v = await judge(analyst, chess.Board(BISHOP[0]), chess.Move.from_uci(BISHOP[1]))
    for words in ("my bishop on d5 was protected by the queen and now it is not.", "Oh, my bishop on d5 isn't protected any more.", "the bishop is no longer protected"):
        assert answers.noticed(v, words) == ("bare", chess.D5), words
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.WHITE, "Tomasz", "he", "him", "his"), ms=9000, source="review"))
    await d.quiet()
    await d.say("Ah, now I see: my bishop on d5 was protected by the queen and now it is not.")
    assert d.acts[-1] == "half" and "before" in d.written and "guarding" not in d.written


async def test_nobody_is_asked_again_what_they_looked_at():
    d = diagnosis.Diagnosis()
    d.add("saw_only_own_attack", 1.0, "")
    d.add("first_idea_only", 0.9, "")
    assert any("check before" in q for q in diagnosis.question(d, {}))
    assert not any("check before" in q or "looked at" in q for q in diagnosis.question(d, {"near": "I only looked at the queen"}))


async def test_you_said_nothing(analyst):
    """She has seen it. She says so, and shows it if they want."""
    d = Desk(analyst)
    await d.game([], "r1bqkb1r/ppp4p/5pp1/3Bp1NQ/3n4/8/PPPP1PPP/RNB1K2R w KQkq - 0 9")
    await d.say("you said nothing. what are you there for?")
    assert d.written in compose.LINES["nothing_to_stop_for"]
    game = d.room.top
    row = memory.note(d.room.store, await judge(analyst, chess.Board(BISHOP[0]), chess.Move.from_uci(BISHOP[1])), "game", game.id, 4000)
    await d.say("I just lost my bishop and you said nothing. What are you there for?")
    assert d.written in compose.LINES["saw_it"]
    await d.say("yes")
    assert d.room.top.name == "moment" and d.room.top.row == row
    await d.press("play_on")
    assert d.room.top is game and not game.result


@pytest.mark.parametrize(("words", "asks"), [("who are you?", True), ("What are you, a robot?", True), ("what are you there for", False), ("what are you doing", False), ("what are you saying", False)])
async def test_who_are_you(words, asks):
    assert any(e.id == "maren" for e in glossary.find(words)) == asks


@pytest.mark.parametrize("words", ["What does 870 mean, Lichess or chess.com?", "is that a lichess rating?", "what does that number mean"])
async def test_the_number_is_her_own(words):
    assert "my own estimate" in glossary.find(words)[0].text


async def test_a_joke_is_heard():
    from luft.scenes import talk

    assert talk.joking(Heard("I would tell them to check whether the horse has life insurance, haha", "answers", {}, "", "amused"))
    assert not talk.joking(Heard("haha I only looked at my queen", "explains", {"near": "I only looked at my queen"}, "", "amused"))


async def test_the_short_game_does_not_end_in_a_fight(analyst):
    d = Desk(analyst)
    await d.game([], "r1bqkbnr/ppp2ppp/2np4/4p3/2B1P3/5N2/PPPP1PPP/RNBQ1RK1 w kq - 0 4")
    game = d.room.top
    game.board.push_san("d4")
    game.board.push_san("exd4")
    assert game._in_a_fight()
    game.board.push_san("Nxd4")
    game.board.push_san("Bd7")
    assert not game._in_a_fight()


async def test_should_i_resign_is_a_question(analyst):
    """She answers it. The game is theirs, and it goes on until they say so."""
    d = Desk(analyst)
    await d.game([], "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5Q2/PPPP1PPP/R1B1K1N1 w Qkq - 0 4")  # a rook and a knight down
    game = d.room.top
    for words in ("Now my knight is gone too. Should I resign?", "is it time to give up?", "I am so done, this is lost"):
        await d.say(words)
        assert not game.result, words
    await d.say("ok, i resign")
    assert game.result == "lost"


async def test_when_the_game_is_over_she_may_tell(analyst):
    d = Desk(analyst)
    await d.game([], BISHOP[0])
    game = d.room.top
    memory.note(d.room.store, await judge(analyst, chess.Board(BISHOP[0]), chess.Move.from_uci(BISHOP[1])), "game", game.id, 4000)
    await game._finish("lost", "resignation")
    await d.quiet()
    await d.say("just tell me the best move please")
    assert d.written in compose.LINES["look_through"]
    await d.say("yes")
    assert d.room.top.name in ("review", "moment")


@pytest.mark.parametrize("words", ["I JUST SAID I did not know. Stop asking me questions!!", "just get on with it", "stop asking"])
async def test_who_has_had_enough_is_shown(analyst, words):
    d = Desk(analyst)
    v = await judge(analyst, chess.Board(BISHOP[0]), chess.Move.from_uci(BISHOP[1]))
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.WHITE, "Tomasz", "he", "him", "his"), ms=9000, source="review"))
    await d.quiet()
    while d.room.top.level < 1:
        await d.press("hint")
    await d.say(words)
    assert "show" in d.acts, d.last


async def test_a_joke_does_not_go_into_the_notebook(analyst, monkeypatch):
    d = Desk(analyst)
    v = await judge(analyst, chess.Board(BISHOP[0]), chess.Move.from_uci(BISHOP[1]))
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.WHITE, "Tomasz", "he", "him", "his"), ms=9000, source="review"))
    await d.quiet()
    top = d.room.top
    monkeypatch.setattr(d.room.rng, "random", lambda: 0.1)
    while top.stage in ("ask", "probe"):
        await d.say("i only looked at my queen")
    await d.say("his queen takes my bishop")
    await d.move("d5f7")
    if top.stage == "why":
        await d.say("I looked whether the horse has life insurance, haha")
    assert not d.room.store.rows("select * from notes where kind = 'takeaway'")


async def test_their_queen_came_and_my_answer_was_the_mistake(analyst):
    """They name the move before theirs. The moment she had stopped at is their answer to it."""
    from luft.scenes.review import Review

    line = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 f3g5 d7d5 e4d5 f6d5 d1f3 f7f6 c4d5 c6d4 f3h5 g7g6 h5h4 d8d5".split()
    d = Desk(analyst)
    s = d.room.store
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=line, result="lost", reason="resignation", curve=[50] * 17 + [20] * 2)
    for ply, played, better in ((16, "h5h4", "d5f7"), (10, "d1f3", "g5f7")):
        b = chess.Board()
        for u in line[:ply]:
            b.push_uci(u)
        s.add("mistakes", game=id, ply=ply, at=s.stamp(), source="game", fen=b.fen(), played=played, reply="d8d5", better=better, idea="loose", kind="allowed", win_before=49, win_after=20, ms=1500)
    await d.room.push(Lobby(d.room))
    await d.room.go(Review(d.room, id))
    await d.quiet()
    await d.say("when his pawn came to g6 I did not know what to do, so I moved the queen away")
    assert d.room.top.name == "moment" and d.room.top.v.move.uci() == "h5h4"


async def test_how_does_he_play(analyst):
    d = Desk(analyst)
    await d.game([])
    await d.say("What is his style? What do I have to watch out for?")
    assert "traps" in d.last
