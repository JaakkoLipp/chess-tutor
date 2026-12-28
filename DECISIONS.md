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
10. **No streaks, badges or points.** The pull of one more game should come from the people and from the feeling of getting better. **Review**: if you miss them, a gentle version is easy to add.
11. **General chess questions** ("should I trade when I'm ahead?") are answered from about fifty entries written by hand, because the language model may not say anything about chess that nobody has checked.
12. **She mentions an old game at most once per game**, and names the piece and the day. A tutor who says "again" every time is a nag. **Review**: tell me if you want more or less of it.
13. **Half an answer counts as half.** "The knight takes it", when the knight is pinned and the queen is the one that takes: she says which half is right and asks for the rest. A wrong answer gets a reason ("Your knight on d4 is attacked, but your queen protects it").
14. **"And if he does it anyway?"** When your better move still allows the same blow and only one answer refutes it, she plays the blow and asks for that answer, so you do not meet it unprepared on the next move.
15. **A move that is not allowed gets an explanation** (pinned, in check, castling through a guarded square), and there are no premoves: the reply deserves a look before you move.
16. **After the game she asks where it turned, as you saw it, before she shows her own list.** If you name the same move, she starts there.
17. **In a calm position every sound move is right.** A tactic allows four points of win chance, a calm position nine. She does not call a normal move wrong because an engine likes another one better.
18. **The notebook keeps only lasting sentences, word for word** ("I always forget my back rank"), not what you say about one move.
19. **Amber is Maren's colour.** Arrows and rings she draws are amber, red or blue; the last move is green, so you always know what is hers.
20. **Mistakes that lose nothing get a plain reason.** More than a quarter of the mistakes at your level drop no piece: a trade too many, a rook that sleeps, a king that can no longer castle. She talks about them when one of sixteen everyday reasons can be proven on the board (`luft/board/plans.py`). When none can, she says so instead of making one up.
21. **The thinking error gets its name last.** First you find the better move and say why it works, then she adds one sentence about how the first one came about. Told earlier, it sounds like a verdict; told without your own words as evidence, it would be a guess, so then she leaves it out.
22. **What is not worth an interruption waits for the review.** She stops a game at most three times, never twice within four moves, and only for a mistake that players a little stronger than you avoid. When the game is decided anyway, she lets it run. Everything else goes on her list for the talk afterwards. **Review**: Settings lets you choose fewer or more stops.
23. **A question can be an answer.** In a puzzle, "can my queen take it?" is played on the board, because asking is thinking aloud. If it fails, it costs nothing.
24. **She says hello when you were away for three hours or more**, not every time you open the page.
25. **She weighs what you say about the board.** "But my bishop is protected" is read by the same judge that reads her own sentences. If it is so, she says so; if not, she gives the reason; if the reason would solve the position for you, she only sends you back to look. When she cannot be sure what you mean, she does not comment on it.
26. **First what was right, then what is wrong.** If the board backs up the reason you gave ("the knight was on my queen"), she says so before she says that the move fails. It is no praise, only a sign that she listened.
27. **"Was that okay?", "who is better?", "what does he want?"** get an answer from the engine in words written by hand. An ordinary move gets a plain answer, a mistake becomes a talk, a threat comes as a hint that gets clearer each time you ask. She tells you who is better when you ask, although no bar shows it. **Review**: say so if you would rather have her refuse during a game.
28. **She never pretends to be a person.** Asked whether she is real, how old she is or how long she has been teaching, she says that she is software. The character is a way of talking, not a biography.

## Truth

29. **The LLM never sees the position or the engine line.** It gets short checked facts, and only those allowed at the current hint level, so it cannot leak an answer it was never told. Its text is still checked, sentence by sentence.
30. **The LLM reports observations, code makes the diagnosis.** In a first test the model often picked the wrong thinking error when asked directly, but it is good at simple questions. It marks the words in which you say something ("I was worried about his rook"), code checks that you really said them, and decides between twenty thinking errors together with the board and the clock. When the evidence is thin, she asks one more question. When it stays thin, she says nothing about how your mistake came about.
31. **What you say later counts, too.** The thinking error is decided at the end of the talk. If you mention afterwards that you had stopped looking after the check, that weighs as much as your first answer.
32. **"Already lost" in the chess test** means Stockfish gives three pawns down or worse, or a forced mate, before the first move. The Lichess puzzle generator draws the same line. 65 of 500 candidates were dropped for this reason.
33. **The puzzle test was fixed before any tuning.** 60 puzzles per tag, rated 600-1000, in an order that depends only on the puzzle id. 200 open, 100 hidden. All tuning uses a separate pool of 2,000.
34. **Code writes statements, the model writes questions and reactions.** That a move fails, what an old game was about, what a wrong answer overlooks and what happens on the board are sentences composed by code from checked facts, in many variants. The model words what depends on what you said. **Review**: this costs a little looseness in her voice and buys that nothing she claims is invented.
35. **The model may not judge.** "Not that bad" or "the queens can wait" is stopped even when it sounds friendly, unless the facts say so. It may not talk about a position that is not on the board yet, either.

## Technology

36. **Python on the server, Svelte in the browser, SQLite for storage.** Speech and models run on the server, so a phone on your network gets the same tutor as your computer.
37. **Maia-3 runs from ONNX files** (community conversions of the official weights) instead of PyTorch. That saves about 1 GB of installation. A move takes 20-40 ms on a normal CPU.
38. **Without a language model the tutor still works.** She understands the usual reasons by rules (they agree with the model on 110 of 119 recorded answers, though they were tuned on them) and speaks in sentences written by hand. She sounds less like a conversation and is just as true.
39. **LLM:** the model you named for testing, `deepseek/deepseek-v4.1-flash-1214` through OpenRouter, is used for the tutor and for the simulated students. The names are the ones you gave: `API`, `API_KEY`, `LLM`.
40. **Licences. Review:** Stockfish, python-chess and chessground are GPL-3.0, Maia-3's weights are AGPL-3.0. Fine for running it at home. If you ever offer the app to other people, its source has to stay open under a compatible licence.
41. **Speech runs on the server's CPU:** Parakeet (CC BY 4.0) for listening, Kokoro (Apache-2.0) for speaking, both as ONNX. No audio leaves the house.
42. **An API key belongs to one address.** If the address is changed in the settings, the old key is not sent along.
43. **No login.** Anyone in your home network who knows the address can open the app when it is started with `--lan`. **Review**: say so if you want a password.
44. **Portraits were made with a hosted image model** through your OpenRouter key ($0.39), one style and one prompt frame for everybody (`web/public/people/README.md`). The chess pieces are our own drawings.

## Process

45. **The key you pasted in the chat** is kept in a file outside the repository and is not written to commits or logs. It expires after 24 hours; delete it at OpenRouter if you want it gone sooner.
46. **Wake-up after the usage reset** uses this session's own scheduler, not GitHub. Scheduled GitHub workflows only run from `main`, and nothing here is pushed to `main`.
47. **Screenshots of other products in `references/`** are there because you asked for them, for study. **Review**: this repository is public. If you want to be on the safe side, delete `references/screenshots/chesscom`, `lichess` and `maia`; nothing depends on them.
