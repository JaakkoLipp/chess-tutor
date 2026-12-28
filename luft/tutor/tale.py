"""What kind of game was it? The one thing a person would say about it afterwards, read off the curve and nothing else."""

from __future__ import annotations

SAID = {
    "comeback": ("At move {n} I would not have put money on you.", "You were as good as lost at move {n}, and you stayed in your chair.", "It looked bad at move {n}. You did not believe it, and you were right.", "I had given up on you at move {n}. I take it back."),
    "saved": ("At move {n} I had written this one off. You had not.", "At move {n} it was lost. Half a point is a small wonder.", "You were hanging by a thread at move {n}, and it held."),
    "slipped": ("At move {n} you were winning.", "You had it in your hands at move {n}.", "At move {n} I would have bet on you.", "Up to move {n} this one was yours."),
    "one_move": ("It was level until move {n}.", "Up to move {n} there was nothing between you.", "Move {n} decided it. Before that it could have gone either way."),
    "smooth": ("You were never worse, not for one move.", "From first to last it went your way.", "There was no moment in it at which I had to worry about you."),
    "level": ("It was level for a long time.", "For most of it there was very little between you.", "It could have gone either way for a long time."),
}


def tale(curve: dict[int, int], result: str) -> tuple[str, int] | None:
    """(kind, move number) or None when there is nothing to remark on. `curve`: half move -> the student's chance to win, 0 to 100."""
    known = sorted(curve.items())
    late = [(ply, win) for ply, win in known if ply >= 12]
    if len(late) < 12:
        return None
    whole = len(known) >= 0.9 * (known[-1][0] + 1)
    number = lambda ply: ply // 2 + 1  # noqa: E731
    low, high = min(late, key=lambda x: x[1]), max(late, key=lambda x: x[1])
    if result in ("won", "drawn") and low[1] <= 18:
        return "comeback" if result == "won" else "saved", number(low[0])
    if result == "lost" and high[1] >= 82:
        return "slipped", number(max(ply for ply, win in late if win >= 75))
    if not whole:
        return None
    if result == "lost":
        for (a, before), (_, after) in zip(late, late[1:], strict=False):
            if before - after >= 28 and all(38 <= win <= 66 for ply, win in known if ply <= a) and all(win <= 30 for ply, win in known if ply > a):
                return "one_move", number(a)
    if result == "won" and min(win for _, win in known) >= 46:
        return "smooth", 0
    if len(late) >= 40 and sum(35 <= win <= 65 for _, win in late) >= 0.75 * len(late):
        return "level", 0
    return None


def lines(curve: dict[int, int], result: str) -> tuple[str, ...]:
    found = tale(curve, result)
    return tuple(t.format(n=found[1]) for t in SAID[found[0]]) if found else ()
