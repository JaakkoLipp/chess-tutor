"""Maren without a language model: lines written by hand, filled in by code.

Some moments never need a model: the pieces are back, your sentence is in the notebook. Those lines come from here at once.
The others are used when there is no model, when it is slow, or when what it wrote did not pass the checks twice. So they
have to sound like her too. Placeholders: {Move} and {move} in words, {piece}, {foe}, {he}, {him}, {his}.
"""

from __future__ import annotations

import re

LINES: dict[str, tuple[str, ...]] = {
    "ask": (
        "{Move}. What did you want from it?",
        "Before {foe} answers: what was the idea behind {move}?",
        "{Move}. How did you get there?",
        "What were you looking at when you picked up the {piece}?",
        "Which other move was in the running, and why did this one win?",
        "Can you walk me through it, from the first thing that caught your eye?",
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
        "Yes.",
        "That is the one.",
        "You have it.",
        "There it is.",
        "Yes, that one.",
        "That is what I was looking at too.",
        "Found.",
        "And there is the answer.",
        "Quite so.",
        "That is it, on the board.",
        "Mm. That one.",
        "Now you see what I saw.",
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
    "harmless": (  # they show a move of the opponent that does nothing
        "{That}, and it does not hurt you. Keep looking.",
        "{He} could do that, and you would be fine. There is something else.",
        "You survive that one easily. Something else on the board does not let you go so lightly.",
        "{That}, and you are still standing. Look for one that knocks you over.",
        "If {he} plays that, you may breathe out. What would make you hold your breath?",
        "That one you could live with. Go on looking.",
    ),
    "harmless_because": (  # the same, when there is a plain reason
        "{That}? {Why} Go on looking.",
        "{That} is not it. {Why}",
        "Look again at that square. {Why} So it must be something else.",
        "{Why} So that one does not worry me. What else is there?",
        "Not that one. {Why}",
    ),
    "weaker": (  # they show a move that hurts a little, but it is not the one
        "{That}, and you would not like it. But {he} has something stronger.",
        "That one stings. There is another one that bites.",
        "That would annoy you. Now look for the move that would keep you awake.",
        "You are on to something with that, only {he} can do better still.",
        "That is one of {his} good moves. It is not the best one.",
    ),
    "simple": (  # the student's own position, with fewer pieces
        "I have taken away everything that does not matter here. {Who} to move: which move is it?",
        "Fewer pieces, same thing. What is the move for {who}?",
        "I have swept the board a little. {Who} to move.",
        "This is what is left when the noise is gone. Which move does {who} have?",
        "The same position, with the crowd sent home. {Who} to move. What is it?",
    ),
    "simple_yours": (
        "I have taken away everything that does not matter here. You are to move: which move is it?",
        "Fewer pieces, same thing. What do you have here?",
        "I have swept the board a little. It is your move.",
        "This is what is left when the noise is gone. Which move is in there for you?",
        "The same position, with the crowd sent home. What do you play?",
    ),
    "example": (  # a small position of her own with the same idea
        "This one is mine, not from your game. Same idea, fewer pieces. {Who} to move.",
        "Here is a small one from my drawer. The idea is the same. What is the move for {who}?",
        "Leave your game for a minute. In this little one, find the move for {who}.",
        "I use this one to show the idea without the furniture. {Who} to move.",
    ),
    "example_yours": (
        "This one is mine, not from your game. Same idea, fewer pieces. You are to move.",
        "Here is a small one from my drawer. The idea is the same. What do you play?",
        "Leave your game for a minute. In this little one, find your move.",
        "I use this one to show the idea without the furniture. Your move.",
    ),
    "simple_found": (
        "That is it, in small. Here is your own position again. Where is the same thing in it?",
        "Yes. Now with all the pieces back: can you see it here too?",
        "That is the idea. The full board is back. Find it once more.",
        "The same thing is hiding in this one. Go and get it.",
        "Now you have seen it bare. Look for it with its coat on.",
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
        "What told you that this one is safe?",
        "Before you play the next one: what did you do differently here?",
        "And how did you come by this one?",
        "What do you know now that you did not know two minutes ago?",
        "Tell me how you checked it.",
        "Put it in your own words: why this one and not the first?",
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
    "goodbye": (
        "Off you go.",
        "Until then.",
        "Now put the kettle on.",
        "That is enough for one day.",
        "See you across the board.",
        "Mind the step on your way out.",
        "I will put the pieces away.",
        "Go and do something else for a while. It sinks in better that way.",
        "The chair is yours whenever you come back.",
        "I am here most evenings.",
    ),
    "lend": (
        "Then take mine until you have a better one. {Habit}",
        "I will lend you a sentence. {Habit}",
        "No sentence yet? That is no shame. Here is an old one of mine. {Habit}",
        "Borrow this one for a week. {Habit}",
        "I will write one down for you, in pencil. {Habit}",
    ),
    # They have a part of the answer. She says which part is right, and asks for the rest.
    "half_target": (
        "Your {piece}, yes.", "Yes, it is about the {piece}.", "The {piece} is the right place to look.", "The {piece}, that is the one I am looking at too.",
        "You are looking at the right piece.", "Right, the {piece}.", "The {piece} it is.", "Yes. Your {piece}.",
    ),
    "half_striker": (
        "The {piece}, yes.", "The {piece} is the one to watch.", "Right piece.", "Yes, {foe}'s {piece}.", "That is the piece that does it.", "The {piece} it is.",
    ),
    "half_pair": (
        "The {piece} is one half of it.", "Your {piece}, yes, and it is not alone.", "That is one of them.", "The {piece}, and something else besides.", "One target found, your {piece}.",
    ),
    "not_it": ("Not the {piece}.", "The {piece} is not it.", "It is not about the {piece}.", "Look past the {piece}.", "No, something other than the {piece}.", "The {piece} has no part in it."),
    "who_takes": (
        "Who gets to it?", "Which of {his} pieces can reach it?", "Now find the one that takes it.", "Who is looking at it from the other side?", "How does {he} get at it?", "And who takes it?", "What does {foe} take it with?",
    ),
    "which_move": (
        "What does {foe} play?", "Which move gets at it?", "How does {he} get there?", "Now the move itself.", "What would you play if you were {foe}?",
    ),
    "where_to": (
        "Where does it go?", "What is it after?", "And what does it want?", "What can it reach from there?", "Now find its square.", "What does it do next?",
    ),
    "what_else": (
        "What else does the same move touch?", "And the other one?", "What stands on the other end?", "Which of your pieces is in it as well?", "What is the second thing?",
    ),
    "barred": (
        "The {piece} looks at it, but it may not go there: {because}.", "The {piece} would like to, but it may not: {because}.", "It looks as if the {piece} could. It may not: {because}.", "Not the {piece}: {because}.",
    ),
    "barred_too": (
        "Not the {piece}, by the way: {because}.", "The {piece} could not have done it: {because}.", "The {piece} is out of it, though: {because}.", "As for the {piece}: {because}, so it may not.",
    ),
    "who_else": ("Who else is there?", "So who does it?", "Look for another one.", "Who has no such trouble?", "Then it must be another piece. Which one?"),
    # -- after the game
    "won": ("You won, by {how}.", "{How}. That one is yours.", "That is {how}, and the game is yours.", "{How}, and the point goes to you.", "{How}! Shake hands with {foe}.", "{How}. {foe} will want another one.", "One for you, by {how}.", "And that is {how}. You win."),
    "won_resigned": ("{foe} has had enough. The game is yours.", "{foe} resigned. You won.", "{foe} turns the king over. That one is yours.", "{foe} gives up. One for you.", "No more moves from {foe}. You win.", "{foe} offers a hand. You have won."),
    "lost": ("{foe} won, by {how}.", "{How}. That one goes to {foe}.", "That is {how}, and the point is {foe}'s.", "{foe} takes this one, by {how}.", "{How}. {foe} wins.", "It ends with {how}, and {foe} has the point.", "One for {foe}, by {how}."),
    "lost_resigned": ("You resigned, so the point goes to {foe}.", "Your king is on its side. {foe} takes this one.", "You gave it up. That one is {foe}'s.", "All right. {foe} wins this one.", "Fair enough. One for {foe}.", "You have seen enough, then. {foe} gets the point.", "Resigning is allowed. {foe} wins.", "Good, we stop here. The point is {foe}'s."),
    "drawn": ("A draw: {how}.", "{How}. Half a point each.", "Nobody won this one: {how}.", "It ends in {how}. A draw.", "{How}, and you share the point."),
    "shall_we": ("Shall we look at {them}?", "Sit with me for a few minutes?", "Shall I show you?", "Do you want to go back to {them} now?", "Shall we, while it is fresh?", "Have you got a few minutes for {them}?", "Now, or after a cup of coffee?", "Come, before you forget what you were thinking.", "Are you still fresh enough for {them}?", "It will not take long. Shall we?"),
    "no_notes": ("My pencil stayed on the table.", "I have no notes on this one.", "Nothing in it that I would have stopped you for.", "I wrote nothing down. That is rare."),
    "talked": (  # the only moment in it has been talked about while they played
        "What there was to say about it, we have said.", "We have talked about the one thing that mattered.", "There is nothing left on my list. We did that while you played.", "The rest of it I can leave alone.",
        "We have been through the moment that counted.", "Nothing else in it that I would stop for.",
    ),
    "where_turned": (
        "Before I show you mine: where did it turn, as you saw it?",
        "Which of your moves would you like to have back?",
        "Which move are you least sure about, now that it is over?",
        "Where was it hardest to find a move?",
        "If you could look at one position again, which one?",
        "Where did you feel the game slip or tilt, one way or the other?",
        "Which moment is still in your head?",
    ),
    "leave_it": ("Then we leave that one.", "It stays in the notebook. You will meet it again.", "Another day, then.", "We can come back to it.", "Fine, it will keep."),
    "illegal": ("That move is not possible: {why}.", "The rules say no: {why}.", "It would be nice, but it is not allowed: {why}.", "That one does not work, by the rules: {why}."),
    "mine_too": ("That is one of mine too.", "We stopped at the same place, you and I.", "That one is in my notes as well.", "I have a cross next to that one. Come.", "Then we start there. I had it on my list."),
    "others": ("I stopped somewhere else. Come and look.", "Mine is another one.", "My pencil was on a different move.", "Keep that. I will show you where I stopped.", "I have a different one. Look at this."),
    "review_end": ("That is enough for one game.", "So much for that one.", "Into the folder with it.", "That game has told us what it had to tell.", "Enough. The board would like a rest.", "That was the last one I had.", "And with that I put the pencil down."),
    "good_move": (
        "One more, and this one is for you: your move {n}, {move}. The position needed exactly that.", "I also wrote down a good one: your move {n}, {move}. Nothing else would have done.",
        "Before you go: your move {n}, {move}, was the one that mattered.", "And your move {n}, {move}, has a circle round it. It was the move.",
    ),
    "takeaway": ("What you said yourself is what I would keep: \"{words}\"", "Your own sentence for the way home: \"{words}\"", "I will leave you with your own words: \"{words}\""),
    "then": (  # the opponent does it all the same
        "Suppose {he} does. What is your answer?",
        "Let {him}. What do you play then?",
        "So {he} does it anyway. And now?",
        "Say {he} tries. What have you got ready?",
        "If {he} goes ahead, what is waiting for {him}?",
        "I will play it for {him}. Your move.",
        "Why does that not work for {him} any more? Show me.",
        "Then it had better cost {him} something. What?",
    ),
    "aloud": (  # they tell her a plan before they play it; the answer never says whether it is good
        "And then? What does {foe} play?",
        "Follow it one move further. What does {he} do?",
        "Keep thinking out loud. Whose turn is it after that, and what would {he} do with it?",
        "That is your half of the story. What is {foe}'s half?",
        "Go on to the next move, {his} one.",
        "Before you play it: what can {foe} do at once?",
        "Look at the whole board once more with that move already played. What do you see?",
        "And if {he} does not go along with it?",
    ),
    "insists": (
        "The same one. What do you see in it that I do not?",
        "You trust it, then. What is your answer to the best reply {foe} has?",
        "Twice the same move. Convince me.",
        "It is your game, and you may keep it. Tell me what you are counting on.",
        "You are fond of that one. What does it do that I am not seeing?",
        "Again. Then you must know something. What is it?",
    ),
    "alone": (  # earned: solved with one general hint
        "That was you, not me.",
        "I only pointed at the board. You found it.",
        "One small push was enough for that.",
        "You did the looking there. I noticed.",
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
        "Did you see that reply before you moved, or only now?",
        "Be honest with me: had you looked at that one?",
        "Had that move been in your head at all?",
        "When you let go of the piece, did you know about that reply?",
    ),
    "named": (  # what went wrong in their head the first time, after they have explained the better move
        "The first time, {about}",
        "And the first move? {About}",
        "The first one I call {family}: {about}",
        "And the first one? {Family}. {About}",
        "And how the other one came about: {about}",
        "Next to the first move I wrote: {family}. {About}",
    ),
    "still": (  # what they looked at the second time is what they looked at the first time
        "That is where you looked the first time as well. {Habit}",
        "Those are still your own plans talking. {Habit}",
        "Now you have told me about your side again. {Habit}",
        "That explains why you like it, not why it is safe. {Habit}",
    ),
    "quiet_solved": (
        "Nothing to find in this one, and you did not invent anything.",
        "A quiet position and a quiet move. That is all it wanted.",
        "There was no trick here. Knowing that is part of the job.",
        "Nothing was going on. You left it at that.",
        "No fireworks in this one. A sound move is the answer.",
        "This one was empty. You moved on without breaking anything.",
        "Calm on both sides. Your move keeps it so.",
        "There was nothing here to win, and nothing to fear.",
        "I put this one in to see whether you would chase ghosts. You did not.",
    ),
    "as_good": (
        "That is another way, and it is just as good.",
        "Not the one in my book, but it does the same.",
        "Your road, same village.",
        "There was more than one good move here. That is one of them.",
        "I had another one in mind. Yours is as good.",
    ),
    "look_again": (
        "The pieces are back. Look again.",
        "Back it goes. What else is there?",
        "Take it back and look once more.",
        "As before, then. Another idea?",
        "Same position. Another try.",
        "That was not it. The board is yours again.",
        "Leave that one. What else do you see?",
        "Once more, a little slower.",
        "There is another move in there.",
    ),
    "safe": (
        "That holds.",
        "That stands.",
        "Nothing wrong with that one.",
        "This one stays on the board.",
        "I have nothing against that.",
        "That one is sound.",
    ),
    "unsure": (
        "Say that once more, in other words?",
        "I did not catch what you mean. Which piece are you talking about?",
        "Point at it for me: which square?",
    ),
}

# The plain word at the start of the first hint: that it fails, not why. All of them say the same thing.
COST = ("That move costs you something.", "That move has a price.", "That one gives something away.", "There is a hole in that move.", "That move does not hold.", "That one lets something through.",
        "Something goes wrong after that move.", "That move leaves a door open.", "You pay for that move.", "That move does not work.", "This one has a snag.", "That one comes apart.",
        "There is a price on that move, and it is not small.", "That move has a leak.", "I would not let that one stand.", "That one does not survive a second look.")
MISSED = ("You had something better than that.", "You walked past something there.", "There was more in that position than you took.", "The position had more to offer you.", "Something was lying there for you.",
          "You left something on the table.", "There was a better move there, and it was yours.", "That was not all you had.", "The board had a present for you, and you stepped over it.")
# Nothing falls: a mistake without a tactic. What the opponent gets out of it, or what the student could have done instead.
UNEASY = ("Your position is worse after that move than before it.", "That move gives something away, and it is not a piece.", "Look at what that move allows.", "That one makes your life harder than it has to be.", "The board was kinder to you one move ago.",
          "That move has a price, though you cannot count it in pieces.", "It is legal and it is not a disaster. It still costs you something.")
UNUSED = ("There was a better way to spend that move.", "That was a move you could have used for something else.", "You had one move, and there was more to be had for it.", "That move does little for you. Another one did more.",
          "Your position asked for something else.", "A move is a small thing to own. You could have got more for this one.")
FATAL = ("That move loses the game.", "After that move the game is over.", "That one ends the game, and not in your favour.", "You do not survive that move.", "That is the end of the game, if it stands.", "After that one there is no next move.")
AS_WELL = ("This one has a hole too.", "That does not hold either.", "Another hole, in another place.", "This one fails as well.", "Same trouble, different move.", "That one has a price of its own.")
SHARE = ("{Share} of the players at your level choose it too.", "You are in company: {share} of the players at your level play the same.", "{Share} of the players at your level would have done the same.")

# How she connects a mistake with an old one. The end of the sentence comes from the stored row (memory.happened).
CONNECT = (
    "It is the same kind of thing as {when}, against {foe}: {what}.",
    "We have met this before. {When}, against {foe}, {what}.",
    "It has a relative in my notebook. {When}, against {foe}, {what}.",
    "I have a page on this one. {When}, against {foe}, {what}.",
    "Same shape as {when}, against {foe}: {what}.",
    "You know this one. {When} it was {foe}, and {what}.",
    "It is an old acquaintance: {when}, against {foe}, {what}.",
    "{When}, against {foe}, {what}. Here it is again, in other clothes.",
    "Turn back a page with me: {when}, against {foe}, {what}.",
)
# The word at the end of "why not this move?".
THAT_IS_WHY = ("That is why not.", "That is the price of it.", "So the move costs you something.", "There you have your answer.", "And that is the trouble with it.", "Not worth it.")
BEST = ("I know nothing better here.", "That is the best there is.", "If you had played that, I would have stayed in my chair.", "There is nothing better on the board.")
PLAYABLE = ("You can play that.", "Nothing bad comes of it.", "That holds.", "It can be played.", "That is a sound move.", "I would not have stopped you for that one.")
SLOWLY = ("Nothing falls off the board, but your position gets worse, slowly.", "It loses nothing you could count. You would still be worse off than now.", "No piece is lost. It just makes your life harder.")
WALKS_PAST = ("It can be played, but you had something better.", "Nothing happens to you. You only leave something better lying there.", "It is not punished. It just is not the most you can get here.")

# Said when they get one of their own old mistakes right.
REDEEMED = (
    "This one got you {when}, against {foe}. Not today.",
    "{When}, against {foe}, you walked into it. This time you did not.",
    "You owed yourself that one since {foe}.",
    "That is the one from {foe}. Settled.",
    "{Foe} would not get away with it a second time.",
    "I can put a line through that one in the notebook.",
    "{When} it cost you something, against {foe}. Now it did not.",
)
FAMILY = {"missed_threat": "a missed threat", "wrong_calculation": "a slip in the calculation", "bad_plan": "a plan that did not fit", "rushed_move": "a rushed move"}
MOMENTS = ("{n} from this game {is_are} in the notebook.", "I wrote down {n} while you played.", "{n} in it {is_are} worth a second look.", "There {is_are} {n} I would like to go back to.", "{n} made me pick up the pencil.",
           "I have {n} on my list.", "There {is_are} {n} in it that you can learn from.", "{n} stayed with me.", "I put a cross next to {n}.", "{n} {is_are} still on my mind.", "I would like to ask you about {n}.")


def moments(n: int, number: str, recent: list[str], rng) -> str:
    """How many moments of a finished game there are to talk about."""
    what = f"{number} moment{'' if n == 1 else 's'}"
    text = pick([t.format(n=what, is_are="is" if n == 1 else "are") for t in MOMENTS], recent, rng)
    return text[:1].upper() + text[1:]


def pick(options, recent: list[str], rng) -> str:
    """One of these, preferably one she has not used lately."""
    heard = " ".join(recent)
    return rng.choice([o for o in options if o not in heard] or list(options))


def connect(m, rng, last: list[str] = ()) -> str:
    """The sentence that ties this moment to an old one. Everything in it comes from the stored row."""
    what = rng.choice(m.data["what"])
    options = [t.format(when=m.when, When=m.when[:1].upper() + m.when[1:], foe=m.foe, what=what) for t in CONNECT]
    heard = " ".join(last)
    return rng.choice([o for o in options if o.split(",")[0].split(".")[0] not in heard] or options)


_FILLER = re.compile(r"^(?:(?:so|well|oh|um+|uh+|hm+|yeah|yes|ok(?:ay)?|honestly|i mean|i guess|like|and|but|then|sorry|to be honest|ha(?:ha)?)\b[\s,.…-]*)+", re.I)
_LOOKS = re.compile(r"\bi (?:\w+ )?(?:look|check|ask|count|saw|see|went|follow|thought about|kept|made sure|compar)\w*", re.I)


def essence(text: str, looked: re.Pattern) -> str:
    """The one sentence of theirs that is worth keeping, word for word. Empty when there is none."""
    parts = [_FILLER.sub("", p).strip(" ,;-") for p in re.split(r"(?<=[.!?…])\s+|\s+(?:—|–|-)\s+(?=(?:i|this time|before)\b)", " ".join(text.split()), flags=re.I)]
    good = [p for p in parts if 4 <= len(p.split()) <= 24 and "?" not in p]
    if not good:
        return ""
    best = max(good, key=lambda p: (bool(looked.search(p)), bool(_LOOKS.search(p)), -abs(len(p.split()) - 12)))
    return best[:1].upper() + best[1:]


def lines(kind: str, **words: str) -> tuple[str, ...]:
    words |= {k[:1].upper() + k[1:]: v[:1].upper() + v[1:] for k, v in list(words.items())}
    return tuple(t.format(**words) for t in LINES[kind])
