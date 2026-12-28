"""What she answers when a student is nearly right, or right about something else. Each of these went wrong in a talk once."""

import re

import pytest
from test_room import Desk, _talk_about, analyst  # noqa: F401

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
