"""When Maren stops the game, and when she lets it run."""

import replay

from luft.tutor import moments


def verdict(**want):
    return next(v for v in replay.verdicts() if v.is_mistake and all(getattr(v, k) == x if k != "idea" else v.idea.id == x for k, x in want.items()) and not moments.decided(v) and v.drop >= 25)


SEEN = moments.Common(here=20, above=5, best=30)  # stronger players avoid it
EVERYONE = moments.Common(here=60, above=60, best=5)  # nobody does better


def test_she_stops_for_what_can_be_learned_and_notes_the_rest():
    v = verdict(idea="loose")
    stop, shrug = moments.choose(v, SEEN), moments.choose(v, EVERYONE)
    assert stop.stop and stop.note and shrug.note and shrug.value < stop.value


def test_she_does_not_stop_twice_in_a_row_or_a_fourth_time():
    v = verdict(idea="loose")
    ply = v.board.ply()
    assert not moments.choose(v, SEEN, stops=[ply - 2]).stop
    assert not moments.choose(v, SEEN, stops=[ply - 60, ply - 40, ply - 20]).stop
    assert not moments.choose(v, SEEN, setting="none").stop


def test_a_weak_spot_counts_for_more():
    v = verdict(idea="fork")
    assert moments.choose(v, SEEN, weak={"fork"}).value > moments.choose(v, SEEN).value
    assert moments.choose(v, SEEN, working_on={"fork"}).value > moments.choose(v, SEEN, weak={"fork"}).value


def test_a_quiet_mistake_needs_a_reason_and_a_high_price():
    quiet = [v for v in replay.verdicts() if v.is_mistake and v.idea.id == "quiet" and not moments.decided(v)]
    told = [moments.simple_enough(v) for v in quiet if v.plain]
    silent = [moments.simple_enough(v) for v in quiet if not v.plain]
    assert told and min(told) > max(silent, default=0)


def test_a_queen_is_never_lost_in_silence():
    """She had stopped the game for a pawn two moves before, and then the queen went without a word."""
    from dataclasses import replace

    v = verdict(idea="loose", kind="allowed")
    v = replace(v, idea=replace(v.idea, gain=6, ply=0))
    ply = v.board.ply()
    assert moments.choose(v, EVERYONE, stops=[ply - 60, ply - 40, ply - 2]).stop
    assert moments.choose(v, EVERYONE, stops=[ply - 2], mood="tired").stop
    assert not moments.choose(v, SEEN, stops=[ply - k for k in (50, 40, 30, 20, 10)]).stop
    assert not moments.choose(v, SEEN, setting="none").stop
