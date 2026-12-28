"""Maren without a language model: lines written by hand, filled in by code.

Some moments never need a model: the pieces are back, your sentence is in the notebook. Those lines come from here at once.
The others are used when there is no model, when it is slow, or when what it wrote did not pass the checks twice. So they
have to sound like her too. Placeholders: {Move} and {move} in words, {piece}, {foe}, {he}, {him}, {his}.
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
        "From one to ten, how sure are you about {move}? And what would make it a ten?",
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
        "One step back. What would you like instead?",
        "Here is the moment before it happened. Go ahead.",
        "The pieces have walked home. You choose.",
        "Everything is where it was a minute ago, except you know more now.",
        "Back at the crossing. Which way this time?",
        "That is the nice thing about practice: you get this move twice.",
        "Rewound. What now?",
        "In a tournament they would not allow this. Here you may.",
        "And now with that in mind, your move.",
        "The clock is not running. Find yourself another one.",
        "So. What does the position ask for, now that you know?",
        "You have the choice back. Use it.",
        "Once more, from before you touched anything.",
    ),
    "takeback": (
        "Taken back. First tell me, or yourself, what {foe} would like to do here. Then move.",
        "Gone. Before the next one: what is {foe} up to?",
        "The pieces are back. Look at {his} side first this time, then at yours.",
        "Done. One look at every piece {he} could move, then choose.",
        "It never happened. Now sit in {foe}'s chair for a moment before you move.",
        "As you like. This time, start with what {he} wants.",
        "Back it goes. Two looks, please: {his} pieces, then yours.",
        "What would {foe} play here, if it were {his} turn right now? Answer that first, then move.",
        "The move is off the board. Which of {his} pieces is looking your way?",
        "Consider it unplayed. Go once around the board from {foe}'s side before you choose.",
    ),
    "found": (
        "Yes. That is what {he} had.",
        "That is the one I meant.",
        "You have it.",
        "There it is.",
        "Yes, that one.",
        "That is what I was looking at too.",
        "Found.",
        "And there is the answer.",
    ),
    "resume": (
        "Then we play on. I have written it down for later.",
        "Fine by me. We will come back to it afterwards.",
        "On we go. It stays in my notebook until the game is over.",
        "Your game. We talk about it later.",
        "As you wish. I can wait.",
        "Then it stands. I am curious how it goes.",
        "Play on, then. I have put a small cross on the page.",
        "It stays. Remind me afterwards, or I will remind you.",
        "You are the one playing. Go on.",
        "Your move, your story. We will read it together at the end.",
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
        "Which question did you ask yourself before this one?",
        "What was different in your head this time?",
        "What made you let go of the other move?",
        "How would you catch that next time, without me sitting here?",
        "What did you check before your hand let go?",
        "Where did you look first this time?",
        "What does this one do that the other one did not?",
        "If a friend were about to play the first move, what would you tell them to check?",
        "One sentence for the notebook: what will you look for next time?",
    ),
    "kept": (
        "I am writing that down exactly as you said it.",
        "That goes into the notebook, in your words.",
        "Keep that sentence. I have.",
        "Got it, word for word. It will come up again.",
        "Your sentence, my pencil. Done.",
        "That is on paper now. I will ask you about it one of these days.",
        "Written down, with today's date next to it.",
        "I could not have put it that way for you. It is in the notebook.",
        "That one is yours, so I have put your name on it.",
        "Down it goes. Next time you can read it to me.",
        "I have a page for sentences like that. It is on it now.",
        "In the notebook. You will meet it again.",
        "That is worth more coming from you than from me. Noted.",
        "It is in the book, under today.",
        "Noted. We will see whether it survives the next game.",
        "One day I will quote that back to you.",
        "I wrote it the way you said it, commas and all.",
        "On the page it goes. Now let us see it at work.",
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

# The plain word at the start of the first hint: that it fails, not why. All of them say the same thing.
COST = ("That move costs you something.", "That move has a price.", "That one gives something away.", "There is a hole in that move.", "That move does not hold.", "That one lets something through.",
        "Something goes wrong after that move.", "That move leaves a door open.", "You pay for that move.")
MISSED = ("You had something better than that.", "You walked past something there.", "There was more in that position than you took.", "The position had more to offer you.", "Something was lying there for you.")
FATAL = ("That move loses the game.", "After that move the game is over.", "That one ends the game, and not in your favour.", "You do not survive that move.")
MOMENTS = ("{n} from this game {is_are} in the notebook.", "I wrote down {n} while you played.", "{n} in it {is_are} worth a second look.", "There {is_are} {n} I would like to go back to.", "{n} made me pick up the pencil.")


def moments(n: int, number: str, rng) -> str:
    """How many moments of a finished game there are to talk about."""
    what = f"{number} moment{'' if n == 1 else 's'}"
    text = rng.choice(MOMENTS).format(n=what, is_are="is" if n == 1 else "are")
    return text[:1].upper() + text[1:]


def lines(kind: str, **words: str) -> tuple[str, ...]:
    words |= {k[:1].upper() + k[1:]: v[:1].upper() + v[1:] for k, v in list(words.items())}
    return tuple(t.format(**words) for t in LINES[kind])
