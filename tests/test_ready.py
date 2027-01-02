"""What Maren answers or does at once: the board, the rules, wishes, settings."""

import chess
import pytest
from test_room import Desk, analyst  # noqa: F401

from luft.board import words
from luft.board.judge import judge
from luft.board.lookup import about_a_game, look_up
from luft.board.model import Names
from luft.scenes import ready
from luft.scenes.cards import Cards
from luft.scenes.lobby import Lobby
from luft.scenes.moment import Moment
from luft.tutor import compose

pytestmark = pytest.mark.asyncio(loop_scope="module")
ITALIAN = "e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6".split()
MIDDLE = "r2q1rk1/ppp2ppp/2np1n2/2b1p1B1/2B1P1b1/2NP1N2/PPP2PPP/R2Q1RK1 w - - 4 8"


def _italian(n: int = 8) -> chess.Board:
    b = chess.Board()
    for u in ITALIAN[:n]:
        b.push_uci(u)
    return b


HE = Names(chess.WHITE, "Tomasz", "he", "him", "his")


@pytest.mark.parametrize("text,answer", [
    ("whose turn is it?", "It is your move."),
    ("Is it my turn?", "It is your move."),
    ("so who is to move", "It is your move."),
    ("how many moves have we played?", "This is move five."),
    ("What opening is this?", "This is the Italian Game, Classical Variation."),
    ("can i castle now?", "Yes, on the kingside."),
    ("Can he castle?", "As it stands, yes, on the kingside."),
    ("am i in check?", "No."),
    ("what was his last move?", "Tomasz's knight to f6."),
    ("what did he just play?", "Tomasz's knight to f6."),
    ("what attacks my pawn on e4?", "Tomasz's knight on f6 does."),
    ("who is protecting f7?", "Tomasz's king on e8 does."),
    ("what does his bishop on c5 look at?", "Tomasz's bishop on c5 attacks your pawn on f2, and it protects his pawn on a7."),
    ("where can my bishop go", None),
    ("where can my knight on b1 go?", "To a3."),
    ("am i allowed to take en passant?", "Not at the moment. It is only possible right after a pawn has gone two squares and stopped next to yours."),
    ("is bishop takes f7 check?", "Yes, that is check."),
    ("is d3 check?", "No, that is not check."),
    ("how many pawns do i have?", "You have eight pawns."),
    ("how many pieces does he have out?", "Tomasz has three of the knights and bishops out, and one still at home."),
    ("do you know how many pieces he has out?", "Tomasz has three of the knights and bishops out, and one still at home."),
    ("his bishop, was it still on f8?", "It was, and it is on c5 now."), ("is my bishop on c4?", "Yes, on c4."), ("is his knight still on b8?", "It was, and it is on c6 now."),
    ("Tomasz's knight, is it on f3?", "The knight on f3 is yours."), ("is his rook on e4?", "No rook stands on e4."),
    ("which files are open?", "None yet. There is still a pawn on every file."),
    # not for her to answer from the board alone
    ("is my pawn on e4 safe?", None), ("what would you play?", None), ("why did he play knight f6?", None), ("i want to castle", None), ("what if i castle?", None), ("should i castle?", None),
])
async def test_what_the_board_settles(text, answer):
    found = look_up(text, _italian(), HE)
    assert (found.text if found else None) == answer or (answer is None and found.text.startswith("It has"))


async def test_castling_and_why_not():
    assert look_up("can i castle?", _italian(4), HE).text == "Not yet. Something still stands between your king and that rook."
    b = _italian()
    b.push_uci("e1g1")
    assert look_up("can i still castle?", b, HE).text == "You have castled already."
    b = chess.Board("r3k2r/8/8/8/8/5b2/8/R3K2R w kq - 0 1")
    assert "moved before" in look_up("can i castle?", b, HE).text
    b = chess.Board("4k3/8/8/8/2b5/8/8/4K2R w K - 0 1")
    assert "looks at that square" in look_up("may i castle", b, HE).text


async def test_en_passant_when_it_is_there():
    b = chess.Board()
    for u in "e2e4 a7a6 e4e5 d7d5".split():
        b.push_uci(u)
    assert look_up("can i take en passant?", b, HE).text.startswith("Yes, on d6.")
    assert look_up("what is en passant?", b, HE) is None  # that is a question about the rules


async def test_opening_names_only_from_the_start():
    assert look_up("what opening is this?", chess.Board(MIDDLE), HE).text == "I have no name for this one."
    assert look_up("which opening is this", chess.Board(), HE).text == "None yet. Nobody has moved."


async def test_the_lazy_piece_and_the_weak_square():
    b = chess.Board(MIDDLE)
    assert look_up("which of my pieces is the worst?", b, HE).squares
    assert look_up("what is his weakest square?", b, HE).text


async def test_a_question_does_not_wait_for_the_model(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.game(ITALIAN)
    await d.say("what opening is this?")
    assert d.acts[-1] == "looked" and "Italian Game" in d.last
    await d.say("whose turn is it")
    assert d.last == "It's your move."
    await d.say("is my knight on f3 safe?")
    assert d.acts[-1] == "weighed"
    await d.say("how does the knight move?")
    assert "letter L" in d.last
    await d.say("how much is a queen worth?")
    assert "nine" in d.last.lower()


async def _queen_in_danger(d: Desk):
    """Queen to g4, where a knight takes her. Maren has just asked what the move was for."""
    await d.room.push(Lobby(d.room))
    board = chess.Board("rnbqkb1r/pppp1ppp/5n2/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR w KQkq - 2 3")
    v = await judge(d.room.analyst, board, chess.Move.from_uci("d1g4"))
    await d.room.push(Moment(d.room, v, HE, ms=9000, source="review"))
    await d.quiet()
    return d.room.top


async def test_what_they_should_find_is_not_told(analyst):  # noqa: F811
    d = Desk(analyst)
    moment = await _queen_in_danger(d)
    await d.say("what attacks my queen?")
    assert moment.stage == "ask" and "knight" not in d.last
    await d.say("i wanted to take on g7, i only looked at my own attack")
    while moment.stage == "probe":
        await d.say("i only looked at my own attack")
    assert moment.stage == "hint" and moment.level == 1
    await d.say("what attacks my queen on g4?")
    assert d.acts[-1] == "looked" and "knight" not in d.last and moment.level == 1
    await d.say("whose turn is it?")
    assert d.last == "It's Tomasz's move."


async def test_who_has_told_their_idea_is_not_asked_for_it_again(analyst):  # noqa: F811
    d = Desk(analyst)
    moment = await _queen_in_danger(d)
    await d.say("was that bad?")
    assert d.acts[-1] == "first_you"
    await d.say("i wanted to take on g7")
    if moment.stage == "probe":
        await d.say("was it that bad?")
    assert d.acts.count("first_you") == 1 and moment.stage == "hint"


async def test_the_question_again_in_other_words(analyst):  # noqa: F811
    d = Desk(analyst)
    moment = await _queen_in_danger(d)
    first = d.last
    await d.say("say that again please")
    assert d.last == first
    await d.say("i don't understand the question")
    assert moment.stage == "ask" and d.acts[-1] == "again" and "?" in d.last and d.last != first
    await d.say("why do you ask?")
    assert moment.stage == "ask" and d.acts[-1] == "why_ask"
    await d.say("i wanted to take on g7, i only looked at my own attack")
    while moment.stage == "probe":
        await d.say("i only looked at my own attack")
    assert (moment.stage, moment.level) == ("hint", 1)
    await d.say("what do you mean?")
    assert (moment.stage, moment.level, d.acts[-1]) == ("hint", 1, "again")


@pytest.mark.parametrize("text,scene,foe,colour", [
    ("I want to play a game", "game", None, None), ("let's play", "game", None, None), ("can i play rosa as black?", "game", "rosa", "black"), ("I'd like to play against the Locksmith", "game", "locksmith", None),
    ("play", "game", None, None), ("Let's do some puzzles", "cards", None, None), ("i want to practice forks", "cards", None, None), ("teach me something", "lesson", None, None), ("Give me a lesson", "lesson", None, None),
])
async def test_wishes(analyst, text, scene, foe, colour):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.say(text)
    top = d.room.top
    assert top.name == scene
    if foe:
        assert top.foe.id == foe
    if colour:
        assert chess.COLOR_NAMES[top.you] == colour


@pytest.mark.parametrize("text", [
    "i want to play better", "i played a game yesterday and lost", "my goal is to play without blunders", "how do i beat rosa?",
    "what did i learn last week?", "i want to stop hanging pieces", "i keep thinking about that game", "did i play well last time?", "i want to understand the endgame", "how do i get better at tactics?",
])
async def test_what_is_no_wish(analyst, text):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    assert not await ready.at_once(d.room.top, text), d.last


async def test_what_shall_we_do_and_yes(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.say("i have ten minutes, what should we do?")
    assert "first lesson" in d.last and d.room.offer
    await d.say("not now")
    assert d.room.top.name == "lobby" and not d.room.offer
    await d.say("can you make it harder?")
    assert "Shall" in d.last
    await d.say("yes please")
    assert d.room.top.name == "game"


async def test_a_running_game_is_not_dropped(analyst):  # noqa: F811
    d = Desk(analyst)
    game = await d.game(ITALIAN)
    await d.say("i want to play against rosa")
    assert d.room.top is game and d.acts[-1] == "this_first"


async def test_her_voice_and_when_she_speaks(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.say("talk a bit slower please")
    assert d.room.settings["pace"] < 1 and {"t": "prefs", "pace": d.room.settings["pace"]} in d.got
    await d.say("please turn off the voice")
    assert d.room.settings["voice"] is False
    await d.say("turn the voice back on")
    assert d.room.settings["voice"] is True
    await d.say("don't interrupt me")
    assert d.room.settings["interrupts"] == "none"


# -- a weakness they name themselves, and what is not possible in the middle of a game ------------------------------------------


@pytest.mark.parametrize("text,skill", [("i keep losing because i hang pieces", "loose"), ("I always lose my queen", "loose"), ("I never see forks", "fork"), ("my biggest problem is endgames", "endgame"),
                                        ("i'm really bad at endgames", "endgame"), ("I often miss threats", "threats")])
async def test_a_weakness_they_name_becomes_the_plan(analyst, text, skill):  # noqa: F811
    d = Desk(analyst)
    d.room.store.add("lessons", number=1, started=d.room.store.stamp(days=-1), ended=d.room.store.stamp(days=-1))  # before the first lesson she offers that
    await d.room.push(Lobby(d.room))
    await d.say(text)
    assert d.room.offer == ("start_cards", {"skill": skill})
    assert [r["text"] for r in d.room.store.rows("select text from notes where kind = 'about'")] == [text]  # in their own words
    await d.say("yes please")
    assert d.room.top.name == "cards"


async def test_a_weakness_named_in_a_game_is_watched_for_there(analyst):  # noqa: F811
    d = Desk(analyst)
    game = await d.game(ITALIAN)
    await d.say("i keep missing forks")
    assert d.room.top is game and "two of yours" in d.last and d.room.offer is None


@pytest.mark.parametrize("text", ["teach me something", "i want to do some puzzles", "let's play a game against Olga"])
async def test_a_game_that_is_going_on_comes_first(analyst, text):  # noqa: F811
    d = Desk(analyst)
    game = await d.game(ITALIAN)
    await d.say(text)
    assert d.room.top is game and d.acts[-1] == "this_first"


async def test_nobody_changes_the_opponent_in_the_middle_of_a_game(analyst):  # noqa: F811
    d = Desk(analyst)
    game = await d.game(ITALIAN)
    await d.say("can you make it harder?")
    assert d.room.top is game and d.room.offer is None and any(c.isdigit() for c in d.last), d.last


# -- a move that has not been played yet ------------------------------------------------------------------------------------------


async def test_is_this_move_all_right(analyst):  # noqa: F811
    """Before it is played they think first. Whoever asks a second time gets to see it."""
    d = Desk(analyst)
    await d.game(ITALIAN)
    await d.say("is d3 ok here?")
    assert d.acts[-1] == "aloud" and "d3" not in d.last
    await d.say("but is d3 ok?")
    assert d.room.top.name == "explore"


async def test_can_he_fork_me_is_no_when_it_is_something_else(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.game(["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f3", "c6d4"])
    await d.say("can he pin me?")
    assert "pin" in d.last or d.acts[-1] == "threat", d.last


# -- how a round of positions ends -----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("log,says", [
    ([], "score_none"), ([("own", True)], "score_one"), ([("own", False)], "score_shown"), ([("own", True)] * 3, "score_all"), ([("own", True), ("quiet", False)], "score_some"), ([("theme", False)] * 2, "score_zero"),
])
async def test_the_score_is_fair(analyst, log, says):  # noqa: F811
    d = Desk(analyst)
    scene = Cards.theme(d.room, "fork")
    scene.log = [{"source": source, "right": clean, "clean": clean} for source, clean in log]
    scene.right = sum(x["right"] for x in scene.log)
    said = scene._score()
    n, right = words.number(len(log)), words.number(scene.right)
    assert said[0] in compose.lines(says, n=n, N=n.capitalize(), right=right, Right=right.capitalize())
    assert any("tomorrow" in x.lower() for x in said) == any(source == "own" and not clean for source, clean in log)  # only their own positions come back


@pytest.mark.parametrize("ply, text, answer", [
    (21, "can he take my bishop?", "No, neither of them."), (21, "can he take it?", "No, nothing of Tomasz's can take it there."), (24, "can she take my bishop", "Yes, the one on c4, with his pawn on d5."),
    (29, "can my queen be taken?", "Yes, with his queen on e7."), (12, "could he take my knight on f3?", "Yes, with his knight on d4 or his bishop on g4."), (12, "can his queen take my knight on f3?", "Not with the queen. His knight on d4 or his bishop on g4 can."),
    (24, "can i take his pawn?", None), (24, "will he take my bishop?", None), (24, "can he take my king?", None),
])
async def test_can_he_take_it(ply, text, answer):
    b = chess.Board()
    for u in ("e2e4 e7e5 d1h5 d8e7 h5e2 b8c6 b1c3 c6d4 e2d1 d7d6 g1f3 c8g4 h2h3 g4f3 g2f3 e8c8 c3b5 c8b8 b5d4 e5d4 f1c4 g8f6 d1e2 d6d5 c4d5 f6d5 e4d5 d8d5 c2c4".split())[:ply]:
        b.push_uci(u)
    found = look_up(text, b, HE)
    assert (found and found.text) == answer


@pytest.mark.parametrize("text, yes", [
    ("can he take my bishop?", True), ("what does his queen look at?", True), ("whose turn is it?", True), ("can i still castle?", True), ("where can my knight go?", True), ("what attacks e4?", True),
    ("how does a bishop move?", False), ("where can i see my games?", False), ("what do you want?", False), ("what are you doing?", False), ("how do i castle?", False), ("who protects a passed pawn?", False), ("how am i doing?", False),
])
async def test_questions_that_need_a_position(text, yes):
    assert about_a_game(text) is yes


async def test_a_question_about_the_board_when_there_is_none(analyst):  # noqa: F811
    d = Desk(analyst)
    await d.room.push(Lobby(d.room))
    await d.quiet()
    await d.say("can he take my bishop?")
    assert "game" in d.last and d.room.offer is None
    s = d.room.store
    id = s.add("games", started=s.stamp(), ended=s.stamp(), foe="tomasz", foe_rating=830, you="white", moves=["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6", "h5f7"], result="won", reason="checkmate", curve=[50] * 8)
    await d.say("can he take my bishop?")
    assert d.room.offer == ("start_review", {"game": id})
    await d.say("yes")
    assert d.room.top.name == "review"


@pytest.mark.parametrize(("text", "answer"), [
    ("my queen on h5, that's check. can he block it?", "Yes: knight to f7 or pawn to g6."),
    ("queen to h5, can he put something in between?", "Yes: knight to f7 or pawn to g6."),
    ("can he block?", None),  # there is no check to block
])
async def test_can_he_block_it(text, answer):
    board = chess.Board("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9")
    found = look_up(text, board, Names(chess.WHITE, "Tomasz", "he", "him", "his"))
    assert (found.text if found else None) == answer


@pytest.mark.parametrize(("text", "answered"), [("who has the centre?", True), ("how many pawns are in the centre?", True), ("Maybe she just grabs the pawn in the middle?", False), ("I wanted a pawn in the centre", False)])
async def test_the_centre_is_asked_about_and_not_only_named(text, answered):
    board = chess.Board("r1bqk2r/1pp1nppp/1p1p1n2/1P6/4P1N1/2PP4/P4PPP/RN1QKB1R b KQkq - 1 10")
    found = look_up(text, board, Names(chess.WHITE, "Ines", "she", "her", "her"))
    assert (found is not None and found.text == "You have a pawn there, on e4. Ines has no pawn there.") == answered
