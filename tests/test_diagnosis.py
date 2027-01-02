"""The thinking error: what they say, what the board says, and who wins when the two pull in different directions."""

import chess
import pytest

from luft.board.model import Idea, Line, Verdict
from luft.tutor import diagnosis
from luft.tutor.diagnosis import Diagnosis, from_board, from_words, split
from luft.tutor.listen import Heard, had_seen


def heard(text="", intent="explains", **reasons):
    return Heard(text or " ".join(reasons.values()), intent, reasons)


def mistake(history: str, move: str, reply: str, idea: Idea) -> Verdict:
    """A mistake after these moves."""
    b = chess.Board()
    for san in history.split():
        b.push_san(san)
    played = b.parse_san(move)
    after = b.copy()
    after.push(played)
    return Verdict(b, played, 55, 20, "blunder", (Line((next(iter(b.legal_moves)),), 0, None),), Line((after.parse_san(reply),), 500, None), idea)


@pytest.fixture
def recapture() -> Verdict:
    """Black takes back on c6 with the b-pawn, and White takes on e5."""
    return mistake("e4 e5 Nf3 Nc6 Bb5 a6 Bxc6", "bxc6", "Nxe5", Idea("loose", 0, chess.F3, (chess.E5,), 1))


def diagnose(v: Verdict, *said: Heard, ms=9000, setback=False) -> Diagnosis:
    d = Diagnosis()
    from_board(d, v, ms, 9000, setback)
    for h in said:
        from_words(d, h, v)
    return d


def test_what_they_did_says_more_than_what_they_did_not_look_at(recapture):
    d = diagnose(recapture, heard(took_back="she took so i took back", own_side="didn't really look at anything else"))
    assert d.error == "automatic_recapture"


def test_the_same_thing_said_twice_does_not_count_twice(recapture):
    once, twice = diagnose(recapture, heard(own_side="did not look")), diagnose(recapture, heard(own_side="did not look"), heard(own_side="really did not look"))
    assert twice.scores["saw_only_own_attack"] - once.scores["saw_only_own_attack"] < 1.5


def test_the_board_must_bear_it_out(recapture):
    d = diagnose(recapture, heard(trade="a swap is always fine"))
    assert d.error != "traded_without_reason" or not d.clear
    assert diagnose(recapture, heard(upset="still cross"), setback=True).error == "rushed_after_setback"


@pytest.mark.parametrize("text, seen", [
    ("nah, i was just looking at her bishop on c8", False), ("No, I didn't even see it. I was still stuck on that pawn.", False), ("news to me", False), ("It hadn't crossed my mind at all.", False), ("only now", False),
    ("yes i saw it but thought it was fine", True), ("I saw it, I just let it go", True), ("Yeah, but I figured he would not dare", True), ("uh yes", True), ("Well, I knew he could do that", True),
    ("the weather is nice", None), ("hm", None),
])
def test_had_they_seen_it(text, seen):
    assert had_seen(Heard(text)) is seen


def test_no_answer_is_no_evidence(recapture):
    d = diagnose(recapture, heard(own_side="did not look"))
    before = dict(d.scores)
    split(d, None)
    assert d.scores == before


def test_every_reason_has_an_error_it_speaks_for():
    from luft.tutor.listen import REASONS

    assert set(diagnosis.WITNESS) == set(REASONS)
    assert set(diagnosis.CONFIRMS) <= set(REASONS) and set(diagnosis.CONFIRMS.values()) <= set(diagnosis.ERRORS)


def test_an_unmistakable_phrase_overrules_the_label():
    from luft.tutor.listen import Heard, second_look

    h = second_look(Heard("Before I just stopped there, it looked fine, so I didn't bother going further.", reasons={"one_step": "Before I just stopped there, it looked fine, so I didn't bother going further"}))
    assert list(h.reasons) == ["line"]
    h = second_look(Heard("I wanted to grab that. It was still guarding my knight and I forgot that.", reasons={"free": "I wanted to grab that"}))
    assert list(h.reasons) == ["free", "guard"]


def test_what_they_say_afterwards_about_the_first_move_counts_and_the_rest_does_not():
    from luft.tutor.listen import Heard

    d = diagnosis.Diagnosis()
    diagnosis.later(d, Heard("I checked what was hitting the square this time.", reasons={"count": "I checked what was hitting the square"}))
    assert not d.why
    diagnosis.later(d, Heard("It was still guarding my knight, and I forgot that.", reasons={"guard": "It was still guarding my knight"}))
    assert d.error == "moved_the_guard"
    diagnosis.later(d, Heard("Oh, I missed that.", reasons={"unseen": "I missed that"}))
    assert not d.scores["missed_far_piece"]  # no news by now


def test_that_it_stood_far_away_is_a_reason():
    """"I missed that" is no news once they have seen it. "It was all the way over there" is."""
    said = Heard("I looked at her queen this time. It was all the way over on d5, I hadn't even clocked it.", reasons={"unseen": "I hadn't even clocked it"})
    d = Diagnosis(signs={"missed_far_piece"})
    diagnosis.later(d, said)
    assert d.error == "missed_far_piece"
    d = Diagnosis()
    diagnosis.later(d, said)
    assert not d.why  # the board does not bear it out: it stood next door


def test_not_seen_goes_to_what_their_words_say():
    """Afraid of the knight, and "no, I hadn't seen it": that is the wrong threat answered, and not a look at their own attack only."""
    d = Diagnosis()
    d.add("saw_only_own_attack", 1.9, "the board")
    d.add("answered_wrong_threat", 3.0, "it was coming at me")
    split(d, False)
    assert d.error == "answered_wrong_threat" and d.scores["answered_wrong_threat"] == 5.5


def test_they_looked_at_the_answer_they_wanted_and_at_no_other():
    """"I didn't check her other moves" and "I figured she'd just take" belong together: they had looked at the other side, at one move of it."""
    v = mistake("e4 e5 Nf3 Nc6 Bc4 Nd4", "Nxe5", "Qg5", Idea("fork", 0, chess.G5, (chess.E5, chess.G2), 3))
    both = diagnose(v, heard(expected="I figured she'd just move the knight", own_side="I didn't check her other moves"))
    assert both.error == "assumed_reply"
    assert diagnose(v, heard(own_side="I didn't check her other moves")).error != "assumed_reply"


def test_the_finding_is_theirs_when_they_have_named_it(recapture):
    """"I just stopped there" names the error in so many words. "I wanted to take the pawn" does not."""
    assert diagnose(recapture, heard(line="I stopped there")).theirs or "stopped_early" not in diagnose(recapture, heard(line="I stopped there")).scores
    d = Diagnosis(heard={"guard"})
    d.add("moved_the_guard", 3.0, "it was guarding my knight")
    assert d.theirs
    d = Diagnosis(heard={"plan"})
    d.add("no_aim", 2.0, "it looked nice there")
    assert not d.theirs


def test_not_thinking_of_the_answer_is_worse_when_the_answer_is_a_blow(recapture):
    """"I didn't really think about what he does after that." After a quiet move that is a threat without a follow-up. Here something falls."""
    d = diagnose(recapture, heard(attack="wanted to get something pointed at the knight", one_step="didn't really think about what he does after"))
    assert d.error == "saw_only_own_attack"


def test_the_reason_they_name_beats_the_general_one():
    """"I didn't even think about what it was still guarding": the knight had been guarding e5, and that says more than all the talk about the queen before it."""
    v = mistake("e4 e5 Nf3 Nc6 Bc4", "Na5", "Nxe5", Idea("loose", 0, chess.F3, (chess.E5,), 1))
    d = diagnose(v, heard(attack="I was looking at his bishop on c4", own_side="I didn't really look past that"), heard(guard="I didn't even think about what it was still guarding"))
    split(d, False)
    assert "moved_the_guard" in d.signs and d.error == "moved_the_guard", d.scores


def test_a_move_with_a_square_is_a_line_and_not_vague(recapture):
    d = diagnose(recapture, heard(vague="i saw knight to f6 looking good for me"))
    assert "line" in d.heard and "vague" not in d.heard
    assert "vague" in diagnose(recapture, heard(vague="it looked good on c6")).heard


def test_where_they_stopped_counts_more_than_the_pawn_they_took():
    v = mistake("e4 e5 Nf3 Nc6 Bc4 Nf6", "Ng5", "d5", Idea("loose", 0, chess.D5, (chess.G5,), 3))
    d = diagnose(v, heard("I take the pawn on f7, he takes back, and I take the rook. And then I kinda stopped looking.", free="I take the pawn on f7", line="he takes back, and I take the rook"))
    assert d.error == "stopped_early", d.scores
    assert diagnose(v, heard(free="the pawn on f7 was just free")).error == "grabbed_material"


def test_pushing_somebody_back_is_a_plan_and_no_fear():
    v = mistake("e4 e5 Nf3 Nc6 Bc4 Bc5 O-O Nf6", "h3", "Nxe4", Idea("loose", 0, chess.E4, (chess.E4,), 1))
    pushed = diagnose(v, heard(fear="crowding that side, so I wanted to shove him off"))
    afraid = diagnose(v, heard(fear="I was worried about his knight coming to g4"))
    assert "plan" in pushed.heard and "fear" not in pushed.heard and "fear" in afraid.heard


def test_the_piece_they_were_waiting_for_is_no_near_piece():
    v = mistake("e4 e5 Nf3 Nc6 Bc4 Nf6", "Ng5", "d5", Idea("loose", 0, chess.D5, (chess.G5,), 3))
    d = diagnose(v, heard(expected="they play queen to e7"), heard(near="I was only thinking about her queen"))
    assert d.error == "assumed_reply", d.scores


def test_taking_back_needs_something_that_was_taken():
    """The pawn has only just stepped to g5. "They took, so I took back" is not so, whatever they say."""
    pushed = mistake("e4 e5 Nf3 Nc6 Nc3 h6 h4 g5", "hxg5", "hxg5", Idea("loose", 0, chess.H6, (chess.G5,), 1))
    taken = mistake("e4 d5 exd5", "Qxd5", "Nc3", Idea("quiet", 0, chess.B1, (), 0))
    assert "automatic_recapture" not in diagnosis.signs(pushed)
    assert "automatic_recapture" in diagnosis.signs(taken)


def test_what_stands_on_the_board_now_is_no_reason():
    """Edda had said that she waited for rook to c8. Then, at the hint: "my knight just took the pawn, so that's fine.\""""
    v = mistake("e4 e5 Nf3 Nc6 Bc4 Nf6", "Nxe5", "Nxe5", Idea("loose", 0, chess.C6, (chess.E5,), 2))
    d = diagnose(v, heard(expected="I figured he'd play bishop to c5"))
    before = dict(d.scores)
    diagnosis.later(d, heard("I mean, my knight just took the pawn, so that's fine.", free="my knight just took the pawn, so that's fine"), v)
    assert d.scores == before and d.error == "assumed_reply"
    diagnosis.later(d, heard("I just grabbed the pawn because it was free.", free="I just grabbed the pawn because it was free"), v)
    assert d.scores["grabbed_material"] > before["grabbed_material"]


def _told(**reasons: str) -> Diagnosis:
    d = Diagnosis()
    from_words(d, heard(**reasons))
    return d


def test_the_first_move_they_saw_is_how_they_thought():
    """"I went with the first move I saw, without checking anything else." That they checked nothing follows from it."""
    d = _told(first_look="just went with the first move I saw there", own_side="without really checking anything else")
    split(d, False)
    assert d.error == "first_idea_only"


def test_what_i_do_next_is_a_plan_and_no_line_of_moves():
    d = _told(attack="I wanted to line up something on it", line="So queen to e3, and then next I could maybe push on it")
    assert d.scores["stopped_early"] == 0
    assert _told(line="I take, he takes, and then I can take again").scores["stopped_early"] > 2


def test_taking_is_the_move_and_not_the_reason():
    """"I just took on f4 and figured you'd have to take back." The reason is what comes after the "and"."""
    both = _told(free="I just took on f4", expected="figured you'd have to take back")
    assert both.scores["assumed_reply"] > 2 * both.scores["grabbed_material"]
    assert _told(free="I saw a free pawn", expected="figured you'd have to take back").scores["grabbed_material"] > 1.7


def test_a_check_that_their_move_did_not_give(recapture):
    """"Before, I just saw the check": they have just named a check, and the move they are asked about was none."""
    d, said = Diagnosis(), "Before I just saw the check and figured it was fine"
    diagnosis.later(d, heard(first_look=said), recapture)
    assert d.scores["first_idea_only"] == 0
