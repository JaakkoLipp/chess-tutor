"""Maren without a language model: lines written by hand, filled in by code.

They are used when there is no model, when it is slow, or when what it wrote did not pass the checks twice. So they have to
sound like her too. Placeholders: {Move} and {move} in words, {piece}, {foe}, {he}, {him}, {his}.
"""

LINES: dict[str, tuple[str, ...]] = {
    "ask": (
        "{Move}. What did you want from it?",
        "Before {foe} answers: what was the idea behind {move}?",
        "Tell me about {move}. How did you get there?",
        "What were you looking at when you picked up the {piece}?",
        "Which other move was in the running, and why did this one win?",
        "Walk me through it, from the first thing that caught your eye.",
        "If everything goes your way, what happens next?",
        "From one to ten, how sure are you about {move}? And what are the missing points?",
        "What can the {piece} do now that it could not do before?",
        "What do you expect {foe} to play now?",
        "I would like to hear the thinking before {foe} answers. Why there?",
        "Were you busy with your side of the board or with {foe}'s?",
    ),
    "again": (
        "The board is back where it was. Your move.",
        "Same position, fresh eyes. You are to move.",
        "I have put the pieces back. Choose again.",
        "There. As if nothing had happened. What do you play?",
        "Back to where you had the choice. Take the time you need.",
        "It is your turn again, one move earlier.",
    ),
    "takeback": (
        "Taken back. First tell me, or yourself, what {foe} would like to do here. Then move.",
        "Gone. Before the next one: what is {foe} up to?",
        "The pieces are back. Look at {his} side first this time, then at yours.",
        "Done. One look at every piece {he} could move, then choose.",
    ),
    "found": (
        "Yes. That is what {he} had.",
        "That is the one I meant.",
        "You have it.",
        "There it is.",
    ),
    "resume": (
        "Then we play on. I have written it down for later.",
        "Fine by me. We will come back to it afterwards.",
        "On we go. It stays in my notebook until the game is over.",
        "Your game. We talk about it later.",
    ),
    "not_that": (
        "That can be played, but it does not hurt you. Keep looking.",
        "{He} could do that, and you would be fine. There is something else.",
        "You survive that one easily. Something else on the board does not let you go so lightly.",
    ),
    "stuck": (
        "Then we take it more slowly.",
        "No hurry. One thing at a time.",
        "Let me make it smaller.",
    ),
    "care": (
        "Leave the pieces alone for a moment. The clock is not running.",
        "We can stop here, or do one easy thing and then stop. You choose.",
        "Lean back. The position will still be there in a minute.",
    ),
    "goal": (
        "Written down. I will hold you to it, gently.",
        "That goes on the first page of my notebook.",
        "Good to know what we are working for. It is in the notebook.",
    ),
    "quiet": (
        "I can do that. I will only speak up when it matters.",
        "Quiet it is.",
    ),
    "chat": (
        "Mm. And what does the board say?",
        "Tell me more about that after the game.",
        "I will think about that one.",
    ),
    "why": (
        "What did you look at this time that you had not looked at before?",
        "Same board, another move. Where did your eyes go?",
        "How did you find it?",
        "What made you play this one?",
        "Say it in a sentence: what was different in your head just now?",
        "And what were you checking before you let go of the piece?",
        "Which question did you ask yourself this time?",
    ),
    "kept": (
        "That goes into the notebook, in your words.",
        "I have written that down exactly as you said it.",
        "Keep that sentence. I have.",
        "It stands there now as you said it, word for word.",
        "That one gets a line of its own in the notebook.",
    ),
    "insists": (
        "The same one. What do you see in it that I do not?",
        "You trust it, then. What is your answer to the best reply {foe} has?",
        "Twice the same move. Convince me.",
        "It is your game, and you may keep it. Tell me what you are counting on.",
    ),
    "point": (
        "What can get at this?",
        "Look here. Who can reach it?",
        "Something can come to this. What?",
        "Start from the ring and look outwards.",
    ),
    "split": (
        "Had you seen that and let it go, or is it news to you?",
        "Did it cross your mind, or never?",
        "Seen and waved off, or not seen at all?",
        "Was that on your list, or is it a surprise?",
    ),
    "unsure": (
        "Say that once more, in other words?",
        "I did not catch what you mean. Which piece are you talking about?",
        "Point at it for me: which square?",
    ),
}


def lines(kind: str, **words: str) -> tuple[str, ...]:
    words |= {k[:1].upper() + k[1:]: v[:1].upper() + v[1:] for k, v in list(words.items())}
    return tuple(t.format(**words) for t in LINES[kind])
