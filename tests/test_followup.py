"""What she answers when a student is nearly right, or right about something else. Each of these went wrong in a talk once."""

import re

import chess
import pytest
from test_room import Desk, _talk_about, analyst  # noqa: F401

from luft.store.memory import Memory
from luft.tutor import compose
from luft.tutor.spoken import spoken

pytestmark = pytest.mark.asyncio(loop_scope="module")

ROOK_ON_H7 = ("8/1pr4p/4k1p1/p3p1P1/B2b4/1K5R/N7/8 w - - 2 36", "h3h7")
ROOK_ON_B8 = ("r7/3k3p/8/1pP5/5B2/1K6/P7/8 b - - 0 42", "a8b8")
KNIGHT_ON_G4 = ("r1bqk2r/1pp1nppp/1p1p1n2/1P2N3/4P3/2PP4/P4PPP/RN1QKB1R w KQkq - 0 10", "e5g4")
KNIGHT_ON_G6 = ("b6r/p2kbB1p/1p1p1npB/4p3/7N/3P4/PP3PPP/2R3K1 w - - 0 17", "h4g6")
QUEEN_ON_B5 = ("r1bqk1nr/ppp4p/5p2/2bpp3/3n1P2/3Q2PB/PPPP3P/RNB1K1NR w KQkq - 4 9", "d3b5")
PAWN_TO_G6 = ("rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "g7g6")
BUSY_PAWN = ("rnb1k1nr/ppp2p2/3p1q2/2b1p1pp/2B1P3/3P1Q1N/PPP2PPP/RNB1K2R w KQkq - 0 8", "c1g5")


def _heard(d: Desk) -> str:
    """Everything she has said since the last look, and forget it."""
    out = " ".join(b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"])
    d.got.clear()
    return out


async def _hinted(analyst, moment, level: int = 1) -> Desk:  # noqa: F811
    d = Desk(analyst)
    await _talk_about(d, *moment, "it looked natural to me")
    while d.room.top.level < level:
        await d.press("hint")
    _heard(d)
    return d


async def test_yes_is_only_for_the_piece_that_does_it(analyst):  # noqa: F811
    """"It's the bishop, isn't it. It just takes my rook." It is the rook; the bishop never gets there."""
    d = await _hinted(analyst, ROOK_ON_H7, 2)
    await d.say("Oh. It's the bishop, isn't it. It just takes my rook on h7.")
    assert d.room.top.stage == "hint" and "bishop doesn't reach h7" in _heard(d)
    await d.say("It's the rook, isn't it. It just takes my rook on h7.")
    assert d.room.top.stage in ("retry", "split")


async def test_it_is_the_piece_that_was_named_last(analyst):  # noqa: F811
    """"The rook, yes. It was covering b8": the bishop was."""
    for seed in range(8):
        d = await _hinted(analyst, ROOK_ON_B8)
        d.room.rng.seed(seed)
        await d.say("his bishop takes my rook on b8")
        said = _heard(d)
        if "was covering b8" in said:
            before = said[: said.index("was covering b8")]
            assert "bishop" in before.lower(), said


async def test_she_does_not_ask_the_same_thing_three_times(analyst):  # noqa: F811
    """"My queen takes back." And who takes that? "Something does." Then it is time for the next hint, and not for the same question."""
    d = await _hinted(analyst, KNIGHT_ON_G4, 2)
    await d.say("then my queen takes back")
    assert "queen" in _heard(d) and d.room.top.level == 2
    await d.say("so my queen takes back, and then someone takes her?")
    assert d.room.top.level == 3 and "queen" in _heard(d)


async def test_a_wrong_guess_does_not_give_the_square_away(analyst):  # noqa: F811
    """The queen takes on e5 and hits king and rook. "Maybe the knight?" No, and nothing about e5."""
    d = await _hinted(analyst, PAWN_TO_G6, 2)
    await d.say("Sorry, I don't see it yet. Maybe the knight? I'm not sure though.")
    said = _heard(d)
    assert "e5" not in said and "knight" in said


async def test_right_kind_of_piece_on_the_wrong_square(analyst):  # noqa: F811
    """A knight takes her, only not from a7: there stands a pawn."""
    d = await _hinted(analyst, QUEEN_ON_B5)
    await d.say("Oh, the knight on a7, it just takes my queen on b5. Yeah, that's bad.")
    said = _heard(d)
    assert "It's the knight on d4. There's none on a7." in said
    assert "pawns can take" not in said and d.room.top.stage in ("retry", "split")


async def test_fine_is_not_fine_when_it_costs_a_piece(analyst):  # noqa: F811
    """"The pawn takes? But then I trade and it's fine, isn't it?" A bare yes would be a false one."""
    d = await _hinted(analyst, KNIGHT_ON_G6)
    await d.say("I mean, I guess him just taking with the pawn? But then I trade and it's fine, isn't it?")
    assert "a knight for two pawns" in _heard(d)


async def test_the_piece_that_holds_everything_is_no_pair(analyst):  # noqa: F811
    """The pawn on g2 holds the queen and the knight. "Maybe my pawn?" Yes, and not "one of the two"."""
    d = await _hinted(analyst, BUSY_PAWN, 2)
    await d.say("Hmm, maybe my pawn on g2? I'm probably just guessing blind here, haha.")
    said = _heard(d)
    assert "pawn on g2" in said and "two" not in said and said.rstrip().endswith("?")


async def test_what_falls_is_not_what_holds(analyst):  # noqa: F811
    d = await _hinted(analyst, BUSY_PAWN)
    await d.say("Honestly no idea, my knight's probably the busiest one just hopping around doing who knows what.")
    said = _heard(d)
    assert re.search(r"knight\b.*\?$", said) and "h3" not in said and "Which one" not in said


async def test_her_own_question_said_back_is_no_question(analyst):  # noqa: F811
    """"What would Tomasz play... I'd just grab the pawn, that's my level of strategy." Nobody has asked what strategy is."""
    d = await _hinted(analyst, BUSY_PAWN, 2)
    await d.say("maybe my pawn on g2?")
    asked = re.split(r"(?<=[.!])\s+", _heard(d))[-1]
    await d.say(f"{asked.rstrip('?')}... honestly I'd probably just grab the pawn and hope for the best, that's my level of strategy haha.")
    assert "tactics" not in _heard(d).lower()


# -- from the class after that ----------------------------------------------------------------------------------------------

PAWN_TO_B6 = ("1kr2b1r/pp1q4/3p4/P2PpN1p/1P3p2/3Q1P2/6PP/R4RK1 b - - 2 23", "b7b6")
PAWN_ON_F4 = ("r2qk1r1/ppp2p2/2npbn2/4p1B1/4PP2/3P4/PPP5/R2QKBR1 b Qq - 0 14", "e5f4")
ROOK_ON_E5 = ("r6k/p2R2pp/8/1p1P2b1/1p6/3n4/PP4PP/4R1K1 w - - 1 33", "e1e5")
BISHOP_ON_B4 = ("r1br2k1/pp3ppp/8/3qp1N1/1n6/8/PP1B1PPP/RN1Q1RK1 w - - 3 15", "d2b4")
QUEEN_ON_G6 = ("2k1qr2/ppp1nNp1/3p2r1/2nPp2Q/2P1P3/1PN5/P4PPP/R4RK1 w - - 1 17", "h5g6")


async def test_what_she_has_said_herself_is_no_part_they_have_found(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_TO_B6, 2)
    await d.say("Wait, b6 is my pawn. You're saying he's got something that just takes it? I don't see which piece that is.")
    said = _heard(d)
    assert re.match(r"(?:Yes|Just that|That's what I)", said) and "belongs to it" not in said and "part of it" not in said


async def test_who_is_ahead_when_the_taking_stops(analyst):  # noqa: F811
    """She asks for the end of it, and what stands on the board now is no answer to that."""
    for text, right in (("Am I ahead after the trades or not?", False), ("I'm just hoping I'm ahead somehow. Probably not, right?", True), ("me, I think", False), ("him", True)):
        d = await _hinted(analyst, PAWN_ON_F4, 1)
        d.room.top.asking = "If he starts taking, who is ahead when the taking stops?"
        await d.say(text)
        said = _heard(d)
        assert "better" not in said and "level" not in said, said
        assert bool(re.match(r"(?:Yes|Right|It's Tomasz|Not you)", said)) == right, (text, said)


async def test_whether_he_can_is_an_answer_and_no_question(analyst):  # noqa: F811
    d = Desk(analyst)
    await _talk_about(d, *ROOK_ON_H7, "it was free so i took it")
    m = d.room.top
    while m.stage != "retry":
        await d.move("c7h7")
    await d.move("h3h1")
    if m.stage == "why":
        await d.say("whether his rook can just come over")
        assert "Show me on the board" not in _heard(d)


async def test_the_pawn_she_has_just_told_them_about(analyst):  # noqa: F811
    """"There is no pawn on f6." No, it stood there in the game that she had just mentioned."""
    d = Desk(analyst)
    await _talk_about(d, *QUEEN_ON_G6, "i counted, and i had enough there")
    m = d.room.top
    while m.stage != "retry":
        await d.move("e7g6")
    await d.move("f7g5")
    if m.stage == "why":
        from luft.store.memory import Memory
        m.past = Memory("m1", "mistake", "Yesterday, against Ines, your queen took a pawn on f6, and Ines's queen was protecting it.", "yesterday", "Ines")
        await d.say("I looked at who was protecting the pawn on f6 from their side, not just how many of mine were attacking it.")
        assert "Ines" in _heard(d) and "no pawn" not in _heard(d) and m.stage == "why"


async def test_a_knight_he_brings_in_is_not_mine(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_ON_F4, 1)
    await d.say("I dunno, maybe he just pushes a pawn somewhere or brings a knight in? Honestly I'm not seeing it.")
    assert "Which" not in _heard(d) or "knights" not in _heard(d)


async def test_which_one_is_asked_only_once(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_ON_F4, 1)
    await d.say("maybe one of my knights?")
    assert re.search(r"[Ww]hich", _heard(d))
    await d.say("one of my knights, the one on the edge?")
    assert d.room.top.level == 2 and "knight on f6" in _heard(d)


async def test_which_piece_are_we_looking_at(analyst):  # noqa: F811
    d = await _hinted(analyst, ROOK_ON_E5, 2)
    await d.say("i dont follow which piece are we looking at")
    assert "rook on e5" in _heard(d) and d.room.top.stage == "hint" and d.room.top.level == 2


async def test_his_rook_on_d1_when_he_has_two(analyst):  # noqa: F811
    from luft.board import hearsay
    from luft.board.model import Names
    board = chess.Board(BISHOP_ON_B4[0])
    board.push_uci("d1h5")
    h = hearsay.weigh("i looked at his rook on d1 first", [board], Names(True, "Pekka", "he", "him", "his"))
    assert h.fact == "Pekka's rooks are on a8 and d8, not on d1."


async def test_a_pin_that_was_there_before_is_not_the_idea(analyst):  # noqa: F811
    """The rook on f8 has held the pawn on f6 all along. What this move does is hold the queen."""
    from luft.board.facts import line_facts
    from luft.board.judge import follow, judge
    from luft.board.model import Names
    from luft.board.motifs import find_idea

    board = chess.Board("5r2/p7/5P1p/8/1P6/2r5/1k1Q1KP1/8 b - - 6 52")
    v = await judge(analyst, board, chess.Move.from_uci("b2b3"))
    line = await follow(analyst, board, v.best[0])
    assert find_idea(board, line).targets == (chess.D2, chess.F2)
    assert "queen on d2 may not leave the line" in line_facts(board, line, Names(chess.BLACK))[0].text


async def test_a_pawn_that_has_become_a_queen_is_no_pawn(analyst):  # noqa: F811
    from luft.tutor import compose

    d = Desk(analyst)
    await _talk_about(d, "8/P4pk1/K7/8/8/Pr6/8/8 w - - 3 51", "a7a8q", "i wanted a new queen", once=True)
    assert d.room.top._character() == "ask_promotes" and not [t for t in compose.LINES["ask_promotes"] if "{square}" in t]


QUEEN_TO_H4 = ("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4PQ2/1B3N2/PPPP1PPP/RNB1K2R w KQ - 2 10", "f4h4")
NOTHING_FALLS = ("r2k1b1r/ppp1pppp/4b3/8/2P2B2/2N2N2/PP2KPPP/n4B1R w - - 0 12", "g2g3")


async def test_a_pawn_that_is_gone_takes_nothing(analyst):  # noqa: F811
    """"His pawn's gone, so I don't see what he's got. Maybe he just trades the bishop for it?" No yes to the pawn, and the bishop does not get there."""
    d = await _hinted(analyst, KNIGHT_ON_G6, 2)
    await d.say("I mean, his pawn's gone, so I don't see what he's got. Maybe he just trades the bishop for it?")
    said = _heard(d)
    assert "bishops can take on g6" in said and "awn" not in said, said
    d = await _hinted(analyst, KNIGHT_ON_G6, 2)
    await d.say("After the pawn goes, I don't really see what he's got that hits my knight. I figured maybe he just takes it with the bishop.")
    said = _heard(d)
    assert "bishops can take on g6" in said and "g2" not in said, said
    await d.say("oh, the other pawn. his h pawn takes my knight")
    assert d.room.top.stage in ("retry", "split")


async def test_what_does_she_mean(analyst):  # noqa: F811
    """"What do you mean no protector?" gets the word explained, and the question again."""
    d = await _hinted(analyst, QUEEN_TO_H4)
    level = d.room.top.level
    await d.say("What do you mean no protector? Everything back there looks fine to me. My pawns are all covered by each other.")
    said = _heard(d)
    assert said.startswith("A piece is protected when") and said.endswith("?") and d.room.top.level == level, said


async def test_the_piece_that_takes_in_the_end(analyst):  # noqa: F811
    """The knight begins with a check, and the bishop takes the queen after that. Who sees the bishop has seen a good part of it."""
    d = await _hinted(analyst, QUEEN_TO_H4, 2)
    await d.say("Well my pawns cover each other. Maybe you mean the bishop's got a clear shot at something? I'm not seeing it.")
    said = _heard(d)
    assert "bishop" in said and said.endswith("?") and d.room.top.stage == "hint" and d.room.top.level == 2, said
    await d.say("the bishop still, I don't see what else")
    assert d.room.top.level == 3
    await d.say("the knight takes on f3, and that's check")
    assert d.room.top.stage in ("retry", "split")


async def test_what_came_before_is_no_threat(analyst):  # noqa: F811
    """"They took on g5 so I just took back" tells how it came about. It is not the move she asks for."""
    d = Desk(analyst)
    await _talk_about(d, *BUSY_PAWN, "They took on g5 so I just took back, didn't really look at anything else.", once=True)
    said = _heard(d)
    assert "h3 protects" not in said and "g5" not in said.split("?")[-2], said


async def test_my_own_knight_guards_it(analyst):  # noqa: F811
    """"Oh, the knight covers it? So I'm fine to leave it there then?" is about their own knight. "Not with a knight" answers nothing."""
    d = await _hinted(analyst, BUSY_PAWN)
    await d.say("Oh, the knight covers it? I honestly just assumed it was hanging. So I'm fine to leave it there then?")
    said = _heard(d).lower()
    assert "a knight" not in said, said


async def test_there_is_no_such_knight(analyst):  # noqa: F811
    """"Which of your pieces could be placed better?" "Maybe the knight on c2." There is none; a yes to it would be a lie."""
    d = await _hinted(analyst, NOTHING_FALLS, 2)
    top = d.room.top
    assert top.missed and top.view().board.fen() == NOTHING_FALLS[0]  # it is about a better move of their own, so it is their turn
    await d.say("Oh! Maybe the knight on c2. It go to the middle, there it look better.")
    assert "There's no knight on c2." in _heard(d) and top.stage == "hint"
    best = top.v.best[0].moves[0]
    await d.move(best.uci())
    assert top.solved


async def test_the_line_to_the_rook_had_been_closed(analyst):  # noqa: F811
    """The queen takes on e5 with check and hits the rook in the corner. The pawn on g7 had stood in between."""
    d = await _hinted(analyst, PAWN_TO_G6, 3)
    how = d.room.top._fact("cause")
    assert how.data["cause"] == "opened_to" and all("rook" in w for w in how.data["ways"]), how


async def test_she_does_not_offer_to_show_what_she_would_like_to_show():
    from luft.tutor import compose

    for count in ("I would like to show you one moment.", "We should look at one moment.", "There is one moment to talk about.", "I would like to go back to one moment."):
        asks = compose.shall_we(count, "it")
        assert len(asks) >= 5 and not any(w in count and w in q for q in asks for w in ("show", "look", "talk", "back")), count


async def test_asked_again_after_they_have_answered(analyst):  # noqa: F811
    """They answer and ask in the same breath what the question was. She does not ask it a second time."""
    d = Desk(analyst)
    await _talk_about(d, *PAWN_TO_G6, "I wanted to chase the queen away, I didn't look what she could take. Sorry, what was the question again?", once=True)
    said = _heard(d)
    assert "What was the idea" not in said and said.rstrip().endswith("?"), said


async def test_the_right_move_in_the_talk_after_the_game(analyst):  # noqa: F811
    """They have said what the move does, and then it is the very one. A bare "Yes." is too little for that, and saying it all again is too much."""
    from luft.tutor import compose, spoken

    d = await _hinted(analyst, PAWN_TO_G6, 3)
    top = d.room.top
    await d.say("her queen takes on e5, that's check, and my rook on h8 hangs as well")
    while top.stage in ("split", "why"):
        await d.say("I never saw it")
    assert top.stage == "retry", top.stage
    _heard(d)
    await d.move(top.v.best[0].moves[0].uci())
    assert top.solved and _heard(d).strip() not in {spoken.spoken(x) for x in compose.LINES["found"]}


async def test_what_they_were_busy_with_is_not_what_gets_hit(analyst):  # noqa: F811
    """The queen forks king and rook. "I was so busy with her queen, I didn't see the check" names the king; the rook is still to be found."""
    d = await _hinted(analyst, PAWN_TO_G6, 3)
    top = d.room.top
    await d.say("she takes on e5 with check, I was only looking at my rook on h8 and at the queen")
    said = _heard(d)
    assert top.stage in ("hint", "retry", "split") and "rook, too" not in said and "both" not in said.split(".")[0], said


async def test_what_became_of_the_blow(analyst):  # noqa: F811
    """After the better move she says what has become of the opponent's answer, and all of it has to be true, also when the engine's line ends with that very move."""
    import random

    from luft.board.model import Line, Names
    from luft.tutor.blow import answered

    who = Names(chess.BLACK, "Kwame", "he", "him", "his")
    was = chess.Board(PAWN_TO_G6[0])
    was.push_uci("g7g6")
    blow = chess.Move.from_uci("h5e5")
    now = chess.Board(PAWN_TO_G6[0])
    now.push_uci("b8c6")

    class Cut:
        """An engine whose lines stop after one move."""

        async def lines(self, board, n, nodes=None, only=()):
            return tuple(Line(x.moves[:1], x.cp, x.mate) for x in await analyst.lines(board, n, nodes, only=only))

    for engine in (analyst, Cut()):
        seen = set()
        for seed in range(12):
            fact = await answered(engine, random.Random(seed), who, was, blow, now, 0, (chess.E8, chess.H8))
            assert fact.data["legal"] and "knight takes" in fact.text and "queen" in fact.text, fact.text
            seen.add(fact.text)
        assert len(seen) == 3


KNIGHT_TAKES_G6 = ("b6r/p2kbB1p/1p1p1npB/4p3/7N/3P4/PP3PPP/2R3K1 w - - 0 17", "h4g6")
QUEEN_TO_B3 = ("r1bqkb1r/pppp1p1p/2n2np1/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 2 5", "f3b3")
KNIGHT_TO_F3 = ("r4rk1/pq3pp1/1p5p/2p1Q3/3n4/3P3B/PPP2P1P/2KR3R b - - 0 17", "d4f3")
BISHOP_TO_G4 = ("rnbqkb1r/ppp2ppp/3p1n2/3Pp1B1/4P3/8/PPP2PPP/RN1QKBNR b KQkq - 2 4", "c8g4")
QUEEN_TO_A2 = ("r5k1/p1p2ppp/1p6/2p5/2q2B2/5Q2/PP4PP/4R1K1 b - - 1 18", "c4a2")
QUEEN_TO_E2 = ("r1b2rk1/p4pbp/5np1/2QNq1B1/8/8/PPP1BPPP/3R1RK1 b - - 1 16", "e5e2")
ROOK_TO_E5 = ("r6k/p2R2pp/8/1p1P2b1/1p6/3n4/PP4PP/4R1K1 w - - 1 33", "e1e5")
PAWN_TAKES_F4 = ("r2qk1r1/ppp2p2/2npbn2/4p1B1/4PP2/3P4/PPP5/R2QKBR1 b Qq - 0 14", "e5f4")
KNIGHT_TAKES_D5 = ("r1bqkb1r/pp3ppp/2n2n2/3Pp3/2B5/5N2/PP3PPP/RNBQK2R b KQkq - 0 8", "f6d5")
BISHOP_TAKES_C5 = ("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9", "e3c5")


async def test_an_even_trade_is_no_piece_won(analyst):  # noqa: F811
    """"The bishop takes on f6, my pawn takes back, and that means I just win a piece?" Anything but a plain yes."""
    for seed in range(4):
        d = await _hinted(analyst, BISHOP_TO_G4, 3)
        d.room.rng.seed(seed)
        await d.say("Right, so if the bishop takes on f6, my pawn takes back... and I guess that means I just win a piece?")
        said = _heard(d)
        assert "queen takes your bishop on g4" in said and re.search(r"n't (?:win|yours|a gain)|not a gain|isn't", said), said


async def test_it_is_not_my_queen_that_gives_mate(analyst):  # noqa: F811
    """"My queen. If she goes to a8 that's just mate." The move is right, and it is the other side's queen."""
    d = await _hinted(analyst, QUEEN_TO_A2)
    await d.say("Oh, my queen, right on the a-file. If she goes to a8 that's just mate, isn't it?")
    assert "Tomasz's queen" in _heard(d) and d.room.top.stage in ("retry", "split")


async def test_who_takes_the_knight_is_answered_by_the_bishop(analyst):  # noqa: F811
    """She has named the knight in her question. "Her bishop" is the whole answer then, and "where does it go?" would be deaf."""
    d = Desk(analyst)
    await _talk_about(d, *QUEEN_TO_E2, "I kind of forgot it was still guarding my knight on f6.", once=True)
    assert "knight" in _heard(d) and d.room.top.stage == "hint"
    await d.say("Um, maybe his bishop? Sorry, I keep second-guessing myself.")
    assert d.room.top.stage in ("retry", "split"), _heard(d)


async def test_that_i_stopped_says_nothing_about_his_last_move(analyst):  # noqa: F811
    d = Desk(analyst)
    await _talk_about(d, *ROOK_TO_E5, "i saw bishop f6 then stopped", once=True)
    top = d.room.top
    top.probed, top.about, top.stage = True, "ignored_last_move", "probe"
    _heard(d)
    await d.say("it looked good for me so i stopped")
    said = _heard(d)
    assert "went past you" not in said and "did not come up" not in said and "own plan" not in said, said


async def test_what_i_took_is_no_guess(analyst):  # noqa: F811
    """"It's my pawn, it was sitting there, so yeah" tells why they took. "The pawn isn't it" answers a guess that nobody has made."""
    d = Desk(analyst)
    await _talk_about(d, *PAWN_TAKES_F4, "Oh, Tomasz took on f4 so I just took back right away, didn't even really look at anything else. I mean, it's my pawn, it was sitting there, so... yeah.", once=True)
    said = _heard(d)
    assert "pawn isn't" not in said and "not the pawn" not in said.lower(), said


async def test_the_one_i_just_moved(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TAKES_D5)
    await d.say("The one I just moved, I'd think.")
    said = _heard(d)
    assert "which one" not in said.lower() and "You have more than one" not in said and re.search(r"\b(?:yes|right|that|true|it is)\b", said, re.I), said


async def test_it_does_reach(analyst):  # noqa: F811
    """They have the right piece in their hand and put it down again: "it doesn't seem to reach"."""
    d = await _hinted(analyst, PAWN_TAKES_F4, 2)
    await d.say("Nothing's jumping out. I keep thinking his bishop's the only one who cares about that area, and it doesn't seem to reach.")
    said = _heard(d)
    assert "bishop" in said and "None of" not in said and d.room.top.stage == "hint" and d.room.top.level == 2, said
    await d.say("oh the bishop takes f6")
    assert d.room.top.stage in ("retry", "split")


async def test_the_queen_on_h5_gives_check(analyst):  # noqa: F811
    """She is not there yet. "The queen on h5 checks his king" is the better move all the same."""
    d = await _hinted(analyst, BISHOP_TAKES_C5, 2)
    top = d.room.top
    assert top.missed
    await d.say("Oh, the queen on h5 checks his king, yeah, that's a line.")
    assert top.solved or top.stage in ("retry", "why"), _heard(d)


QUEEN_TO_E3 = ("rn2k1nr/ppp2p2/3p2q1/2b1p1Bp/2B1P1b1/2NP1Q1N/PPP2PPP/R3K2R w KQkq - 3 10", "f3e3")
QUEEN_TO_H4 = ("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4PQ2/1B3N2/PPPP1PPP/RNB1K2R w KQ - 2 10", "f4h4")
KNIGHT_TO_G5 = ("r1bqk2r/pp3ppp/2nbpn2/1Np5/3pP3/1B1P1N2/PPP2PPP/R1BQK2R w KQkq - 2 8", "f3g5")
KNIGHT_TAKES_B4 = ("r1b1k2r/2q2ppp/n3p3/8/PNQPn3/1B2P3/1P3PPP/R3K1NR b KQkq - 0 18", "a6b4")
ROOK_TO_E1 = ("r2k3r/p1pp3p/bp6/2b2p1P/2q3p1/3N2B1/1P2RPP1/3Q1RK1 w - - 1 25", "f1e1")


async def test_the_other_bishop_gets_no_credit(analyst):  # noqa: F811
    """"The bishop on g4 comes to e3." A bishop does, and it is the one on c5."""
    d = await _hinted(analyst, QUEEN_TO_E3, 2)
    await d.say("Ah, the bishop on g4 comes to e3 and takes my queen. Same square I put her on.")
    said = _heard(d)
    assert d.room.top.stage in ("retry", "split") and "It's the one on c5, though. The one on g4 doesn't reach e3." in said, said


async def test_a_correction_is_no_denial(analyst):  # noqa: F811
    d = await _hinted(analyst, QUEEN_TO_E3, 2)
    await d.say("He is protected, but by the queen? No... the bishop takes e3.")
    assert d.room.top.stage in ("retry", "split"), _heard(d)
    d = await _hinted(analyst, QUEEN_TO_E3, 2)
    await d.say("The bishop takes e3. No wait, it can't do that.")
    assert d.room.top.stage == "hint", _heard(d)


async def test_her_question_repeated_is_cut_and_an_answer_is_not(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TO_G5)
    top = d.room.top
    top.room.store.said("maren", "hint1", "Ines has a check that hits something else as well. After which move of Ines's would you have to save two things at once?", "moment", None) if hasattr(top.room.store, "said") else None
    top.room.store.recent = lambda n=1: ["Ines has a check that hits something else as well. After which move of Ines's would you have to save two things at once?"][:n]
    assert top._after_the_echo("Queen a5, that's check... and it hits the knight too, doesn't it.").startswith("Queen a5")
    assert top._after_the_echo("Two things at once after which move... her queen to a5.") == "her queen to a5."


async def test_who_had_not_looked_is_not_praised_for_it(analyst):  # noqa: F811
    for words_ in ("It looked ok. I saw the knight and then I stopped there because it seemed fine for me.", "Didn't look at much before, was still thinking about what I lost."):
        d = await _hinted(analyst, KNIGHT_TO_G5, 1)
        await d.say("queen to a5, check, and my knight on b5 falls")
        await d.move("b5d6")
        if d.room.top.stage != "why":
            continue
        _heard(d)
        await d.say(words_)
        said = _heard(d)
        assert re.search(r"luck|did not know|didn't know|could not know|couldn't know|may not, if nobody looks", said) and "need me" not in said and "have said" not in said, said


async def test_the_piece_that_holds_it_will_be_gone(analyst):  # noqa: F811
    """The queen on h4 has a protector now, and none when it matters: taking back is about the capture that comes second."""
    d = await _hinted(analyst, QUEEN_TO_H4, 2)
    await d.say("my knight can take back")
    said = _heard(d)
    assert d.room.top.stage == "hint" and re.search(r"as things stand|as long as|at the moment", said, re.I), said
    d = await _hinted(analyst, QUEEN_TO_H4, 2)
    await d.say("my bishop just takes back")
    said = _heard(d)
    assert "h4" in said and "takes your knight" not in said, said


async def test_not_all_of_them_are(analyst):  # noqa: F811
    d = await _hinted(analyst, QUEEN_TO_H4, 1)
    await d.say("I mean, my pieces are all defended, aren't they?")
    assert "Not all of them are." in _heard(d)


async def test_is_it_bad_for_me(analyst):  # noqa: F811
    d = await _hinted(analyst, ROOK_TO_E1, 1)
    await d.say("I can't really see it from here. Is it bad for me? Like am I just down a piece at the end of it?")
    said = _heard(d)
    assert re.match(r"Yes|It's not good for you|It costs you something, yes", said), said


async def test_one_of_my_pawns(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TAKES_B4, 1)
    await d.say("I honestly don't see it. My knight's the one doing the taking, so... is he just grabbing one of my pawns instead?")
    said = _heard(d)
    assert "pawn" in said.split(".")[0] and "knight" not in said.split(".")[0], said


async def test_the_king_does_not_have_to_move(analyst):  # noqa: F811
    d = await _hinted(analyst, QUEEN_ON_B5, 1)
    await d.say("Honestly, I don't see it. My guess would be he just moves the king out of the check.")
    said = _heard(d)
    assert re.search(r"king (?:can stay|doesn't have to move|stays where)|better than a king move", said), said


async def test_along_the_diagonal(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_ON_G6, 2)
    await d.say("You mean like along the diagonal? I'm looking at that and it still seems covered to me.")
    said = _heard(d)
    assert re.match(r"It doesn't come from far away|No long line this time", said), said
    d = await _hinted(analyst, QUEEN_TO_H4, 2)
    await d.say("you mean along the diagonal?")
    assert d.room.top.stage == "hint"


async def test_a_guess_is_answered_before_the_simpler_position(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_TO_G6, 1)
    await d.say("Um, maybe a knight? Could you show me an easier one?")
    said = _heard(d)
    assert d.room.top.stage != "simple" or "knight" in said.lower(), said


async def test_after_a_remark_her_verdict_names_the_move(analyst):  # noqa: F811
    from luft.tutor import compose

    for pool in (compose.COST, compose.MISSED, compose.UNEASY, compose.UNUSED, compose.FATAL):
        after = compose.verdict(pool, "remark", "Ines")
        assert len(after) >= 2 and not [t for t in after if re.search(r"\b(?:that|the) move\b|, though|\bthat one\b", t, re.I)], after
        assert not [t for t in compose.verdict(pool, "", "Ines") if ", though" in t]
        assert compose.verdict(pool, "credit", "Ines") == compose.filled(pool, foe="Ines")


async def _after_the_game(analyst, moment, words: str) -> Desk:  # noqa: F811
    """A quiet move, looked at in the talk after the game: there was something better."""
    d = Desk(analyst)
    await _talk_about(d, *moment, words)
    for _ in range(4):
        if d.room.top.name != "moment" or d.room.top.missed and d.room.top.level == 2:
            break
        await d.press("hint")
    _heard(d)
    return d


async def test_the_right_move_for_a_reason_that_is_not_there(analyst):  # noqa: F811
    """The move is right, and the knight they fear left the board long ago. Both have to be said."""
    d = await _after_the_game(analyst, ("4r1k1/pp4pp/8/2p1P3/8/8/P5PP/2K1R3 w - - 0 22", "e1e4"), "nothing seemed to be happening, so I just moved it")
    assert d.room.top.missed
    await d.say("If it goes e6, their knight can jump into that square, right? The f5 one.")
    assert "has no knight any more" in _heard(d)


async def test_a_pawn_that_does_not_reach_my_knight(analyst):  # noqa: F811
    d = await _after_the_game(analyst, ("rnbqkbnr/ppp1pppp/8/3p4/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", "g8f6"), "I was putting it there to threaten their e4 pawn")
    assert d.room.top.missed
    await d.say("Oh, so the e4 pawn just takes it. The pawn takes my knight on f6.")
    assert "pawns can take on f6" in _heard(d)


async def test_a_wrong_name_at_the_end_does_not_cost_them_the_lesson(analyst):  # noqa: F811
    d = Desk(analyst)
    await _talk_about(d, "r1br2k1/pp3ppp/8/3qp1N1/1n6/8/PP1B1PPP/RN1Q1RK1 w - - 3 15", "d2b4", "they took on b4 so i just took back without thinking, it was automatic")
    top = d.room.top
    for _ in range(3):
        await d.press("hint")
    await d.press("show")
    top.diagnosis.add("first_idea_only", 6, "for the test")
    top.diagnosis.thought = True
    assert top.stage == "retry" and top.diagnosis.clear, top.stage
    _heard(d)
    await d.move("d1h5")
    if top.stage != "why":  # she does not ask every time how they found it
        return
    _heard(d)
    await d.say("i looked at his queen on d8 first")
    said = _heard(d)
    assert "rook, not a queen" in said and len(said.split()) > 14, said


async def test_a_piece_that_is_gone_may_have_been_in_the_old_game(analyst):  # noqa: F811
    """She has just told them about the queen they lost to Rosa. "What my queen protects" is about that game: there is none on the board."""
    fen = "rnb1kb1r/ppp1pppp/5n2/8/8/2N5/PPPP1PPP/R1B1KBNR b KQkq - 0 5"
    d = await _hinted(analyst, (fen, "f6g4"), 0)
    top = d.room.top
    top.new, top.solved, top.stage = chess.Move.from_uci("e7e5"), True, "why"
    top.past = Memory("m1", "mistake", "On Tuesday against Rosa, your queen on d4 was taken.", "on Tuesday", "Rosa", (1,))
    await d.say("I looked at what my queen protects.")
    assert d.acts[-1] == "why_here", d.last


async def test_the_right_answer_with_a_question_mark_is_no_question(analyst):  # noqa: F811
    """"The bishop can just take my knight on g4, can't it?" "Have a look: which of her pieces can reach it?" They had looked."""
    for text in ("The bishop can just take my knight on g4, can't it?", "Can the bishop take my knight on g4?", "Isn't it that the bishop takes my knight on g4?"):
        d = await _hinted(analyst, ("r1bqk2r/1pp1nppp/1p1p1n2/1P2N3/4P3/2PP4/P4PPP/RN1QKB1R w KQkq - 0 10", "e5g4"), 2)
        await d.say(text)
        assert d.room.top.stage in ("retry", "split"), (text, d.last)


async def test_a_guess_at_the_piece_in_trouble_gets_a_yes_or_a_no(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r2qk1r1/ppp2p2/2npbn2/4p1B1/4PP2/3P4/PPP5/R2QKBR1 b Qq - 0 14", "e5f4"), 2)
    d.room.top.asking = "If your knight on f6 is taken, what could you take back with?"
    await d.say("Honestly I'm staring and I don't see it. Is it my knight that's in trouble now?")
    first = next(b["text"] for m in d.got if m["t"] == "tutor" for b in m["beats"])
    assert first in {spoken(t.lstrip("~")) for t in compose.lines("so_it_is")}, first
    d = await _hinted(analyst, ("r2qk1r1/ppp2p2/2n1bB2/4p3/5p2/3P4/PPP5/R2QKBR1 b Qq - 0 16", "d8f6"), 1)
    await d.say("I don't see it. Maybe you mean my bishop is weak? I was only ready for the queen to h5.")
    said = _heard(d)
    assert "your bishop on e6" in said and "h5" not in said, said


async def test_my_rook_is_fine_and_it_is_not(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r6k/p2R2pp/8/1p1P2b1/1p6/3n4/PP4PP/4R1K1 w - - 1 33", "e1e5"), 2)
    await d.say("my rook on e5 is fine isnt it")
    said = _heard(d)
    assert any(said.startswith(spoken(t)) for t in compose.lines("not_safe")), said


async def test_the_knight_that_just_went_there(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r1bqkbnr/2p1pppp/p1p5/4P3/3p4/5N2/PPPP1PPP/RNBQK2R w KQkq - 0 6", "f3d4"), 1)
    await d.say("Honestly, I'm not seeing it. My guess is my knight that just went pawn-hunting is out there all alone?")
    said = _heard(d)
    assert "Which one" not in said and "knight" in said, said


async def test_some_pawn_in_passing_is_no_answer(analyst):  # noqa: F811
    d = await _hinted(analyst, ("rnbqkbnr/pppp1ppp/8/4p2Q/4P3/8/PPPP1PPP/RNB1KBNR b KQkq - 1 2", "g7g6"), 1)
    await d.say("I'm not seeing it. I thought that was what the pawn was for.")
    assert "pawn on e5" not in _heard(d)


async def test_what_the_other_side_plays_is_never_their_own_move(analyst):  # noqa: F811
    """"That is what Kwame plays" about a move of the student's: the nods for a move of theirs must not say that."""
    assert not any("{foe}" in t for t in (*compose.LINES["found"], *compose.LINES["found_asked"], *compose.LINES["found_move"], *compose.LINES["found_yours"]))
    assert all("{foe}" in t for t in compose.LINES["found_foe"])


async def test_one_move_is_answered_once(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r2qk1r1/ppp2p2/2n1bB2/4p3/5p2/3P4/PPP5/R2QKBR1 b Qq - 0 16", "d8f6"), 1)
    await d.say("the queen goes to h5")
    assert d.acts[-1] == "not_that", d.last
    await d.say("I still think it's the queen to h5")
    assert d.acts[-1] != "not_that", d.last


async def test_the_question_does_not_say_the_sentence_before_it_again():
    from luft.scenes.moment import _twice
    assert _twice("Which of your pieces is protected, but perhaps not well enough?", "One of your pieces is not protected well enough.")
    assert not _twice("Which of Kwame's pieces can take something with its next move?", "One of your pieces is not protected well enough, Kwame.")


QUEEN_TO_F5 = ("rnbq1rk1/ppppbppp/5n2/4Q3/2B1P3/8/PPPP1PPP/RNB1K1NR w KQ - 3 5", "e5f5")


async def test_which_of_your_pieces_means_a_piece_of_yours(analyst):  # noqa: F811
    """"Which of your pieces is looking after it?" "The bishop, maybe?" "The bishop takes in the end, yes." That was the other side's bishop."""
    d = await _hinted(analyst, BUSY_PAWN, 2)
    d.room.top.asking = "So which of your pieces is looking after it?"
    await d.say("The bishop maybe? That's my best guess, though with me guessing it's probably the wrong one.")
    said = _heard(d)
    assert any(said.startswith(spoken(t)) for t in compose.lines("no_guard", piece="bishop", square="h3")), said
    assert "?" in said


async def test_a_piece_named_by_its_job(analyst):  # noqa: F811
    """"Maybe the queen just takes the piece that's protecting my knight?" That is the answer, in better words than most."""
    from luft.tutor import answers
    d = await _hinted(analyst, BUSY_PAWN, 2)
    v = d.room.top.v
    for text in ("Maybe the queen just takes the piece that's protecting my knight?", "He takes the defender of my knight.", "his queen takes away the one that guards the knight on h3", "she gets rid of the protector"):
        assert answers.takes_the_guard(v, text), text
    for text in ("I took the piece that was protecting his knight.", "My queen is the piece that's protecting my knight.", "He can't take the piece that protects my knight.", "He takes the piece that's protecting my rook on a1."):
        assert not answers.takes_the_guard(v, text), text
    await d.say("Nope, still not seeing it. Maybe the queen just takes the piece that's protecting my knight? That feels like my usual level of guesswork.")
    assert d.room.top.stage in ("retry", "split"), d.last


async def test_the_other_piece_that_can_take_is_right_too(analyst):  # noqa: F811
    """"Maybe her knight? No, that doesn't feel right either." The knight takes there as well, and it was the first thought."""
    d = await _hinted(analyst, KNIGHT_ON_G4, 2)
    d.room.top.asking = "What does your knight on g4 have to be afraid of?"
    await d.say("Uh, maybe her knight? It keeps hopping around. Wait, no, that doesn't feel right either. I really can't see what's supposed to be hitting it.")
    said = _heard(d)
    assert d.room.top.stage in ("retry", "split") and "knight takes your knight on g4" in said, said
    assert any(spoken(t) in said for t in compose.lines("first_thought")), said


async def test_two_guesses_get_one_answer_for_both(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_TO_G6, 2)
    d.room.top.asking = "What kind of piece could attack your king and your rook on h8 with one move?"
    await d.say("Sorry, I'm not seeing it... a knight maybe? Or is it the bishop coming in somewhere?")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("not_those", piece="knight", other="bishop")), said


async def test_maybe_my_rook_is_heard_when_the_move_is_theirs(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r4rk1/pq3pp1/1p5p/2p1Q3/3n4/3P3B/PPP2P1P/2KR3R b - - 0 17", "d4f3"), 2)
    assert d.room.top.missed
    await d.say("I'm not seeing it, honestly. Along the e-file... maybe my rook could get in there somehow?")
    assert d.acts[-1] == "half", d.last
    assert "rook" in _heard(d) or d.room.top.level == 2


async def test_a_pawn_that_is_not_there_yet(analyst):  # noqa: F811
    """"The pawn on d5!" It is still on d7, and that is where it goes: right, and not quite."""
    d = await _hinted(analyst, QUEEN_TO_F5, 2)
    await d.say("Oh, the pawn on d5! Yeah, that's the one that's blocking the other stuff from getting at my queen on f5.")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("not_there_yet", square="d5")) and "opens the line" in said, said


async def test_just_show_me_is_heard(analyst):  # noqa: F811
    """One more question is fair. Not a word about what they have asked for is not."""
    d = await _hinted(analyst, KNIGHT_ON_G6, 1)
    await d.say("just show me")
    said = _heard(d)
    assert d.room.top.level == 2 and any(spoken(t) in said for t in compose.lines("show_soon")), said
    await d.say("just show me")
    assert "pawn takes your knight on g6" in _heard(d)


async def test_the_king_is_shut_in_and_she_says_so_once(analyst):  # noqa: F811
    d = await _hinted(analyst, ("B7/p2k4/1p1p1b2/4p3/8/1P1P4/r4PPP/2R3K1 w - - 0 24", "c1c6"), 2)
    await d.say("Oh. Rook to a1 is check.")
    said = _heard(d)
    assert "mate" in said and "own pieces" not in said, said


async def test_the_danger_was_real(analyst):  # noqa: F811
    """She was afraid of the knight on h5, and it did attack the queen. "The threat was not the real one" would be false."""
    from luft.board.credit import saw_right
    from luft.board.hints import usable
    from luft.tutor.diagnosis import ERRORS
    real = await _hinted(analyst, ("r1bq1rk1/ppp1bpp1/3p3p/4n2n/4PQ2/1B3N2/PPPP1PPP/RNB1K2R w KQ - 2 10", "f4h4"), 1)
    not_real = await _hinted(analyst, ("r1bqkb1r/pppp1ppp/2n2n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w KQkq - 1 4", "g1f3"), 1)
    assert saw_right(real.room.top.v) and not saw_right(not_real.room.top.v)
    says = " ".join(usable(tuple(ERRORS["answered_wrong_threat"]["about_you"]), {"real", "queen"}))
    assert "wrong" not in says and "not the real" not in says and "not the thing" not in says
    real.room.top.diagnosis.add("answered_wrong_threat", 9, "scared of the knight")
    for _ in range(12):
        assert not re.search("wrong|not the real|not the thing|not the worst", real.room.top._how().text)


async def test_the_right_piece_on_the_wrong_square(analyst):  # noqa: F811
    """"The bishop on d7 could just take my knight, couldn't it?" It could, from c8. She asked them to look again, twice."""
    for text in ("oh, the bishop on d7 could just take my knight on g4, couldn't it?", "yeah so her bishop on d7 can just take my knight on g4 huh"):
        d = await _hinted(analyst, KNIGHT_ON_G4, 2)
        await d.say(text)
        said = _heard(d)
        assert d.room.top.stage in ("retry", "split") and "c8" in said and "d7" in said, said


B6_AND_THEN = ("1kr2b1r/pp1q4/3p4/P2PpN1p/1P3p2/3Q1P2/6PP/R4RK1 b - - 2 23", "b7b6")


async def test_the_move_they_were_hoping_for_is_no_answer(analyst):  # noqa: F811
    """"He plays the pawn move I'm expecting, I answer it, done." "Yes, that is the move." It was not."""
    d = await _hinted(analyst, B6_AND_THEN, 2)
    await d.say("He plays the pawn move I'm expecting, I answer it, done.")
    assert d.room.top.stage == "hint", d.last


async def test_dealing_with_a_pawn_is_not_taking_with_it(analyst):  # noqa: F811
    from luft.tutor import answers
    d = await _hinted(analyst, B6_AND_THEN, 1)
    got = answers.parts(d.room.top.v, "Well, he has to deal with the pawn somehow.")
    assert not got.striker and not got.targets


async def test_enough_questions(analyst):  # noqa: F811
    """"Why are we going in circles?" Then nobody asks another question."""
    d = await _hinted(analyst, B6_AND_THEN, 2)
    await d.say("What does this have to do with anything? Why are we going in circles?")
    said = _heard(d)
    assert "takes your pawn on b6" in said and "?" not in said, said
    d = await _hinted(analyst, B6_AND_THEN, 1)
    await d.say("Stop asking questions and get to the point")
    said = _heard(d)
    assert "takes your pawn on b6" in said and "?" not in said, said  # who has had enough is not asked one more


async def test_why_does_that_matter_gets_a_reason_from_the_board(analyst):  # noqa: F811
    d = await _hinted(analyst, B6_AND_THEN, 2)
    await d.say("Why does it matter what he takes with?")
    said = _heard(d)
    assert any(said.startswith(spoken(t)) for t in compose.lines("why_ask_hint")) and said.endswith("?"), said


async def test_a_pawn_that_is_not_in_the_way(analyst):  # noqa: F811
    """"What stands in the way of your pawn on e5?" "e6 is just sitting there, blocking it." "That is the move." Nothing stands on e6."""
    d = await _hinted(analyst, ("4r1k1/pp4pp/8/2p1P3/8/8/P5PP/2K1R3 w - - 0 22", "e1e4"), 2)
    assert d.room.top.missed
    d.room.top.asking = "What stands in the way of your pawn on e5?"
    await d.say("Oh. My pawn. e6 is just sitting there, blocking it. Tomasz's pawn.")
    said = _heard(d)
    assert d.room.top.stage == "hint" and "nothing on e6" in said.lower(), said


async def test_a_right_move_and_a_king_that_cannot_go_there(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r1bqk2r/ppp3pp/3p1p1n/2b1p3/2B1P3/2PPBQ2/PP3PPP/RN3RK1 w kq - 2 9", "e3c5"), 2)
    assert d.room.top.missed
    await d.say("Oh, queen to h5, that's check. But then his king can just go to g8, right?")
    assert "king can't reach g8" in _heard(d)


async def test_on_the_diagonal_and_next_to_it(analyst):  # noqa: F811
    """The bishop on g5 stands right next to f6. "Is it something on the diagonal?" "No long line this time." It is on the diagonal."""
    d = await _hinted(analyst, ("r2qk1r1/ppp2p2/2npbn2/4p1B1/4PP2/3P4/PPP5/R2QKBR1 b Qq - 0 14", "e5f4"), 2)
    await d.say("I'm just getting more confused. Is it something sneaky on the diagonal, or am I way off?")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("that_line_near", line="diagonal")), said


async def test_the_rook_or_maybe_the_knight(analyst):  # noqa: F811
    d = await _hinted(analyst, ("4r1k1/pp4pp/8/2p1P3/8/8/P5PP/2K1R3 w - - 0 22", "e1e4"), 1)
    await d.say("I don't see it. The rook? Or the knight maybe, since it can hop around.")
    said = _heard(d)
    assert "rook" in said and "no knight on the board" in said and said.endswith("?"), said


async def test_what_she_said_to_another_piece_is_the_same_sentence():
    """"Sit on Rosa's side for a moment. What do you take the pawn on c7 with?" came back with a queen on c4 three talks later."""
    import random

    from luft.tutor.compose import pick
    said = ['Sit on Rosa\'s side for a moment. What do you take the pawn on c7 with?', 'Do you remember Tomasz, on Friday? "I was scared of that knight", you said. And now knight to g4.']
    for seed in range(20):
        rng = random.Random(seed)
        assert pick(("Sit on Pekka's side for a moment. What do you take the queen on c4 with?", "Your queen on c4 can be taken. By what?"), said, rng).startswith("Your queen")
        assert pick(('Do you remember Ines, last week? "I had enough guys there", you said. And now queen takes g6.', 'Queen takes g6 came from the same place as a move against Ines, last week.'), said, rng).startswith("Queen")


async def test_why_not_a_move_that_leaves_the_same_blow_open(analyst):  # noqa: F811
    """After "bishop takes f6" they ask for another move that does nothing about it: she names the same blow, and no new long line."""
    d = await _hinted(analyst, ("r2qk1r1/ppp2p2/2npbn2/4p1B1/4PP2/3P4/PPP5/R2QKBR1 b Qq - 0 14", "e5f4"), 2)
    await d.say("the bishop takes it")
    await d.say("why not pawn to a6?")
    said = _heard(d)
    assert "still takes your knight on f6" in said, said


async def test_the_knight_that_is_all_alone_gets_an_answer(analyst):  # noqa: F811
    from luft.tutor import answers
    assert answers.guesses("Hmm, I'm not sure I follow. I guess the knight's kind of on its own over there? Not really seeing it.") == ["I guess the knight's kind of on its own over there?"]
    assert not answers.guesses("The knight was on its own there, that is why I moved it away.")


async def test_the_model_cannot_say_yes_on_its_own(analyst):  # noqa: F811
    """"Maybe he just pushes something?" "Yes, that is the move." The model had called it the same as "the rook takes h7"."""
    from luft.tutor import answers

    class Agrees:
        async def json(self, *_, **__):
            return {"their_answer": "pushes something", "match": "same"}

    d = await _hinted(analyst, ROOK_ON_H7, 1)
    top = d.room.top
    for text, verdict in (("I mean, it looked free... maybe he just does something? I really don't see it.", "none"), ("Hm, I'd say something horrible happens to my rook.", "found")):
        heard = await d.room.hear(text, top._context(), top.after, top.v.board)
        assert (await answers.assess(Agrees(), top.v, heard, top._truth(), names=top.who)).verdict == verdict, text


async def test_what_he_takes_is_never_his_own(analyst):  # noqa: F811
    """"Maybe she grabs the pawn in the middle?" "Rosa's pawn, yes." It was the student's pawn she meant."""
    from luft.tutor import answers
    d = await _hinted(analyst, ("r1bqkb1r/pppp1ppp/2n2n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w KQkq - 1 4", "g1f3"), 1)
    v = d.room.top.v
    assert not answers.parts(v, "Maybe she grabs the pawn in the middle?").striker
    assert answers.parts(v, "Maybe she takes it with the pawn in the middle?").striker
    await d.say("I'm not sure what she's got. Maybe she grabs the pawn in the middle?")
    assert "knight on c3 protects it" in _heard(d)


async def test_a_pawn_on_a_square_it_has_not_reached(analyst):  # noqa: F811
    """Nobody stands on d5 yet, and the queen on f5 was no part of her answer."""
    d = await _hinted(analyst, QUEEN_TO_F5, 1)
    await d.say("Oh, the pawn on d5, yeah, that one's just sitting there blocking my other stuff. I was so focused on my queen, I kind of forgot about it.")
    said = _heard(d)
    assert "d7" in said and "queen" not in said and d.room.top.level == 1, said


async def test_they_looked_at_the_pawn_and_let_it_go(analyst):  # noqa: F811
    """"I looked at the rook and the pawn, is it the queen?" "Yes, the pawn can take it." She had just put the pawn aside."""
    d = await _hinted(analyst, KNIGHT_ON_G6, 2)
    await d.say("I still don't see what takes it. I looked at the rook and the pawn, is it the queen coming up or something?")
    said = _heard(d)
    assert d.room.top.stage == "hint" and "no queen" in said and "pawn" in said and "Yes" not in said, said
    await d.say("I looked at the bishop first. The pawn takes my knight.")
    assert d.room.top.stage in ("retry", "split"), _heard(d)


async def test_the_knight_is_fine_is_no_answer(analyst):  # noqa: F811
    """"My knight just took the pawn, so that's fine. Maybe you mean the bishop?" "Your knight on g6, yes.\""""
    from luft.tutor import answers
    d = await _hinted(analyst, KNIGHT_ON_G6, 1)
    d.room.top.asking = "Which of your pieces is worth more than what attacks it?"
    text = "I mean, my knight just took the pawn, so that's fine. Maybe you mean the bishop? He's got that pawn pushing at it, but I can just move it."
    assert not answers.parts(d.room.top.v, text).targets
    await d.say(text)
    said = _heard(d)
    assert "knight" not in said and any(spoken(t) in said for t in compose.lines("after_another")), said


async def test_is_it_the_bishop_thats_the_issue(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TAKES_B4, 2)
    d.room.top.asking = "Which of Tomasz's pieces is happy to see your queen on c7 there?"
    await d.say("I still don't see anything hitting my queen. Is it the bishop that's the issue, or am I looking at the wrong piece entirely?")
    assert "bishop doesn't reach c7" in _heard(d)


async def test_which_knight(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_ON_G4, 1)
    await d.say("Maybe my knight is the one that's kind of out there?")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("which_of_them", piece="knight")) and d.room.top.level == 1, said
    await d.say("Ugh, I really don't see it. The one near the middle?")
    said = _heard(d)
    assert "knight on g4" in said and d.room.top.level == 2 and "?" in said, said
    d = await _hinted(analyst, KNIGHT_ON_G4, 1)
    await d.say("Maybe my knight?")
    _heard(d)
    await d.say("the one on b1")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("not_that_one", piece="knight")) and "knight on g4" in said, said


async def test_nothing_protects_it_when_something_does(analyst):  # noqa: F811
    """"What protects your queen on h4?" "Nothing, really." The knight on f3 does, and that is what it is all about."""
    d = await _hinted(analyst, QUEEN_TO_H4, 2)
    d.room.top.asking = "What protects your queen on h4 at the moment, and what could Tomasz do about that?"
    await d.say("Protects it? Nothing really, but it's not like her pieces can just get to it.")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("something_does", square="h4")) and "f3" not in said, said


async def test_the_bishop_i_just_moved(analyst):  # noqa: F811
    d = await _hinted(analyst, BUSY_PAWN, 2)
    d.room.top.asking = "What protects your knight on h3, and what else does that piece have to do?"
    await d.say("The bishop I just moved, maybe? Though I'm honestly just throwing darts at the board right now.")
    said = _heard(d)
    assert "bishop" in said and said.endswith("?"), said


async def test_no_pawn_in_the_way_of_the_rook(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r4rk1/pq3pp1/1p5p/2p1Q3/3n4/3P3B/PPP2P1P/2KR3R b - - 0 17", "d4f3"), 2)
    d.room.top.asking = "Look along the e-file, away from that queen. Which square there could you use?"
    await d.say("The e-file... I mean, there's my rook, but it's not on that file. Isn't the pawn in the way anyway?")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("half_striker_yours", piece="rook")) and any(spoken(t) in said for t in compose.lines("no_pawn_there", file="e")), said


async def test_what_do_you_mean_by_lines(analyst):  # noqa: F811
    """The word she did not know, and the guess that came with it."""
    d = await _hinted(analyst, ("rnbk1b1r/ppp1qBpp/3p4/4N3/3Pn3/8/PPP2PPP/RNBQK2R w KQ - 1 7", "d1g4"), 2)
    d.room.top.asking = "Which lines lead to your queen on g4, and who stands on them?"
    await d.say("Sorry, I'm not really sure what you mean by lines... maybe his knight can jump in somewhere and hit my queen? I don't see it yet.")
    said = _heard(d)
    assert "row, a file or a diagonal" in said and "knight" in said and said.endswith("?"), said


async def test_one_of_her_pawns_slides_up(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_ON_G6, 1)
    await d.say("Hm, I really don't see it. Maybe one of her pawns just slides up and takes a bite?")
    assert d.acts[-1] == "half"
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("half_striker", piece="pawn", foe="Tomasz")), said


async def test_the_queen_that_would_have_done_it_is_gone(analyst):  # noqa: F811
    """They take the queen that was about to strike. That a knight loses its protector as well is not the point."""
    from luft.board.facts import why_it_holds
    d = await _hinted(analyst, KNIGHT_TAKES_B4, 2)
    fact = why_it_holds(d.room.top.v, chess.Move.from_uci("c7c4"), d.room.top.who)
    assert "queen" in fact.text and "take on c7" in fact.text and "protecting" not in fact.text, fact.text


async def test_a_habit_does_not_say_the_same_word_again():
    """"You had no plan there. No plan? Look for the piece you would miss least.\""""
    import random

    from luft.tutor import diagnosis
    from luft.tutor.diagnosis import Diagnosis
    d = Diagnosis()
    d.add("no_aim", 9, "it was my turn")
    for seed in range(60):
        rng = random.Random(seed)
        how = diagnosis.fact(d, lambda options, rng=rng: rng.choice(list(options)))
        assert not ("plan" in how.data["about"] and "plan" in how.data["habit"]), how.text


async def test_a_dance_around_the_same_words_is_noticed():
    from luft.scenes.moment import _twice
    assert _twice("Where are there more attackers than protectors?", "One of Tomasz's pieces has more attackers than protectors.")


KNIGHT_TO_G4 = ("r1bqk2r/1pp1nppp/1p1p1n2/1P2N3/4P3/2PP4/P4PPP/RN1QKB1R w KQkq - 0 10", "e5g4")
ROOK_ON_G8 = ("r2qk1r1/ppp2p2/2n1bB2/4p3/5p2/3P4/PPP5/R2QKBR1 b Qq - 0 16", "d8f6")
KING_TO_F5 = ("8/R6p/4k3/8/3r4/6K1/PPP3PP/5r2 b - - 0 27", "e6f5")
PASSED_PAWN = ("4r1k1/pp4pp/8/2p1P3/8/8/P5PP/2K1R3 w - - 0 22", "e1e4")


async def test_another_piece_that_can_take_there_as_well(analyst):  # noqa: F811
    """The bishop takes on g4, and so could the knight. That gets a yes, and the square stays a secret."""
    d = await _hinted(analyst, KNIGHT_TO_G4, 1)
    await d.say("I don't know, maybe she just takes something with her knight? Hard to see a free one though.")
    assert d.acts[-1] == "half" and d.room.top.level == 1
    said = _heard(d)
    assert "knight" in said and "g4" not in said, said


async def test_no_bishop_any_more_but_the_rook_it_is(analyst):  # noqa: F811
    """"The rook and the bishop. Maybe the rook?" There is no bishop, and that is no reason to say no to the rook."""
    d = await _hinted(analyst, KING_TO_F5, 1)
    d.room.top.asking = "Which of Tomasz's pieces work along whole lines?"
    await d.say("The long ones? The rook and the bishop. But I don't know which one you mean. Maybe the rook, since my king was near the rook before?")
    assert d.acts[-1] == "half"
    said = _heard(d)
    assert "no bishop on the board" in said and any(spoken(t) in said for t in compose.lines("half_striker", piece="rook", foe="Tomasz")), said


async def test_the_question_which_rook_is_over_once_she_has_named_it(analyst):  # noqa: F811
    """"A rook, yes. Which one?" Then she says which, and "the queen takes g8" is an answer to another question: no queen does."""
    d = await _hinted(analyst, ROOK_ON_G8, 1)
    await d.say("maybe my rook? not sure")
    assert d.room.top.which == chess.ROOK
    await d.press("hint")
    assert d.room.top.which is None
    d.room.top.asking = "Which lines lead to your rook on g8, and who stands on them?"
    _heard(d)
    await d.say("the queen takes g8 check")
    assert "queen doesn't reach g8" in _heard(d)


async def test_the_pawn_they_have_just_pushed(analyst):  # noqa: F811
    from luft.tutor import answers
    d = await _hinted(analyst, ("1kr2b1r/pp1q4/3p4/P2PpN1p/1P3p2/3Q1P2/6PP/R4RK1 b - - 2 23", "b7b6"), 1)
    got = answers.parts(d.room.top.v, "If he takes something, probably that pawn I just pushed?")
    assert got.targets == {chess.B6} and not got.vague


async def test_nothing_stands_in_the_way_of_the_pawn(analyst):  # noqa: F811
    """"The pawn on e6 is blocking it", "my pawn can take on e6": e6 is empty, and it is the right square."""
    d = await _hinted(analyst, PASSED_PAWN, 1)
    await d.say("Oh, it's the pawn on e6 that's blocking it. That's the one I need to go after.")
    assert "nothing on e6" in _heard(d)
    await d.say("Oh. My pawn on e5 can just take on e6. I didn't even see that it captures.")
    assert d.acts[-1] == "found"
    assert "nothing on e6 to take" in _heard(d)


async def test_a_pawn_that_gets_there_by_taking(analyst):  # noqa: F811
    """"My pawn on e4 takes his knight on f3." It gets to e4 by taking, so they are a move ahead, and not wrong about whose it is."""
    d = await _hinted(analyst, ("rnbqkbnr/ppp1pppp/8/3p4/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", "g8f6"), 2)
    await d.say("Oh, my pawn on e4 takes his knight on f3. So I'm attacking something for real.")
    assert "Both of those" not in _heard(d)


async def test_what_do_you_mean_by_another_answer(analyst):  # noqa: F811
    """She has asked for an answer they would not like, and they do not know what she means: then the question is put in other words."""
    d = await _hinted(analyst, KNIGHT_TO_G4, 1)
    d.room.top.level = 0
    ways = {spoken(t) for t in compose.lines("other_answer", foe="Tomasz", he="he", his="his")}
    assert spoken(d.room.top.rephrase()) in ways


async def test_a_guess_with_a_question_mark_is_an_answer(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TO_G4, 2)
    await d.say("my pawn on e4?")
    assert d.acts[-1] != "answer"


async def test_what_am_i_giving_up(analyst):  # noqa: F811
    """"I'm still not seeing what I'm losing" is a question, and not the answer that it is the other side who wins something."""
    d = await _hinted(analyst, KNIGHT_TAKES_G6, 2)
    d.room.top.asking = "Now count what each side has given."
    await d.say("Okay, so what am I actually giving up in that trade then? I'm still not seeing what I'm losing.")
    said = _heard(d)
    assert any(spoken(t) in said for t in compose.lines("sum", foe="Tomasz")), said


async def test_it_is_his_knight_that_goes_there(analyst):  # noqa: F811
    d = await _hinted(analyst, QUEEN_TO_B3, 2)
    d.room.top.asking = "Where would you like Tomasz's knight on c6 least?"
    await d.say("I think I'd want the knight on d4? Like my knight going there, where Tomasz's knight on c6 can't reach it.")
    act, said = d.acts[-1], _heard(d)
    assert act == "found" and "Tomasz's knight" in said.split(".")[0], said


async def test_no_pawn_between_the_queen_and_the_end_of_the_file(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TO_F3, 2)
    d.room.top.asking = "What stands between that queen and the ends of the e-file?"
    await d.say("Between the queen and the ends of the file... my own pawn, I think?")
    assert "pawn" in (said := _heard(d)) and "e-file" in said and "o pawn" in said, said


# -- from the class with the new hints -----------------------------------------------------------------------------------------

FORK_ON_C3 = ("rnb1kb1r/p2pp1pp/2p5/qp4B1/8/1P1P1Q2/P1P2PPP/RN2K1NR w KQkq - 1 9", "b1c3")
KNIGHT_TO_G4 = ("r1bqk2r/1pp1nppp/1p1p1n2/1P2N3/4P3/2PP4/P4PPP/RN1QKB1R w KQkq - 0 10", "e5g4")
PAWN_STANDS = ("4r1k1/pp4pp/8/2p1P3/8/8/P5PP/2K1R3 w - - 0 22", "e1e4")


async def test_a_wrong_pair_is_not_right(analyst):  # noqa: F811
    """The fork hits the king and a rook. "The knight and the bishop?" got "You see that right." """
    d = await _hinted(analyst, FORK_ON_C3, 1)
    await d.say("Sorry, I'm not seeing it. Maybe the knight and the bishop?")
    said = _heard(d)
    assert "knight" in said and not any(spoken(t) in said for t in compose.LINES["so_it_is"]), said


async def test_a_guess_at_a_pawn_is_no_question_about_pawns(analyst):  # noqa: F811
    d = await _hinted(analyst, PAWN_STANDS, 1)
    await d.say("No idea, I really don't see it. Maybe pushing the pawn on the side where his are far away?")
    said = _heard(d)
    assert said and "can't go back" not in said, said


async def test_every_capture_means_every_capture(analyst):  # noqa: F811
    d = await _hinted(analyst, KNIGHT_TO_G4, 1)
    await d.say("Do I need to go through every capture on the board, or just the one you're pointing at?")
    said = _heard(d)
    assert re.search(r"Every capture|all of them", said) and re.search(r"There (?:is|are)", said), said


async def test_nobody_takes_back_into_something_worse(analyst):  # noqa: F811
    """ "You take back with the queen, and the knight takes your queen. You have lost a knight." Which of the two now?"""
    d = await _hinted(analyst, KNIGHT_TO_G4, 2)
    await d.move("c8g4")
    said = _heard(d)
    assert "worse" in said or "even more" in said, said
    assert said.count("lost a knight") + said.count("a knight less") + said.count("costs you a knight") + said.count("lose a knight") + said.count("price is a knight") == 1, said


async def test_the_sum_is_said_once(analyst):  # noqa: F811
    d = await _hinted(analyst, ("1R6/4kppp/8/8/3p2P1/3Q1B2/q2r1P1P/6K1 w - - 2 30", "d3e3"), 2)
    await d.say("Oh man, his pawn on d4 can just take my queen on e3, can't it.")
    said = _heard(d)
    assert said.count("a queen") == 1, said


async def test_taking_the_attacker_ends_a_check(analyst):  # noqa: F811
    d = await _hinted(analyst, ("rnb1kbnr/ppp2ppp/8/8/3q4/8/PPK2PPP/RNBQ1BNR b kq - 1 7", "d4c4"), 2)
    await d.say("Wait, what? How's he getting my queen? Doesn't he have to deal with the check first?")
    said = _heard(d)
    assert "three ways out of a check" in said and "double check" not in said, said


async def test_sums_that_are_not_the_last_word(analyst):  # noqa: F811
    """"You have lost a queen", when the queen could be taken back. And a mate that is two moves away is not the end of the game yet."""
    from luft.board.facts import mistake_facts
    from luft.board.judge import judge
    from luft.board.model import Names

    for fen, move, text in (("r4rk1/pp2Qppp/n2N4/5q2/8/5b2/PPPP1PPP/R1B1K2R b KQ - 0 1", "f5f6", "take back"),
                            ("rnbq1rk1/ppp2ppp/4p3/3p4/3PN3/3BPN2/PPPb1PPP/R2QK2R w KQ - 0 8", "e1d2", "there was more to have"),
                            ("r1b1kb2/ppp2p1Q/4p1p1/3pP1N1/1n1P4/8/P1q1KPPP/5BNR w q - 8 17", "e2e1", "mate")):
        board = chess.Board(fen)
        count = next(f for f in mistake_facts(await judge(analyst, board, chess.Move.from_uci(move)), Names(board.turn, "Kwame", "he", "him", "his")) if f.id == "count")
        assert text in count.text and "game is over" not in count.text, count.text


async def test_the_guard_is_the_answer(analyst):  # noqa: F811
    d = await _hinted(analyst, ("r1b1k1nr/pp1pbppp/8/2p1n3/4P2B/2N5/PPP2PPP/R3KBNR w KQkq - 0 8", "g1f3"), 1)
    await d.say("I keep staring at the bishop, but that feels off. Is it maybe the knight that's guarding something?")
    assert "knight" in d.last and "part of it" not in d.last, d.last


async def test_nobody_can_take_back_is_right(analyst):  # noqa: F811
    d = await _hinted(analyst, ("rnbqkbnr/pp3ppp/8/2pP4/3Q4/8/PPP2PPP/RNB1KBNR w KQkq c6 0 5", "d4c5"), 2)
    await d.say("Oh, her bishop can take my queen on c5 and nobody can take back. I see it now.")
    assert "omebody can" not in _heard(d)


async def test_the_one_that_takes_is_not_the_loose_one(analyst):  # noqa: F811
    d = await _hinted(analyst, ("2b2rk1/2p3pp/p1p1p3/3pPnN1/8/7P/PqP2PP1/R2QR1K1 w - - 2 17", "g5e6"), 1)
    await d.say("Maybe the bishop is the loose one?")
    said = _heard(d)
    assert "is the one that takes" in said or "does the taking" in said, (d.acts, said)


async def test_what_cannot_be_stopped_is_not_asked_for(analyst):  # noqa: F811
    d = await _hinted(analyst, ("8/8/6p1/6P1/6k1/4K3/8/8 w - - 1 43", "e3e4"), 1)
    await d.say("the king takes my pawn on g5")
    said = _heard(d)
    assert "cannot do that any more" not in said and "can't do that any more" not in said, said


async def test_a_move_that_is_not_possible_does_not_bring_the_hints_back(analyst):  # noqa: F811
    """They had found it, asked "why not queen to g6?", and were asked once more what can take the queen."""
    d = await _hinted(analyst, ("rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2", "d8g5"), 1)
    await d.say("oh, his knight can take my queen on g5")
    if d.room.top.stage == "split":
        await d.say("no")
    _heard(d)
    await d.say("why not queen to g6?")
    said = _heard(d)
    assert d.room.top.stage == "retry" and "starts from d8" in said and "take" not in said, said
    await d.say("why not queen to f6?")
    assert d.room.top.name == "explore"
