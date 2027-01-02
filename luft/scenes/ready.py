"""What Maren answers or does at once, whatever is going on: a look at the board, a rule, a wish, a setting.

Code reads the words and the answers are written by hand. The language model is not asked: nobody waits, and there is nothing
it could get wrong. Whatever is not clearly one of these goes on to the scene and gets its answer there.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

import chess

from luft.board import hearsay, lookup, words
from luft.board.facts import no_way_out
from luft.board.leaks import given_away
from luft.lessons import cards, homework, level, plan, skills, today
from luft.opponents.roster import EVERYONE, REGULARS
from luft.scenes import asked, recall, remarks, talk
from luft.scenes.base import arrow, ring
from luft.tutor import answers, glossary

if TYPE_CHECKING:
    from luft.scenes.base import Scene


async def at_once(scene: Scene, text: str) -> bool:
    """True when it has been answered or done."""
    said = " ".join(text.replace("\u2019", "'").split())
    offer, scene.room.offer = scene.room.offer, None
    if offer and _YES.match(said):
        await scene.room.act(*offer)
        return True
    if offer and _NO.match(said):
        return await _say(scene, "as_you_like")
    for step in (_mated, _closer, _what_to_do, _voice, _herself, recall.answer, _wish, _drawing, _look, _rule, remarks.answer):
        if await step(scene, said):
            return True
    return False


async def _mated(scene: Scene, said: str) -> bool:
    """"Why can't the king run away?" about a mate on the board: square by square."""
    board = scene.view().board
    if not board.is_checkmate() or not _WHY_MATE.search(said):
        return False
    await asked.say(scene, "why_mate", no_way_out(board, scene.names), cues=[ring((board.king(board.turn),))])
    return True


_WHY_MATE = re.compile(r"\bking\b.{0,40}\b(?:run|go|move|escape|get (?:away|out)|step|flee|take)\b|\b(?:why|how) (?:is|was) (?:it|that|this) (?:check ?)?mate\b|\bwhy (?:can'?t|couldn'?t|doesn'?t) (?:he|she|it|they|i)\b.{0,20}\b(?:run|go|move|escape|get (?:away|out)|block|take)\b", re.I)


async def _closer(scene: Scene, said: str) -> bool:
    """"Which piece do you mean?" and "just show me" are about what she has just said. "What is wrong with my move?" is about the move."""
    if scene.name == "moment" and scene.stage in ("hint", "retry") and _WHATS_WRONG.search(said):
        return await scene.whats_wrong()
    act = scene.room.store.last_act()
    if scene.name != "game" or act not in ("think", "threat") or not scene.pointed or not scene.asked or scene.asked[0] != scene.view().board.fen():
        return False
    if _SHOW_IT.search(said):
        scene.asked = scene.asked[0], 3
    elif not _WHICH_ONE.search(said):
        return await asked.hint_answered(scene, said)
    await (asked.threat if act == "threat" else asked.think)(scene, scene.view().board)
    return True


async def _what_to_do(scene: Scene, said: str) -> bool:
    """"How do I get better at it, what should I do in my next game?" One thing to do, the one that helps most."""
    if not _NEXT_GAME.search(said) or scene.name == "moment" or not (work := asked.needs_work(scene.room.store)):
        return False
    await asked.say(scene, "progress", work[0].text, tuple(work))
    return True


_NEXT_GAME = re.compile(r"\bhow (?:do|can|could|should) i (?:get|become|be) (?:any |much )?better\b|\bhow (?:do|can|could|should) i (?:improve|fix|work on|practi[cs]e|stop)\b(?!.{0,15}\b(?:him|her|them|it from)\b)|\bwhat (?:exactly )?(?:should|can|do|must) i (?:do|work on|practi[cs]e|watch|focus on)\b.{0,25}\b(?:game|now on|at home|better|tomorrow)\b", re.I)
_WHICH_ONE = re.compile(r"^\W*(?:(?:but|and|ok|okay|sorry)\W+)*(?:which|what) (?:piece|one|pawn|square)\b.{0,12}\b(?:you mean|is it|is that|are you (?:talking|thinking))|^\W*(?:which (?:one|piece|pawn|square)|where)\W*$", re.I)
_SHOW_IT = re.compile(r"^\W*(?:(?:but|and|ok|okay|please|can you|could you|just|then)\W+)*(?:show|tell) (?:me|it)\b(?!.{0,12}\bmove\b)", re.I)
_WHATS_WRONG = re.compile(r"\bwhat(?:'s| is| was)? (?:so )?(?:wrong|bad) (?:with|about) (?:it|that|this|(?:my|the|that|this) move)\b|\bwhy (?:is|was) (?:it|that|this|my move) (?:so )?(?:bad|wrong|a mistake)\b", re.I)


async def _say(scene: Scene, kind: str, act: str = "", **fill: str) -> bool:
    await asked.say(scene, act or kind, asked.line(scene, kind, **fill))
    return True


def _re(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


_YES = _re(r"^\W*(?:(?:yes|yeah|yep|yup|sure|ok(?:ay)?|please(?: do)?|do it|go(?: ahead| on)?|let's (?:go|do (?:it|that|this)|play(?: (?:him|her|them|it|that|this|one))?|start)|why not|sounds (?:good|fun|great)|alright|all right|fine|gladly|of course|absolutely|i'd (?:like|love) (?:that|to)|ready)\b[\s,.!]*(?:please|maren|then|thanks|thank you)?[\s,.!]*)+$")
_NO = _re(r"^\W*(?:no|nope|nah|not (?:now|today|really|yet)|rather not|maybe later|later|another time|something else)\b(?:[\s,.!]*(?:thanks|thank you|maren|please|not (?:now|today|really|yet)|maybe later|later|another time|i'd rather not|something else|i(?:'m| am) (?:fine|good|tired)|that's fine|it's fine|leave it))*[\s,.!]*$")


# -- how she speaks --------------------------------------------------------------------------------------------------------

_SLOWER = _re(r"\b(?:speak|talk|go|say (?:it|that|things)|read)\b[^.?!]*\bslow(?:er|ly)\b|\bslower,? please\b|\byou(?:'re| are)? (?:speak|talk|speaking|talking)\b[^.?!]*\b(?:too |so |very )fast\b|\bslow down\W*(?:a (?:bit|little)\W*)?(?:please|maren)?\W*$")
_FASTER = _re(r"\b(?:speak|talk|say (?:it|that|things)|read)\b[^.?!]*\b(?:faster|quicker|more quickly)\b|\b(?:faster|quicker),? please\b|\byou(?:'re| are)? (?:speak|talk|speaking|talking)\b[^.?!]*\b(?:too |so |very )slow(?:ly)?\b")
_MUTE = _re(r"\bmute\b|\b(?:turn|switch) (?:off (?:the |your )?(?:voice|sound|audio|speech)|(?:the |your )?(?:voice|sound|audio|speech) off)\b|\b(?:no|without) (?:voice|speech)\b|\b(?:stop|don't) (?:speak|talk|read)(?:ing)? (?:it |that |this |to me )?(?:out loud|aloud)\b|\bjust (?:write|text)\b")
_UNMUTE = _re(r"\bunmute\b|\b(?:turn|switch) (?:on (?:the |your )?(?:voice|sound|audio|speech)|(?:the |your )?(?:voice|sound|audio|speech) (?:back )?on)\b|\b(?:talk|speak|read) (?:it |that |to me )?(?:again |out loud|aloud)\b|\bi (?:can't|cannot|can not|don't) hear you\b")
_NEVER = _re(r"\b(?:don't|do not|stop|no more|without) (?:interrupt\w*|disturb\w*)\b|\bleave me alone (?:while|when|until|during)\b|\b(?:only|just) (?:talk|speak) (?:to me )?(?:after|when) (?:the )?game\b")
_MORE = _re(r"\b(?:interrupt|stop|correct|warn) me (?:more|whenever|every time|each time|as often)\b|\bspeak up more\b|\btell me (?:about )?(?:every|each|all) (?:my )?mistakes?\b")
STEP, SLOWEST, FASTEST = 0.12, 0.7, 1.3


async def _voice(scene: Scene, said: str) -> bool:
    room = scene.room
    for pattern, step in ((_SLOWER, -STEP), (_FASTER, STEP)):
        if pattern.search(said):
            was = room.settings["pace"]
            now = round(min(FASTEST, max(SLOWEST, was + step)), 2)
            await room.prefer(pace=now)
            return await _say(scene, ("slower" if step < 0 else "faster") if now != was else "slowest" if step < 0 else "fastest", "setting")
    if _UNMUTE.search(said):
        was = room.settings["voice"]
        await room.prefer(voice=True)
        return await _say(scene, "not_heard" if was else "unmute", "setting")
    if _MUTE.search(said):
        await room.prefer(voice=False)
        return await _say(scene, "mute", "setting")
    if _NEVER.search(said):
        await room.prefer(interrupts="none")
        return await _say(scene, "never_interrupt", "setting")
    if _MORE.search(said):
        await room.prefer(interrupts="many")
        return await _say(scene, "interrupt_more", "setting")
    return False


# -- about her, and about what she has just said -------------------------------------------------------------------------------

_MY_KING = _re(r"\b(?:is|how) (?:is )?my king (?:\w+ )?(?:safe|ok|okay|in danger|doing|all right)\b|\bhow safe is my king\b")
_HOW_ARE = _re(r"\bhow (?:are|r) (?:you|u)(?: (?:doing|today|feeling|this \w+|maren))*\W*$|\bhow(?:'s| is) (?:it going|life|your day)\b|\bhow (?:do you do|are things)\b")
_WHY_ASK = _re(r"\bwhy (?:do|are|would|did) you (?:always |keep )?(?:ask\w*|want(?:ing)? to know|care)\b|\bwhy (?:is that|does (?:it|that)) (?:important|matter)\b|\bwhat does (?:it|that) matter\b")
_CONFUSED = _re(r"^\W*(?:sorry[, ]+|um+[, ]+|but |maren[, ]+)*(?:(?:i (?:do not|don'?t|didn'?t|did not) (?:really |quite )?(?:understand|get|follow)(?: (?:you|it|that|this))?\W+)?(?:please )?(?:explain|say|put) (?:it|that|this)(?: to me)?(?: again)? (?:more )?(?:simpl\w+|easier|differently|slowly|in simpler words)(?: please)?|i (?:do not|don'?t|didn'?t|did not) (?:really |quite )?(?:understand|get|follow)(?: (?:you|it|that|this|the (?:question|hint|task)|your (?:question|hint)|what (?:you|that|this) (?:mean|means|meant|want|wants|said)))?|what (?:do|did) you mean(?: by (?:that|this))?|what (?:does|did) (?:that|this|it) mean"
                r"|(?:can|could) you (?:please )?(?:explain|say|put|ask|phrase) (?:it|that|this|the question) (?:differently|again differently|in (?:other|simpler) words|another way|(?:more )?simply|more simple)|huh|rephrase(?: (?:it|that|the question))?(?: please)?|i'?m (?:confused|lost)|(?:that|this) (?:is|was) (?:confusing|unclear)|what question)\W*$")
_AGAIN = _re(r"\b(?:say|ask) (?:that|it|this) (?:again|once more|one more time)\b|\brepeat (?:that|it|please|yourself|the question|the hint)\b|\bwhat did you (?:just )?(?:say|ask)\b|\bi (?:didn'?t|did not|couldn'?t) (?:hear|catch) (?:that|you|it|the question)\b|^\W*(?:pardon|come again|once more please|say again)\W*$")
_LANGUAGE = _re(r"\b(?:speak|talk|understand|know|answer|reply)\b[^.?!]*\b(?:finnish|swedish|norwegian|danish|german|french|spanish|italian|portuguese|dutch|russian|polish|estonian|chinese|japanese|suomea|suomeksi|(?:an)?other languages?|my language)\b|\bpuhutko\b|\bsuomeksi\b")
_CAN_DO = _re(r"\bwhat (?:can|could) (?:you|i|we) (?:do|help|ask|say)\b(?: (?:here|you|to you|with|for me))*\W*$|\bhow does (?:this|it) work\W*$|\bhow can you help\b|\bwhat (?:are you for|do you do)\W*$")
_DELETE = _re(r"\b(?:delete|erase|wipe|reset|forget|remove)\b[^.?!]*\b(?:my (?:data|account|history|games|progress)|everything|all (?:my|of|you)|about me)\b")
_DELETE_GAME = _re(r"\b(?:delete|erase|remove|throw away|forget)\b[^.?!]*\b(?:last|this|that|the|a) (?:\w+ )?(?:game|match)\b")
_THEIR_PACE = _re(r"\b(?:faster|quicker|slower) (?:opponents?|players?)\b|\b(?:make|can|could|tell|let)\b[^.?!]*\b(?:him|her|them|he|she|they|opponents?|players?)\b[^.?!]*\b(?:play|move|think|answer|be)\b[^.?!]*\b(?:faster|slower|quicker)\b")
_NIGHT = _re(r"\bgood ?night\b|\b(?:to|in) bed\b|\bsleep\b")
_BYE = _re(r"^\W*(?:(?:ok(?:ay)?|well|right|thanks|thank you|alright|so)[\s,.!]+)*(?:good ?bye|bye(?:[- ]bye)?|good ?night|see (?:you|ya)(?: (?:later|soon|tomorrow|next time|then|around))?|(?:i )?(?:gotta|got to|have to|need to|must) (?:go|leave|stop|sleep)(?: (?:now|to bed|to sleep))?|that(?:'s| is) (?:it|all|enough) for (?:today|now|me)|i(?:'m| am) (?:off|done for today|going to (?:bed|sleep)))\b[^?]{0,30}$")
_RATED = _re(r"\bmy (?:current |actual |real |estimated )?(?:rating|elo|level|strength)\b(?! (?:goal|should|to be))|\bhow (?:strong|good) am i\b|\bwhat (?:rating|elo|level) (?:am|do|have) i\b|\brating (?:am|do) i\b")


async def _herself(scene: Scene, said: str) -> bool:
    s = scene.room.store
    if _HOW_ARE.search(said):
        return await _say(scene, "how_are_you")
    if _WHY_ASK.search(said) and s.recent(n=1):
        if scene.name == "moment" and scene.stage == "hint" and (text := scene.rephrase()):  # now it is about the board, and not about them
            await asked.say(scene, "why_ask", f"{asked.line(scene, 'why_ask_hint')} {text}")
            return True
        return await _say(scene, "why_ask")
    if _AGAIN.search(said) and (last := _last_words(scene)):
        await asked.say(scene, "again", last)
        return True
    if _CONFUSED.search(said) and (text := scene.rephrase()):
        await asked.say(scene, "again", text)
        return True
    if _LANGUAGE.search(said) and lookup.QUESTION.search(said):
        return await _say(scene, "english_only")
    if _CAN_DO.search(said):
        return await _say(scene, "can_do_here" if scene.name == "lobby" else "can_do", "can_do")
    if _DELETE_GAME.search(said):
        return await _say(scene, "keeps_games")
    if _DELETE.search(said):
        return await _say(scene, "delete_me")
    if _THEIR_PACE.search(said):
        return await _say(scene, "their_pace")
    if _RATED.search(said) and lookup.QUESTION.search(said) and scene.name not in ("moment", "cards"):
        lv = level.read(s)
        return await (_say(scene, "your_level", rating=str(round(lv.rating, -1)), give=str(max(10, round(lv.give, -1)))) if lv.moves >= 10 else _say(scene, "level_unknown"))
    if _BYE.search(said):
        return await _say(scene, "bye_game" if scene.name in ("game", "moment", "explore") and not getattr(scene, "result", None) else "good_night" if _NIGHT.search(said) else "bye", "bye")
    return False


def _last_words(scene: Scene) -> str:
    """What she said last, all of it: the lines that came after the student's line before this one."""
    rows = scene.room.store.rows("select who, text from said where who <> '' order by id desc limit 12")[1:]  # the newest is "say that again"
    out = []
    for r in rows:
        if r["who"] == "you" and out:
            break
        if r["who"] == "maren":
            out.insert(0, r["text"])
    return "\n".join(out)


# -- wishes ------------------------------------------------------------------------------------------------------------------

_WANTS = r"(?:let's|lets|let us|can (?:i|we)|could (?:i|we)|may (?:i|we)|shall we|i(?:'d| would) (?:like|love|rather)|i (?:want|wanna|feel like|need)|give me|show me|start|begin|set up|time for|ready for|how about|what about|i(?:'m| am) (?:ready|up) (?:for|to)|do you have|have you got|(?:some|any|another|more|one more))"
_REFUSES = _re(r"\b(?:i|we)(?: would|'d)? (?:really |just |also )*(?:do not|don'?t|dont|never|rather not) (?:really )?(?:want|wanna|like|feel like|enjoy|need|do|play)\b|\b(?:sick|tired) of\b|\bno (?:more )?(?:puzzles?|positions?|homework|lessons?|exercises?)\b|\bnot (?:another|again|the|a) (?:puzzle|lesson|game|homework|exercise)\b")
_GAME = _re(rf"\b{_WANTS}\b[^.?!]*\b(?:game|match|rematch|round)\b|\b{_WANTS}\b[^.?!]*\bplay(?: (?:now|chess|something|some chess|again|somebody|someone|a bit|a little))?\W*$|^\W*(?:just )?play(?: (?:now|chess|again))?\W*$|^\W*(?:a |new |another |next )*game(?: please)?\W*$")
_NOT_A_GAME = _re(r"\bplay(?:ed|ing)? (?:better|well|worse|good|like|faster|slower|more|less|without)\b|\bplayed\b|\bgoal\b|\b(?:last|this|that|my|our|old|previous) games?\b|\bin (?:a|my|the|every|each) games?\b|\bwithout\b|\b(?:look|review|analy[sz]e|go through|go over|talk)\b")
_AGAINST = _re(r"\b(?:play|against|versus|vs|face|challenge|fight|beat|rematch|game|try|take on)\b")
_ASKS_ABOUT = _re(r"^\W*(?:who|what|how|why|when|where|did|was|were|does|is|are|has|have you|tell me about)\b|\b(?:lost|won|played|beaten|beat me|last time|last game)\b")
_COLOUR = _re(r"\b(?:as|with|take|have|be|play|playing|i'm|want) (?:the )?(white|black)\b")
_LESSON = _re(r"\b(?:teach|coach|train) me(?: (?:something|chess|more|now|please|anything|a bit|a little|today))*\W*$|\blearn something\b|\b(?:a|the|my|next|first|another|start|have) lesson\b|^\W*lesson(?: please| now)?\W*$|\bready (?:to learn|for (?:a|the|my) lesson)\b")
_SOLVE = _re(rf"\b{_WANTS}\b[^.?!]*\b(?:puzzles?|positions?|exercises?|homework|tactics|practi[cs]e|drills?|train(?:ing)?|solve)\b|^\W*(?:just |maybe )?(?:(?:a few|some|a couple of|one or two|the) )?(?:puzzles?|positions?|exercises?|homework|tactics|practice)(?: (?:please|now|time|then))?\W*$|\b(?:do|solve|practi[cs]e) (?:some |a few |my |the |more )*(?:puzzles?|positions?|exercises?|homework|tactics|\w+)\W*$")
_REVIEW = _re(r"\b(?:look at|look over|go (?:through|over)|talk (?:about|through)|review|analy[sz]e|discuss|show me|see|back to)\b[^.?!]*\b(?:games?|match)\b|\bwhat (?:happened|went wrong) in\b[^.?!]*\bgame\b")
_GO_ON = _re(r"\b(?:continue|go on|resume|finish|carry on)\b[^.?!]*\b(?:game|match|where (?:we|i) (?:left|stopped))\b|^\W*(?:let's )?(?:continue|resume)\W*$")
_WHAT_NOW = _re(r"\bwhat (?:should|shall|can|could|do) (?:we|i|you) (?:do|start with|begin with|work on|practi[cs]e|learn|suggest|recommend|have for me|want (?:me )?to do)\b(?! (?:if|when|about|against|here|after|in ))|\bwhat(?:'s| is) (?:next|the plan|up next|on (?:the menu|today))\b|\bwhat now\b|\b(?:i have|i've got|i got|there(?:'s| is| are)) (?:only |just |about |like |maybe )*(?:\w+ )?(?:minutes|mins|an hour|half an hour|some time|a bit of time)\b|\bany (?:suggestions?|ideas)\b|\bsurprise me\b|\bi(?:'m| am) ready\W*$|\byou (?:choose|decide|pick)\b")
_BORED = _re(r"\b(?:i(?:'m| am)|feeling|this is) (?:so |a bit |a little |really |kinda |just )*(?:bored|boring)\b")
_HARDER = _re(r"\b(?:harder|tougher|stronger|more (?:difficult|challenging)|too easy|a (?:real )?challenge)\b")
_EASIER = _re(r"\b(?:easier|weaker|less difficult|too (?:hard|strong|difficult))\b")
_TROUBLE = _re(r"\bi (?:always |often |just |really |still )*(?:keep|always|often|constantly|never|can'?t|cannot|can not|tend to|struggle|have (?:trouble|problems?|a problem)|am (?:so |really |very )?(?:bad|terrible|awful|weak|poor))\b[^?]*$"
               r"|\bi'm (?:so |really |very )?(?:bad|terrible|awful|weak|poor) (?:at|with|in)\b[^?]*$|\bmy (?:biggest |main |worst )?(?:problem|weakness|trouble) is\b[^?]*$")
_OPPONENT = _re(r"\b(?:opponents?|players?|games?|somebody|someone|anyone|one|make (?:it|this)|he|she|they|it's|it is|want|give|like)\b")

def _person(said: str) -> str | None:
    low = said.lower()
    return next((p.id for p in EVERYONE.values() if re.search(rf"\b{re.escape(p.name.lower().removeprefix('the '))}\b", low)), None)


async def _wish(scene: Scene, said: str) -> bool:
    room, s = scene.room, scene.room.store
    foe = _person(said)
    if _REFUSES.search(said):
        return asked.free(scene) and await _not_that(scene, said, foe)
    wants_game = foe and _AGAINST.search(said) and not _ASKS_ABOUT.search(said) or _GAME.search(said) and not _NOT_A_GAME.search(said) and not _ASKS_ABOUT.search(said)
    step = 1 if _HARDER.search(said) else -1 if _EASIER.search(said) else 0
    if scene.name in ("lobby", "review", "game") and (weak := _TROUBLE.search(said)) and (skill := skills.named(weak[0])):
        return await asked.weakness(scene, skill, said, playing=scene.name == "game" and not asked.free(scene))
    if scene.name == "review" and not asked.free(scene) and not wants_game:
        return False
    if scene.name != "review" and not asked.free(scene):
        if scene.name != "game" or scene.lesson:
            return False
        if step and _OPPONENT.search(said) and not _ASKS_ABOUT.search(said):
            return await _step(scene, step, later=True)
        if wants_game and foe != scene.foe.id or _LESSON.search(said) and not re.search(r"\blast lesson\b", said, re.I) or _SOLVE.search(said) and not lookup.OPENS.match(said):
            return await _say(scene, "this_first")
        return False
    if step and _OPPONENT.search(said):
        return await _step(scene, step)
    if wants_game:
        colour = _COLOUR.search(said)
        await room.act("start_game", {"opponent": foe or (homework.owed(s) or today.near(room.rating)).id, **({"color": colour.group(1).lower()} if colour else {})})
        return True
    if _GO_ON.search(said) and (row := s.row("select id from games where result is null and lesson is null and moves != '[]' order by id desc limit 1")):
        await room.act("continue_game", {"game": row["id"]})
        return True
    if _REVIEW.search(said) and scene.name != "review" and not lookup.OPENS.match(said):
        return await _review(scene, foe)
    if _LESSON.search(said) and not re.search(r"\blast lesson\b", said, re.I):
        await room.act("start_lesson", {})
        return True
    if _SOLVE.search(said) and not lookup.OPENS.match(said):
        await room.act("start_cards", _which_positions(s, said))
        return True
    if (bored := _BORED.search(said)) or _WHAT_NOW.search(said):
        first = today.offers(s, room.rating)[0]
        room.offer = first["act"], first["args"]
        await asked.say(scene, "offer", f"{asked.line(scene, 'bored')} {first['say']}" if bored else first["say"])
        return True
    return False


async def _not_that(scene: Scene, said: str, foe: str | None) -> bool:
    """"I don't want to do the homework." Then something else."""
    room = scene.room
    if foe and _AGAINST.search(said):
        p = min((p for p in REGULARS if p.id != foe), key=lambda p: abs(p.rating - room.rating))
        kind, act, args = "somebody_else", "start_game", {"opponent": p.id}
    elif re.search(r"\b(?:puzzles?|positions?|exercises?|homework|tactics|lessons?|learn\w*|stud\w+|practi[cs]e)\b", said, re.I):
        p = today.near(room.rating)
        kind, act, args = "rather_play", "start_game", {"opponent": p.id}
    elif re.search(r"\b(?:games?|play)\b", said, re.I):
        p, kind, act, args = None, "rather_solve", "start_cards", _which_positions(room.store, "")
    else:
        return False
    room.offer = act, args
    return await _say(scene, kind, "offer", **({"who": p.name, "rating": str(p.rating)} if p else {}))


def _which_positions(s, said: str) -> dict:
    """The theme they name. Otherwise what is waiting, and when nothing is, what they need most."""
    if (skill := skills.named(said)) and plan.materials(skill):
        return {"skill": skill}
    if cards.waiting(s) or (task := today.homework_now(s)) and task["kind"] == "positions" and task["done"] < task["target"]:
        return {}
    goal = plan.next_goal(s).skill
    return {"skill": goal if plan.materials(goal) else "loose"}


async def _review(scene: Scene, foe: str | None) -> bool:
    row = scene.room.store.row("select id from games where result in ('won', 'lost', 'drawn') and moves != '[]' and (? is null or foe = ?) order by id desc limit 1", foe, foe)
    if not row:
        return await _say(scene, "nothing_to_review")
    await scene.room.act("start_review", {"game": row["id"]})
    return True


async def _step(scene: Scene, step: int, later: bool = False) -> bool:
    """Somebody stronger or weaker than the last one, and never further away than the next in the club."""
    s = scene.room.store
    last = s.value("select foe from games where lesson is null and moves != '[]' order by id desc limit 1")
    at = EVERYONE[last].rating if last in EVERYONE and EVERYONE[last].rating else scene.room.rating
    others = sorted((p for p in REGULARS if (p.rating - at) * step > 0), key=lambda p: abs(p.rating - at))
    p = others[0] if others else (REGULARS[-1] if step > 0 else REGULARS[0])
    if later:
        return await _say(scene, "harder_later" if step > 0 else "easier_later", "offer", who=p.name, rating=str(p.rating)) if others else False
    scene.room.offer = "start_game", {"opponent": p.id}
    return await _say(scene, ("harder" if step > 0 else "easier") if others else ("hardest" if step > 0 else "easiest"), "offer", who=p.name, rating=str(p.rating))


# -- the board and the rules ----------------------------------------------------------------------------------------------------

_KIND = r"(queen|rook|bishop|knight|horse|pawn)"
_WORTH = _re(rf"\bhow (?:much|many points) (?:is|are|does|do) (?:a |an |the |my |his )?{_KIND}s? (?:worth|count|cost|have)\b|\bwhat(?:'s| is) (?:a |the )?(?:worth|value) of (?:a |the )?{_KIND}\b|\bwhat(?:'s| is) (?:a |the )?{_KIND} worth\b")
_POINTS = {"queen": "nine pawns", "rook": "five pawns", "bishop": "three pawns", "knight": "three pawns", "pawn": "one point, and everything else is measured in it"}


# "What is a fork?" The definition is written by hand. "What is a good plan here?" is another matter.
_WHAT_IS = _re(r"^\W*(?:(?:and|so|ok|okay|but|maren|sorry|hey|please|wait|hm+|um+)\W+)*(?:what(?:'s| is| are| does| do)|explain|define|(?:can|could|will|would) you (?:please )?(?:explain|(?:teach|show|tell) me(?: about)?)|(?:teach|show|tell) me(?: about)?|what do you mean by|what is meant by)\b(?P<topic>[\w' -]{2,40})\W*$")
_HERE = _re(r"\b(?:here|now|my|his|her|their|your|this|that|best|good|better|next|right|i|he|she|you|we|it)\b")


async def _look(scene: Scene, said: str) -> bool:
    """A question that a look at the board settles. What they are to find by themselves is not told."""
    if len(said.split()) > 14:
        return False
    if not scene.on_board:
        return lookup.about_a_game(said) and await _no_board(scene)
    if scene.name == "moment" and scene.stage in ("ask", "probe", "split", "why") and not (lookup.OPENS.match(said) and lookup.INVERTED.search(said)):
        return False  # she has asked them something, and this may well be the answer
    board, names = scene.view().board, scene.names
    if _MY_KING.search(said) and not board.is_check() and (king := board.king(names.you)) is not None:
        await asked.say(scene, "looked", hearsay.king(board, king, names), cues=[ring((king,))])
        return True
    found = lookup.look_up(said, board, names)
    if found is None:
        return await _statement(scene, said)
    await scene.prepare()
    known, secret = scene.held_back()
    if given_away(found.text, names, board, None, known, secret):
        if scene.name == "moment" and scene.stage == "hint" and (named := answers.parts(scene.v, said)).striker and named.targets:  # also when it stands on another square than they think
            return False  # "his bishop can just take my knight, can't it?" They have found it, and a yes is what they need
        return await _say(scene, "find_out", "looked")
    await asked.say(scene, "looked", found.text, cues=[*(arrow(a, b) for a, b in found.arrows), *([ring(found.squares)] if found.squares else [])])
    return True


async def _no_board(scene: Scene) -> bool:
    """"Can he take my bishop?", asked in the lobby. There is no bishop, but there may be a game they mean."""
    row = scene.room.store.row("select id from games where result in ('won', 'lost', 'drawn') and lesson is null and moves != '[]' order by id desc limit 1")
    if row:
        scene.room.offer = "start_review", {"game": row["id"]}
    return await _say(scene, "no_board" if row else "no_board_yet", "answer")


# "What do the red stripes on d5 and d6 mean?" That is her own drawing.
_DRAWN = _re(r"\b(?:arrows?|strip(?:es?|ed)|hatch\w*|shad(?:ed|ing)|red (?:lines?|squares?|marks?|thing|area|stuff)|(?:lines?|squares?) (?:in |that (?:is|are) )?red|highlight\w*|marked squares?|markings?)\b")


async def _drawing(scene: Scene, said: str) -> bool:
    """What the marks on the board are for, and what these ones say."""
    if scene.name != "game" or not _DRAWN.search(said) or not lookup.QUESTION.search(said):
        return False
    marks, names, board = scene.overlays(), scene.names, scene.view().board
    parts = []
    if marks["threats"] and not re.search(r"strip|hatch|shad|square", said, re.I):
        a, b = (chess.parse_square(marks["threats"][0][k]) for k in ("from", "to"))
        parts.append(f"{names.owner(not names.you).capitalize() if names.foe == 'your opponent' else names.owner(not names.you)} {chess.piece_name(board.piece_type_at(a))} on {chess.square_name(a)} can take your {chess.piece_name(board.piece_type_at(b))} on {chess.square_name(b)}, and that would cost you something. That is the arrow.")
    elif marks["weak"]:
        where = words.join(marks["weak"])
        parts.append(f"{where[0].upper()}{where[1:]} {'is a weak square' if len(marks['weak']) == 1 else 'are weak squares'}: none of your pawns can protect {'it' if len(marks['weak']) == 1 else 'them'} any more, and {names.foe} can put a piece there.")
    text = " ".join([*parts, asked.line(scene, "drawing_fades" if parts else "drawing")])
    await asked.say(scene, "looked", text)
    return True


_MAY_I = _re(r"^\W*(?:(?:so|and|ok|okay|but|maren|hm+|um+|wait)\W+)*(?:can|could|may) i (?:\w+ )?(?:take|capture|play|move|go|put|win|grab|push|bring)\b")


async def _statement(scene: Scene, said: str) -> bool:
    """"Is my knight pinned?" In a game nothing is held back, so what the board says can be said straight away."""
    if scene.name not in ("game", "review") or not lookup.OPENS.match(said):
        return False
    if scene.name == "game" and _MAY_I.search(said) and words.definite(words.moves_in(said, [scene.view().board], scene.names), scene.view().board, foe=False):
        return False  # "can I take on e5?" A yes would sound like advice. They are thinking aloud
    h = hearsay.weigh(said, [scene.view().board], scene.names, next(iter(scene.room.store.recent(n=1)), ""))
    if not h or not h.asked:
        return False
    text, cues = talk.weighed(scene, h)
    await asked.say(scene, "weighed", text, cues=cues)
    return True


async def _rule(scene: Scene, said: str) -> bool:
    if not lookup.QUESTION.search(said):
        return False
    if m := _WORTH.search(said):
        n = _POINTS[next(g for g in m.groups() if g).lower().replace("horse", "knight")]
        return await _say(scene, "piece_worth", "answer", n=n)
    if scene.name == "moment" and scene.stage == "hint" and answers.PERHAPS.search(said):  # "maybe pushing the pawn?" is a guess
        return False
    entry = next(iter(glossary.find(said, 1)), None)
    scene.room.explained = entry or scene.room.explained
    general = (m := _WHAT_IS.search(said)) and not _HERE.search(m["topic"])
    if entry and (entry.exact or general and not entry.more) and not words.read_squares(said):
        await asked.say(scene, "answer", scene.room.pick((entry.text, *entry.ways)))
        return True
    return False
