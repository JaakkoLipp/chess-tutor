"""What the student says when a position is over, in the middle of a game, or to somebody they have only just met."""

import random

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board.judge import judge
from luft.board.model import Names
from luft.scenes import asked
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


async def test_a_draw_is_offered_and_answered(analyst):
    """Level and late: agreed. Level and early: played on. And a question about it offers nothing yet."""
    d = Desk(analyst)
    await d.game([], "8/5pk1/6p1/8/8/6P1/5PK1/8 w - - 0 41")
    game = d.room.top
    await d.say("Can I offer him a draw?")
    assert d.written in {x.format(he="he", foe="Tomasz", Foe="Tomasz") for x in compose.LINES["may_offer"]} and not game.result
    await d.say("yes")
    assert game.result == "drawn" and game.reason == "agreement"
    d = Desk(analyst)
    await d.game(["e2e4", "e7e5"])
    await d.say("I would like to offer a draw now.")
    assert not d.room.top.result and any(m["t"] == "foe" for m in d.got) and not any(m["t"] == "tutor" for m in d.got)


@pytest.mark.parametrize(("words", "entry"), [("How do I win an endgame like this?", "endgame"), ("how do I win?", "mate"), ("how does a game end", "mate"), ("how do i win a game of chess", "mate")])
async def test_how_to_win(words, entry):
    assert glossary.find(words)[0].id == entry


async def test_who_names_both_pieces_has_said_it_all(analyst):
    """"I did not notice his pawn went to f6 and attacks my rook": nobody has to ask where that pawn can go."""
    v = await judge(analyst, chess.Board("8/6kp/5pp1/4R3/8/7P/5rPK/8 w - - 0 31"), chess.Move.from_uci("h3h4"))
    words = "Oh! I was so busy with my own plan that I did not notice his pawn went to f6 and attacks my rook."
    assert answers.noticed(v, words)[0] == "all"
    assert answers.noticed(v, "I did not notice the pawn on f6")[0] == "striker"
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.WHITE, "Tomasz", "he", "him", "his"), ms=9000, source="review"))
    await d.quiet()
    await d.say(words)
    assert d.acts[-1] == "found", d.last


async def test_the_habit_fits_the_size_of_the_mistake(analyst):
    """One move deep, and nothing said about it: then "look three moves further" is no advice."""
    v = await judge(analyst, chess.Board("6k1/2Rn1pbp/5np1/1P2p3/4b3/4B2P/1r1NBPP1/6K1 w - - 0 21"), chess.Move.from_uci("c7d7"))
    d = diagnosis.Diagnosis(signs=diagnosis.signs(v))
    d.add("stopped_early", 0.5, "")
    how = diagnosis.fact(d)
    assert d.error == "stopped_early" and not d.clear and how.data["habit"] not in diagnosis.ERRORS["stopped_early"]["habit"]


class Picks:
    """A language model that has one answer."""

    ready = True

    def __init__(self, id: str):
        self.id = id

    async def json(self, *args, **kwargs):
        return {"id": self.id}


async def test_the_model_picks_an_answer_and_writes_none():
    words = "why does she bring her lady out so soon?"
    assert not glossary.find(words)
    assert (await glossary.nearest(Picks("queen_early"), words)).text.startswith("A queen that comes out early")
    assert await glossary.nearest(Picks("none"), words) is None
    assert await glossary.nearest(Picks("maren"), words) is None and await glossary.nearest(Picks("made_up"), words) is None


async def test_more_moments_than_one_sitting(analyst):
    """Five were announced and three were shown: then she says that there are two more, and home offers those two."""
    from luft.lessons import today
    from luft.scenes.review import Review

    line = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 f3g5 d7d5 e4d5 f6d5 d1f3 f7f6 c4d5 c6d4 f3h5 g7g6 h5h4 d8d5".split()
    d = Desk(analyst)
    s = d.room.store
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=line, result="lost", reason="resignation", curve=[50] * 17 + [20] * 2)
    for ply, lost in ((4, 10), (8, 12), (10, 20), (12, 25), (16, 30)):
        b = chess.Board()
        for u in line[:ply]:
            b.push_uci(u)
        s.add("mistakes", game=id, ply=ply, at=s.stamp(), source="game", fen=b.fen(), played=line[ply], reply="d8d5", better="a2a3", idea="loose", kind="allowed", win_before=50, win_after=50 - lost, ms=1500)
    review = Review(d.room, id)
    assert [r["ply"] for r in review.moments] == [10, 12, 16] and review.rest == 2
    for r in review.moments:
        s.set("mistakes", r["id"], told=1)
    await d.room.push(Lobby(d.room))
    d.room.stack.append(review)
    await review._end()
    assert "two more" in d.last.lower()
    assert next(o for o in today.offers(s, 800) if o["kind"] == "review")["line"] == "Two moments to talk about."


async def test_the_first_words_are_kept_and_not_asked_again(analyst):
    """Somebody new tells how they lose before there has been a lesson. The lesson does not ask for it once more."""
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.say("Hi. A friend told me about this. I keep losing games I was winning, I just hang my pieces.")
    s = d.room.store
    note = s.row("select * from notes where kind = 'about'")
    assert note and "friend" not in note["text"] and "hang my pieces" in note["text"]
    assert d.acts[-1] == "offer" and "quarter of an hour" in d.last
    await d.say("yes")
    assert d.room.top.name == "lesson" and "usually look like" not in d.last
    await d.say("I want to beat my brother in law")
    assert not any("usually look like" in b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"])


async def test_how_do_i_get_better_leads_to_the_first_lesson(analyst):
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await asked.progress(d.room.top, "how do I get better?")
    assert d.written in compose.LINES["see_you_play"]
    await d.say("yes")
    assert d.room.top.name == "lesson"


OPENED = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"


async def _in_game(analyst, fen: str, you: str = "white") -> Desk:
    d = Desk(analyst)
    await d.game([], fen, you)
    return d


async def test_can_i_take_that_is_thinking_aloud(analyst):
    """A plain yes would be advice. She asks what the other side does then."""
    d = await _in_game(analyst, "r1bqkb1r/pppp1ppp/2n2n2/4N3/4P3/8/PPPP1PPP/RNBQKB1R b KQkq - 0 4", "black")
    await d.say("Can I take the knight on e5?")
    assert d.acts[-1] == "aloud", (d.acts[-1], d.last)


async def test_she_takes_up_what_they_have_seen(analyst):
    eyes = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 5 4"
    d = await _in_game(analyst, eyes, "black")
    await asked.threat(d.room.top, d.room.top.view().board, "does she want to take on f7?")
    assert "bishop on c4" in d.written and d.written.split(". ", 1)[1] in compose.lines("it_holds", he="he", square="f7"), d.written
    mate = "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3"
    d = await _in_game(analyst, mate, "black")
    await asked.threat(d.room.top, d.room.top.view().board, "she wants to take on f7 with queen and bishop?")
    assert d.written in compose.lines("threat_named", he="he"), d.written


async def test_a_plan_has_to_wait_when_something_hangs(analyst):
    d = await _in_game(analyst, "r1bqkbnr/pppp1ppp/2n5/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR b KQkq - 3 3", "black")
    await asked.think(d.room.top, d.room.top.view().board, "I have no idea. What is my plan?")
    assert any(d.written.startswith(x) for x in compose.LINES["before_a_plan"]), d.written


async def test_she_can_explain_her_own_drawing(analyst):
    d = await _in_game(analyst, "r4rk1/pp3ppp/8/8/4n3/2B5/1N3PPP/R3R1K1 w - - 0 25")
    await d.say("What do the red arrows mean?")
    assert "knight on e4 can take your bishop on c3" in d.written or d.written in compose.LINES["drawing"], d.written
    await d.say("and what are the red stripes?")
    assert "weak square" in d.written or d.written in compose.LINES["drawing"], d.written


async def test_a_yes_has_a_button_as_long_as_it_is_asked(analyst):
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await asked.progress(d.room.top, "how do I get better?")
    assert d.room.state()["offer"]
    await d.say("no, not now")
    assert not d.room.state()["offer"]


async def test_a_protector_they_had_forgotten(analyst):
    fen = "r3r1k1/pp3ppp/8/8/4n3/2B5/PN3PPP/R3R1K1 w - - 0 25"
    b = chess.Board(fen)
    v = await judge(analyst, b, chess.Move.from_uci("b2c4"))
    assert v.is_mistake
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.WHITE, "Rosa", "she", "her", "her"), ms=9000, source="review"))
    await d.say("My knight on b2 was not protected, so I put it on a protected square.")
    assert "did have a protector: your bishop on c3" in d.last, d.last


FAR_BISHOP = ("rnbqkb1r/p2ppnpp/2p5/1p6/8/1P1P1Q2/P1P2PPP/RNB1K1NR b KQkq - 0 7", "f7g5")


async def test_who_only_presses_buttons_hears_what_was_wrong(analyst):
    """Take it back, play something better: then she may say it."""
    d = Desk(analyst)
    v = await judge(analyst, chess.Board(FAR_BISHOP[0]), chess.Move.from_uci(FAR_BISHOP[1]))
    await d.room.push(Lobby(d.room))
    await d.room.push(Moment(d.room, v, Names(chess.BLACK, "Rosa", "she", "her", "her"), ms=9000, source="review"))
    await d.room.handle({"t": "act", "name": "takeback", "args": {}})
    await d.move(v.best[0].moves[0].uci())
    said = " ".join(b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"])
    assert "bishop takes your knight on g5" in said, said


def test_a_move_is_not_named_twice_in_one_breath():
    from types import SimpleNamespace

    past = SimpleNamespace(when="on Monday", foe="Pekka", data={"cause": SimpleNamespace(kind="before", words={"victim": "pawn on e4", "striker": "queen", "land": "e4", "mover": "knight"})})
    for seed in range(8):
        text = compose.same_way(past, random.Random(seed), first="that move")
        assert "hat move" in text


async def test_plain_questions_get_plain_answers(analyst):
    """What a strict coach asked her, and got no answer to."""
    from luft.scenes.explore import Explore

    d = await _in_game(analyst, "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
    await d.say("Just tell me the best move please.")
    assert any(d.written.startswith(x) for x in compose.LINES["no_move_from_me"]), d.written
    await d.say("is my king safe?")
    assert "still stands in the middle" in d.written
    await d.say("why is castling good?")
    assert "In the middle" in d.written
    await d.say("I don't understand, explain it simpler")
    assert "castling brings a rook" in d.written
    await asked.standing(d.room.top, d.room.top.view().board)
    await d.say("why not d3?")
    assert isinstance(d.room.top, Explore) and d.acts[-1] == "explore"


async def test_who_gives_up_on_themselves_has_not_resigned(analyst):
    d = await _in_game(analyst, "r1b1k2r/pppp1ppp/8/4P3/1b6/2N5/PPP2PPP/R1BQKB1R b KQkq - 0 8", "black")
    await d.say("I give up, I am just not made for chess")
    assert not d.room.top.result
    await d.say("I resign")
    assert d.room.top.result or d.room.top.name != "game"


async def test_a_pawn_that_falls_later_is_no_reason(analyst):
    """4...d6 is a good move. She once explained it with a pawn that fell four moves later, and then it came back."""
    board = chess.Board("r1bqkb1r/pppp1ppp/2n2n2/1B2pQ2/4P3/8/PPPP1PPP/RNB1K1NR b KQkq - 5 4")
    v = await judge(analyst, board, chess.Move.from_uci("d7d6"))
    assert v.idea.id == "quiet" or v.kind == "missed" or v.idea.ply == 0


async def test_which_piece_do_you_mean(analyst):
    """She had asked about a piece, and when somebody asked which one, she said that she had not meant a piece."""
    d = await _in_game(analyst, "r1b1kb1r/ppppqppp/2n2n2/4p1N1/2B1P3/8/PPPP1PPP/RNBQK2R w KQkq - 5 5")
    await d.say("what does he threaten?")
    if d.room.top.pointed:
        await d.say("Which piece do you mean?")
        assert d.acts[-1] == "threat" and d.room.top.asked[1] == 2, d.last
        await d.say("Just show me with an arrow please")
        assert d.room.top.asked[1] == 4 and "takes" in d.last, d.last


async def test_what_is_wrong_with_my_move(analyst):
    from test_followup import _hinted

    d = await _hinted(analyst, ("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9", "e3c5"), 1)
    assert d.room.top.missed
    await d.say("But what is wrong with my move?")
    assert d.acts[-1] == "whats_wrong" and len(d.last.split()) > 8, d.last


async def test_after_a_miss_in_the_first_lesson(analyst):
    """How could I have seen it, the same position again, and what was wrong with mine: each gets its own answer."""
    d = await one(analyst, QUIET, "quiet")
    await d.move("b3d5")
    await d.say("how could I have seen that before I took the pawn?")
    assert d.acts[-1] == "how_to_see" and len(d.last.split()) > 12, d.last
    await d.press("again")
    await d.move("h2h3")
    assert "Queen takes d5" in d.written or "queen takes d5" in d.written, d.written  # not "There was no trick here"
    d = await one(analyst, QUIET, "quiet")
    await d.move("b3d5")
    await d.say("what was wrong with my move?")
    assert d.room.top.name == "explore"


async def test_why_it_is_mate(analyst):
    d = await one(analyst, "6k1/5ppp/8/8/8/8/8/4R1K1 w - - 0 1", "backrank")
    await d.move("e1e8")
    await d.say("why cant the king run away to f8?")
    assert d.acts[-1] == "why_mate" and "covers f8 and h8" in d.last, d.last


async def test_she_knows_the_answer_to_her_own_hint(analyst):
    """"The bishop on c4?" was a right answer, and she asked what it was doing there."""
    d = await _in_game(analyst, "r1bqk2r/pppp1ppp/2n2n2/2b1p1N1/2B1P3/8/PPPP1PPP/RNBQK2R b KQkq - 5 4", "black")
    await d.say("what does he want?")
    await d.say("the pawn on a7?")
    assert d.acts[-1] == "threat" and ("Not that one" in d.last or "isn't it" in d.last), d.last
    await d.say("the pawn on f7?")
    assert d.acts[-1] == "hint_right" and "takes your pawn on f7" in d.last, d.last


@pytest.mark.parametrize("fen, move, reply, ways", [
    ("rnbqkbnr/ppp1pppp/8/3p4/4P1b1/8/PPPP1PPP/RNBQKBNR w KQkq - 0 3", "b1c3", "g4d1", "put something in between"),  # taking on g4 would cost the queen
    ("r7/pp5p/8/8/2b5/P3R3/3R1PPP/2k3K1 w - - 2 33", "e3c3", "c1d2", "move your rook to a safe square"),  # nobody takes a king
    ("r2qk1r1/ppp2p2/2n1bB2/4p3/5p2/3P4/PPP5/R2QKBR1 b Qq - 0 16", "d8f6", "g1g8", "move your rook to a safe square, protect it or take the rook"),
])
def test_only_ways_out_that_work(fen, move, reply, ways):
    from types import SimpleNamespace as N

    board = chess.Board(fen)
    v = N(board=board, move=chess.Move.from_uci(move), reply=N(moves=[chess.Move.from_uci(reply)]))
    assert Moment._ways_out(N(v=v, who=N(you=board.turn))) == ways


def test_a_question_is_not_a_goal():
    from luft.store.db import Store

    s = Store(":memory:")
    memory.keep(s, "goal", "how do I get better at it, what exactly should I do in my next game", "said")
    assert not memory.notes(s, "goal", 1)
    memory.keep(s, "goal", "I want to reach 1000 by summer", "said")
    assert memory.notes(s, "goal", 1)


def test_was_it_protected_or_not():
    """"But the queen was protected by my knight and the pawn, or not?" It was, and it does not help."""
    from types import SimpleNamespace as N

    from luft.scenes.lesson import Lesson

    board = chess.Board("rnb1kbnr/pppp1ppp/5q2/4p3/4P1N1/8/PPPP1PPP/RNBQKB1R w KQkq - 0 1")
    said = Lesson._was_it_protected(N(hit=(board, chess.Move.from_uci("g4f6"))))
    assert said.startswith("Yes, your pawn on g7 and your knight on g8") and "a knight for a queen" in said, said
