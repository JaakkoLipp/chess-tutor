# Decisions

Calls made while building, without stopping to ask. **Review** marks the ones where your taste or your situation matters most.

## Product

1. **Name and character.** The app is called *Luft* (air: the escape square you give your king, and room to think). The tutor is *Maren*, in her sixties, warm, dry and unhurried. **Review**: the name and the person are easy to change (`luft/tutor/persona.py`, `web/`).
2. **No evaluation bar during a game.** It answers "who is better" before you have asked yourself. It appears in the review, as a pressure curve.
3. **Maia-3 is used for more than opponents.** It also says how likely a player of your level is to find or miss a move. That decides whether a mistake can teach you something, whether praise is earned, and what your level is. Stockfish alone still decides what is true.
4. **She says plainly that a move fails, and takes her time with why.** Human coaches do the same. Pretending that everything is open ("interesting, tell me more") would be a kind of lie, and you would notice.
5. **After you find a better move, she asks why it works.** Your sentence goes into the notebook in your words and comes back in the next lesson. A move without a reason is worth little.
6. **Overlays come later and fainter as you improve.** At your level they appear three seconds after it is your turn, so you look for yourself first. They never appear while she is talking about a mistake or in puzzles, because they would give the answer away.
7. **Your own mistakes come back with calm positions in between**, about one in four. They are taken from the moment before a tactic in Lichess games and look like all the others.
8. **Opponents talk a little.** Their lines are written by hand and never mention the position, so they cannot be false.
9. **The visitors (bosses) play at your level, except in the one thing they are very good at.** They see it whenever it is there and steer towards it when it is not. They come to town when that thing is one of your weak spots; you can invite them any time.
10. **Each visitor brings a level position of their own**, taken from games between players of your level, in which their speciality is in the air (`luft/opponents/starts.json`). From the normal start a back rank specialist hardly ever got to show it. Only positions that grow into a real game are kept: played out by two players of your level, most are still open after eight moves each. The regulars always start from the first move.
11. **Style is taste, not strength.** An opponent takes Maia-3's odds for a player of their rating and shifts them towards moves they like: Birgit her knights, Kwame trades, Leila the king. A move that nobody at that level would play stays out, so nobody drops a queen for the sake of character.
12. **No streaks, badges or points.** The pull of one more game should come from the people and from the feeling of getting better. **Review**: if you miss them, a gentle version is easy to add.
13. **General chess questions** ("should I trade when I'm ahead?") are answered from about fifty entries written by hand, because the language model may not say anything about chess that nobody has checked.
14. **She mentions an old game at most once per game, and only when something real is the same**: the same motif, or a piece lost in the same way (its protector had moved, a line had opened). That you have lost a knight before is no link. A tutor who says "again" every time is a nag. **Review**: tell me if you want more or less of it.
15. **Half an answer counts as half.** "The knight takes it", when the knight is pinned and the queen is the one that takes: she says which half is right and asks for the rest. The right square with a piece that cannot get there is no find either: "Ines's bishop does not reach h7." A wrong answer gets a reason ("Your knight on d4 is attacked, but your queen protects it").
16. **"And if he does it anyway?"** When your better move still allows the same blow and only one answer refutes it, she plays the blow and asks for that answer, so you do not meet it unprepared on the next move.
17. **A move that is not allowed gets an explanation** (pinned, in check, castling through a guarded square), and there are no premoves: the reply deserves a look before you move.
18. **After the game she asks where it turned, as you saw it, before she shows her own list.** If you name the same move, she starts there.
19. **In a calm position every sound move is right.** A tactic allows four points of win chance, a calm position nine. She does not call a normal move wrong because an engine likes another one better.
20. **The notebook keeps only lasting sentences, word for word** ("I always forget my back rank"), not what you say about one move.
21. **Amber is Maren's colour.** Arrows and rings she draws are amber, red or blue; the last move is green, so you always know what is hers.
22. **Mistakes that lose nothing get a plain reason.** More than a quarter of the mistakes at your level drop no piece: a trade too many, a rook that sleeps, a king that can no longer castle. She talks about them when one of sixteen everyday reasons can be proven on the board (`luft/board/plans.py`). When none can, she says so instead of making one up.
23. **The thinking error gets its name last.** First you find the better move and say why it works, then she adds one sentence about how the first one came about. Told earlier, it sounds like a verdict; told without your own words as evidence, it would be a guess, so then she leaves it out.
24. **What is not worth an interruption waits for the review.** She stops a game at most three times, never twice within four moves, and only for a mistake that players a little stronger than you avoid. When the game is decided anyway, she lets it run. Everything else goes on her list for the talk afterwards. **Review**: Settings lets you choose fewer or more stops.
25. **A question can be an answer.** In a puzzle, "can my queen take it?" is played on the board, because asking is thinking aloud. If it fails, it costs nothing.
26. **She says hello when you were away for three hours or more**, not every time you open the page.
27. **She weighs what you say about the board.** "But my bishop is protected" is read by the same judge that reads her own sentences. If it is so, she says so; if not, she gives the reason; if the reason would solve the position for you, she only sends you back to look. When she cannot be sure what you mean, she does not comment on it.
28. **First what was right, then what is wrong.** If the board backs up the reason you gave ("the knight was on my queen"), she says so before she says that the move fails. It is no praise, only a sign that she listened.
29. **"Was that okay?", "who is better?", "what does he want?"** get an answer from the engine in words written by hand. An ordinary move gets a plain answer, a mistake becomes a talk, a threat comes as a hint that gets clearer each time you ask. She tells you who is better when you ask, although no bar shows it. **Review**: say so if you would rather have her refuse during a game.
30. **She never pretends to be a person.** Asked whether she is real, how old she is or how long she has been teaching, she says that she is software. The character is a way of talking, not a biography.
31. **What comes round in every game is said plainly.** A fresh reader found stock phrases in thirty test conversations. They were good lines, but the jokes always came in the same places. Now "Your move." is just "Your move." A dry line comes about once in fourteen chances, never close to another one and never twice within months, and a picture (notebook, door, price) is not used again within sixty lines.
32. **After a good second try the talk takes different turns.** The opponent plays the old idea all the same, or you say how you found the move, or she names the thinking error, or you just play on. She names the same error at most twice a day. Your sentence goes into the notebook without a remark.
33. **She asks once before you resign a game that is not lost**, which means at least 40 % winning chances by Stockfish. **Review**: say so if that annoys you.
34. **"Sorry", "I'm tired" or "ugh" get a word to the person first**, once a game, and then the chess goes on.
35. **Plain questions are answered at once.** Whose move is it, may I castle, what opening is this, what attacks my knight, how does en passant work, speak a little slower, a game with Rosa as black: code reads these and answers without the language model, so nobody waits and nothing can be made up. If the answer is what you are looking for in a puzzle or a talk, she sends you back to the board instead.
36. **"Should I play this?" gets a question first.** Before a move is played she only asks what the other side does then, whether the idea is good or bad. Ask again and she plays it out on the board. **Review**: say so if you would rather see it straight away.
37. **A weakness you name yourself becomes the next step.** "I keep hanging pieces" leads to positions about exactly that. In the middle of a game she gives you the one habit to watch for instead. Your sentence goes into the notebook.
38. **You can take everything with you, or erase it.** Settings has a copy of the whole database as one file, without your key, and a button that makes her forget you.
39. **She plays out the reply you count on.** "If he takes, I take back with the pawn": is there such a pawn, may it take, and what comes after that? If it works, she says so. If not, you see it on the board, with the engine's answer. When a recapture looks possible and does not help, she shows why without being asked.
40. **A guess gets a yes or a no first.** "Is it the bishop?" is answered with "Not the bishop" or "Nothing of Rosa's looks at your bishop on e6", and only then comes the next question. What you notice by yourself ("I forgot she was guarding the knight") is taken up straight away, before any hint.
41. **What she says when you tell her how you found the move is about what you looked at.** If that is just what the first move had lacked, she says so. If you only tell her again what you wanted, she says that, too, in one friendly sentence.
42. **An old game comes up when you have found the point, or at the very end of the talk**, never before, because it would be the answer. At the end it can be the same thinking and another motif; then she reads you your own words from that day.
43. **You can cross out anything in the notebook.** Crossing out a mistake removes it together with what you said about it and the puzzle made from it. She never mentions it again.
44. **A calm position ends with the move that would have lost something**, if there is a natural one: "Nothing to win in this one. Bishop to g5 would have been a mistake." So looking for danger is worth it there as well.
45. **Questions about a position need a position.** "Can he take my bishop?" with no game open gets no guess: she says that there is no board in front of her and offers your last game. General questions she answers anywhere.

## Truth

46. **The LLM never sees the position or the engine line.** It gets short checked facts, and only those allowed at the current hint level, so it cannot leak an answer it was never told. Its text is still checked, sentence by sentence.
47. **The LLM reports observations, code makes the diagnosis.** In a first test the model often picked the wrong thinking error when asked directly, but it is good at simple questions. It marks the words in which you say something ("I was worried about his rook"), code checks that you really said them, and decides between twenty thinking errors together with the board and the clock. When the evidence is thin, she asks one more question. When it stays thin, she says nothing about how your mistake came about.
48. **What you say later counts, too.** The thinking error is decided at the end of the talk. If you mention afterwards that you had stopped looking after the check, that weighs as much as your first answer.
49. **What you own up to counts for more than what you describe.** "I had a line, and then I lost track of where the knight was" is about losing track, not about the line.
50. **"Already lost" in the chess test** means Stockfish gives three pawns down or worse, or a forced mate, before the first move. The Lichess puzzle generator draws the same line. 65 of 500 candidates were dropped for this reason.
51. **The puzzle test was fixed before any tuning.** 60 puzzles per tag, rated 600-1000, in an order that depends only on the puzzle id. 200 open, 100 hidden. All tuning uses a separate pool of 2,000.
52. **The tutor test has three classes of thirty students.** I tuned on the first. The second was drawn by lot and run once, unseen; after I had read its talks and learned from them it was no longer unseen, so a third class with new games took its place. The report names the score of each and says which one was fresh.
53. **Code writes what has to be true or clear, the model writes the rest, and that is less than you asked for.** That a move fails, what an old game was about and what happens on the board are sentences composed by code from checked facts, in many variants. So are the first questions and all hints: they must be clear at once and may not say a hair more than they should, and the model's versions were often clever where they should have been plain ("where were your eyes on the board?"). So in a talk about a mistake the model mostly listens. It finds the words when you ask something, when she tells you what she would have played, and in conversation. **Review**: this costs a little looseness in her voice and buys that nothing she claims is invented. One switch per line (`by_hand` in `luft/scenes/`) gives a sentence back to the model.
54. **The model may not judge.** "Not that bad" or "the queens can wait" is stopped even when it sounds friendly, unless the facts say so. It may not talk about a position that is not on the board yet, either.

## Technology

55. **Python on the server, Svelte in the browser, SQLite for storage.** Speech and models run on the server, so a phone on your network gets the same tutor as your computer.
56. **Maia-3 runs from ONNX files** (community conversions of the official weights) instead of PyTorch. That saves about 1 GB of installation. A move takes 20-40 ms on a normal CPU.
57. **Opening names** come from the list that Lichess keeps (`lichess-org/chess-openings`, public domain), as a small table of positions. She only names an opening, she does not judge it.
58. **Without a language model the tutor still works.** She understands the usual reasons by rules (they agree with the model on 110 of 119 recorded answers, though they were tuned on them) and speaks in sentences written by hand. She sounds less like a conversation and is just as true.
59. **LLM:** the model you named for testing, `deepseek/deepseek-v4.1-flash-1214` through OpenRouter, is used for the tutor and for the simulated students. The names are the ones you gave: `API`, `API_KEY`, `LLM`.
60. **Licences. Review:** Stockfish, python-chess and chessground are GPL-3.0, Maia-3's weights are AGPL-3.0. Fine for running it at home. If you ever offer the app to other people, its source has to stay open under a compatible licence.
61. **Speech runs on the server's CPU:** Parakeet (CC BY 4.0) for listening, Kokoro (Apache-2.0) for speaking, both as ONNX. No audio leaves the house.
62. **An API key belongs to one address.** If the address is changed in the settings, the old key is not sent along.
63. **No login.** Anyone in your home network who knows the address can open the app when it is started with `--lan`. **Review**: say so if you want a password.
64. **Portraits were made with a hosted image model** through your OpenRouter key ($0.39), one style and one prompt frame for everybody (`web/public/people/README.md`). The chess pieces are our own drawings.

## Added after three fresh readers had been through the talks

68. **She says what let the blow in.** When you have found it, you hear how it became possible: the piece that moved had been protecting the other one, it had stood in the way, it went to a square that was already covered, or it was there before you moved. Each of these is a fact about two positions, so it can be proven (`luft/board/cause.py`).
69. **The first hint starts from your idea.** When your move was a threat as well, she does not ask "which move would he have had to answer?". She says that there was another way to attack the same queen, and asks for that.
70. **Her sentences are written out in full and shortened on the way to your ear.** "That is" becomes "that's" and "you cannot" becomes "you can't" at the last moment (`luft/tutor/spoken.py`). The checks compare full sentences, and you hear how people talk.

## Process

65. **The key you pasted in the chat** is kept in a file outside the repository and is not written to commits or logs. It expires on 3 January; delete it at OpenRouter if you want it gone sooner.
66. **Wake-up after the usage reset** uses this session's own scheduler, not GitHub. Scheduled GitHub workflows only run from `main`, and nothing here is pushed to `main`.
67. **Screenshots of other products in `references/`** are there because you asked for them, for study. **Review**: this repository is public. If you want to be on the safe side, delete `references/screenshots/chesscom`, `lichess` and `maia`; nothing depends on them.
