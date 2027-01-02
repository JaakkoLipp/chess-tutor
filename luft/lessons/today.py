"""What to do now. Home shows it as a list, and Maren says the first line of it when somebody asks her what to do."""

from __future__ import annotations

import json

import chess

from luft.lessons import cards, homework, plan
from luft.opponents.roster import REGULARS
from luft.store import memory
from luft.store.memory import number


def offers(s, rating: int) -> list[dict]:
    """The best thing first. `say` is how she puts it, the rest is what the page shows; `act` and `args` start it."""
    out = []

    def offer(kind: str, title: str, line: str, button: str, say: str, act: str, **args) -> None:
        out.append({"kind": kind, "title": title, "line": line, "button": button, "say": say, "act": act, "args": args})

    open_ = s.row("select * from games where result is null and moves != '[]' order by id desc limit 1")
    if open_ and len(json.loads(open_["moves"])) >= 4:
        foe, at = memory.foe_name(open_["foe"], inside=True), (start(open_).ply() + len(json.loads(open_["moves"]))) // 2 + 1
        offer("game", f"Go on with {foe}", f"Move {at}, and it is {'your' if _to_move(open_) else 'not your'} turn.", "Go on", f"Your game with {foe} is still open, at move {number(at)}. Shall we go on?", "continue_game", game=open_["id"])
    lesson = s.row("select number, ended from lessons where ended is not null order by id desc limit 1")
    if not lesson:
        offer("lesson", "The first lesson", "About fifteen minutes. A few questions, a few positions, a short game. Then you get your level and a plan.", "Start the lesson",
              "The first lesson. It takes about fifteen minutes, and after it I know where you stand. Shall we?", "start_lesson")
    elif lesson["ended"] < s.stamp(hours=-12):
        g = plan.next_goal(s)
        offer("lesson", f"Lesson {lesson['number'] + 1}", f"Ten minutes on {g.what}.", "Start the lesson", f"There is a lesson ready: ten minutes on {g.what}. Shall we?", "start_lesson")
    last = s.row("select g.id, g.foe, (select count(distinct m.fen) from mistakes m where m.game = g.id and m.solved = 0 and m.told = 0 and m.fen not in (select fen from mistakes where game = g.id and (solved = 1 or told = 1))) as open "
                 "from games g where result in ('won', 'lost', 'drawn') order by id desc limit 1")
    if last and last["open"] and s.row("select id from games where id=? and ended > ?", last["id"], s.stamp(days=-2)):
        n, foe = last["open"], memory.foe_name(last["foe"], inside=True)
        many = "one moment" if n == 1 else f"{number(min(n, 3))} moments"
        offer("review", f"Your game with {foe}", f"{many[0].upper()}{many[1:]} to talk about.", "Talk it through", f"Your game with {foe}. There {'is' if n == 1 else 'are'} {many} in it I would like to talk about. Shall we?", "start_review", game=last["id"])
    task, waiting = homework_now(s), cards.waiting(s)
    left = task["target"] - task["done"] if task and task["kind"] == "positions" else 0
    if waiting:
        n = f"{number(waiting).capitalize()} from your own games"
        offer("positions", "Your positions", f"{n}, and the homework." if left > waiting else f"{n} {'is' if waiting == 1 else 'are'} waiting.", "Look at it" if waiting == 1 else "Look at them",
              f"{number(waiting).capitalize()} position{' is' if waiting == 1 else 's are'} waiting, from your own games. Shall we look at {'it' if waiting == 1 else 'them'}?", "start_cards")
    elif left:
        offer("positions", "Homework", f"{number(left).capitalize()} position{'' if left == 1 else 's'} to go.", "Do it now", f"The homework. There {'is one position' if left == 1 else f'are {number(left)} positions'} to go. Shall we?", "start_cards")
    foe = next(p for p in REGULARS if p.id == (task["foe"] if task and task["foe"] and task["done"] < task["target"] else near(rating).id))
    offer("play", f"A game with {foe.name}", foe.line, "Play", f"A game with {foe.name}? {foe.line}", "start_game", opponent=foe.id, foe=foe.id)
    return out


def near(rating: int):
    """The regular who plays about as well as the student."""
    return min(REGULARS, key=lambda p: abs(p.rating - rating))


def homework_now(s) -> dict | None:
    if not (task := homework.open_task(s)):
        return None
    return {"kind": task["kind"], "text": task["text"], "target": task["target"], "done": homework.progress(s, task), "foe": json.loads(task["data"]).get("foe")}


def start(g: dict) -> chess.Board:
    return chess.Board(g["start_fen"]) if g["start_fen"] else chess.Board()


def _to_move(g: dict) -> bool:
    return (start(g).turn == chess.WHITE) == ((len(json.loads(g["moves"])) % 2 == 0) == (g["you"] == "white"))
