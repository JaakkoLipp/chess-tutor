# How great human tutors teach, and what Luft should copy

Reference notes for Luft, researched on 27 and 28 December 2026 from public sources. The error list in Part C is also available as data: [luft/tutor/thinking_errors.json](../luft/tutor/thinking_errors.json).

**In short.** Great tutors ask far more than they tell, but they do not hide the truth. They choose which mistakes are worth a stop, wait longer than feels comfortable, make the student say *why*, and remember last week. Some of the most famous advice rests on very few tutors, so the marks matter.

**How sure each fact is**

* **[V]** Verified: I read the source itself. Words in curly quotes were checked against it by script.
* **[A]** I read only the abstract.
* **[S]** Second-hand: someone else reports it, or a tool summarised a page I could not open.
* **[I]** My own inference. Example lines in "straight quotes" are mine too.

## What matters most

1. **Never take a move without a reason.** Adults new to chess who predicted moves *and* explained them later mated in 3.0 of 5 test endgames. Those who only predicted managed 0.87, no better than people who just watched ([de Bruin et al.][debruin]) [V].
2. **Be plain about the fact, slow with the solution.** "No, that loses the rook" is fine. The better move comes last.
3. **One thing per turn, then silence.** Compared with expert humans, language models wrote longer and politer replies and pressed less for reasons. Politer replies were rated lower ([Abdulsalam and Aroyehun][aacl]) [V].
4. **Stop for few mistakes:** those a player at this level could have seen, that mattered, and that fit the current goal. Note the rest for later [I].
5. **Never read haste from the clock alone.** In a large study of online endgames, longer thinking went with *more* blunders, even in the same position ([Anderson et al.][anderson]) [V].
6. **Take every aid away again.** A grandmaster who went over his students' games in lessons became “their unwitting crutch” ([Kraai][kraai]) [V].

## Part A. What expert tutors do

### INSPIRE, letter by letter

Mark Lepper's team filmed experienced maths tutors with primary-school pupils, tested the pupils before and after, and studied what the best tutors did. I could not get the chapter itself (Lepper and Woolverton, 2002). The second column is second-hand, from [Wood and Tanner][wt], [Orendorff][oren] and [an AMS post][ams] [S].

| Letter | What the best tutors did | How solid | In Luft |
|---|---|---|---|
| **I**ntelligent | Knew the subject and how pupils go wrong in it | Good: tutors who were told what a pupil already knew taught better ([Nückles et al.][nuckles]) [V] | Maia and the error list |
| **N**urturant | A personal word first, then work | Plausible: off-topic talk was 4% of expert sessions ([Lehman et al.][lehman]) [V] | One line from memory, then the board |
| **S**ocratic | 80 to 90% of remarks were questions (another reader says over 90%) | Asking for reasons: good. The number is no target | A question, then "why?" |
| **P**rogressive | Diagnosed, asked, hinted, then set a slightly harder problem | Plausible: the Dutch Steps Method does the same [V] | One change at a time |
| **I**ndirect | Never criticised directly; praised the work, and rarely | **Contested**, see below | Plain fact, hidden solution |
| **R**eflective | Had pupils explain and sum up | Good ([Chi et al.][chi]) [S], (de Bruin) [V] | "Why?", and their own takeaway |
| **E**ncouraging | Hard but solvable problems, a choice between two | Fair: choice motivates ([Patall et al.][patall]) [A] | Two doors to pick from |

### Indirect or plain?

* **For indirect:** INSPIRE. But that claim comes from two tutors, says the next paper.
* **For plain:** ten expert tutors gave feedback that was “direct, immediate, discriminating” ([D'Mello et al.][dmello]) [V]. Three renowned music teachers, with advanced students, criticised in a way that was “clear, pointed, frequent” ([Duke and Simmons][duke]) [V]. Polite tutors can leave a student believing a wrong answer ([Person et al.][person]) [V].
* **For software:** people took a computer's feedback at “face value” and did not ask what was meant by it ([Mishra][mishra]) [A].

I found no study that tests which style teaches more. My reading [I]: a child can read a raised eyebrow, but nobody can read one in text. So the tutor says plainly *that* a move fails, and lets the student find *why* and *what instead*.

### Errors, praise, feelings, hints

* **Which errors.** Weaker tutors “seemed unable to let any error pass, no matter how trivial or inconsequential” (Lepper and Woolverton, in [Orendorff][oren]) [S]. The best allowed *productive* errors, which a pupil can find alone and learn from, and fixed the others at once [S].
* **When to explain.** “When students were not at an impasse, learning was uncommon regardless of the tutorial explanations employed.” ([VanLehn et al.][vanlehn]) [A]
* **Praise.** Rare, and about one deed. The least effective tutors praised most effusively (Lepper, Drake and O'Donnell-Johnson 1997, reported by [Henderlong and Lepper][henderlong]) [S]. The music teachers praised in “infrequent, intermittent, unexpected instances” [V]. In typed tutoring, feedback with praise went with *less* learning than plain feedback ([Boyer et al.][boyer]) [V, a correlation].
* **Feelings.** Encouragement went with rising confidence in unsure students, but not in confident ones (Boyer) [V, a correlation]. A tutor that reacted to emotion helped weaker students, but only in the second of two sessions ([D'Mello et al.][affect]) [V]. So: one short line of sympathy, then a smaller task [I].
* **Hints** go from general to specific. This ladder joins INSPIRE with the Steps Method ([step 2][steps2], [step 3][steps3]) and fits `Fact.reveals` [I]:

| `reveals` | The tutor |
|---|---|
| 0 | waits, then offers another try |
| 1 | asks the question the student should have asked |
| 2 | says where to look, or steps aside to the same idea with fewer pieces |
| 3 | names the piece |
| 4 | plays it out; the student explains it, then solves a similar one alone |

How much help is best is an open question, the "assistance dilemma" ([overview][assist]) [S]. Log the rung each idea needed, and aim one lower next time [I].

## Part B. How good chess coaches do it

**Right after the blunder**
* Elizabeth Spiegel asked a boy “How long did you spend on that move”. Two seconds. She was also harsh with him, which we should not copy ([retelling of Paul Tough's account][parrish]) [S]. She also likes to ask “What move surprised you the most?” ([Chess Life][chesslife]) [V].
* TheOnoZone, who coaches adults, reassures first, then asks: “Where was your attention on the board when you blundered the fork?” ([blog][ono]) [V]
* Dalton Perrine: “A student who finds the mistake on their own remembers it, and a student who gets told about it usually forgets by Thursday.” ([blog][perrine]) [V]

**How long they wait**
* Spiegel: “when I ask you a question, you don't have to answer right away. But you do have to be right.” [S]
* George Kane would set a problem “and keep his mouth shut for at least a few minutes” ([Bruce Pandolfini][acm]) [V].
* Nate Solon: five silent minutes, write a move down, then ten minutes of talk ([blog][solongroup]) [V].

**How they make it simpler**
* Steps Method: another try, a question, the name of the pattern, a similar pattern elsewhere, then pieces come off until an easier version remains [V].
* Pandolfini shows the “same root position with slight changes”: king and queen against king, then a rook instead of the queen ([speech][pando]) [V]. He started Josh Waitzkin on endgames, where there is less to see ([Waitzkin][huberman]) [V].

**How they make the student say it**
* Pandolfini: a move played on the board is wrong even if it is right. A move said aloud may be corrected [V].
* Spiegel wants “a specific answer, like Qxg7, rather than a vague answer” ([blog][lizzy]) [V].
* Dan Heisman has students think aloud and rank three moves “in order of safety”. Then he says that their safest one is the least safe, and asks why ([excerpt][heisman]) [V].

**How they end**
* Spiegel puts the two moves side by side: this one lost, that one won [S]. Solon notes “one key takeaway at the end of each game” ([blog][solonstudies]) [V].

**Where they disagree**
* *Threat checks.* Heisman wants one every move [V]. TheOnoZone had a student who saw ghosts and needed “Fear is not a variation” [V]. So: check, then calculate the fear.
* *Checklists.* Solon calls them “scaffolding”: one problem, two games with it, one without, then gone ([blog][soloncheck]) [V].
* *Questions.* Heisman changes style when an adult finds them frustrating ([site][heismansite]) [S]. Luft needs an honest "just tell me" button.

## Part C. Thinking errors at 600 to 1100

Board and clock signs, four sentences per error, the question and the habit are in the JSON file. The list is my synthesis [I].

| Family | Errors |
|---|---|
| **Missed threat** | saw only their own attack; did not ask what the last move changed; moved the guard away; missed a piece far away; defended against the wrong thing |
| **Wrong calculation** | stopped the line too soon; assumed the reply they wanted; counted the captures wrong; lost track of where things stood; missed a move in between |
| **Bad plan** | made a threat and nothing else; attacked with too few pieces; traded without a reason; moved without an aim; opened up their own king |
| **Rushed move** | took back on autopilot; grabbed something free; played the first move that came up; relaxed when winning; rushed after a setback |

**Coaches describe several of these** [V]. A Heisman student was “only thinking of the threat” they had, and about 70% of those who failed his safety puzzle had stopped the line too soon. Can Kabadayi: “we often ignore what our moves no longer does” ([automatic transcript][kabadayi]). Josh Friedel sees winning players relax, or trade everything ([automatic transcript][friedel]).

**How to diagnose** [I]
1. If most players at this level would miss it, teach the idea and skip the search for a fault.
2. Let the board narrow it down and the words decide. Friedel often finds that the real problem differs from what the games suggested [V].
3. Use the clock last, against the student's own pace and how hard the position is.
4. Ask one neutral question, then one that splits. The best splitter, after Artur Yusupov ([Solon][solonstudies]) [V]: "Did you see that reply and turn it down, or not see it at all?"
5. Reasons given afterwards can be invented, so call it a pattern only from the second time on.

| Torn between | Ask | What decides |
|---|---|---|
| missed threat, wrong calculation | the splitter above | not seen, or seen and waved off |
| own attack, last move | "What did their last move change?" | can say, or cannot |
| stopped too soon, assumed the reply | "What did you expect them to play?" | nothing, the line was over; or one particular move |
| stopped too soon, lost track | "Show me the position at the end of your line." | right position, or wrong one |
| threat only, too few attackers | "If they step away, what's next?" | no idea, or more attack with nobody there |
| no aim, first move that came up | "What was it supposed to do?" | nothing much, or a reason without a rival move |

## Part D. Teaching moves

Seeds for variety, not a script [I]. A line that states a fact needs that fact checked first.

| Move | When | Sounds like | Never |
|---|---|---|---|
| Ask before the verdict | After a move worth a stop, and after some good ones too | "Talk me through that one." / "Where is that knight going?" | "Are you sure?" |
| Say it back | They have explained | "So the bishop takes back and you're a pawn up. Have I got that right?" / "In short, you were hunting the queen." | Improving their reasoning for them |
| Seen or missed? | The reply is on the board | "Did that cross your mind and you let it go, or is it news?" / "Seen and dismissed, or never seen?" | "How did you miss that?" |
| Show me | The words get foggy | "Don't explain. Play it out for me." / "'Then I go there.' Where's there?" | "That's not precise enough." |
| Swap seats | Their threat went unseen | "You're Black now. What are you itching to play?" / "If you could pass, would you dare?" | "Always check what they threaten." |
| What did it leave? | A guard moved | "That knight had a job a moment ago. Which one?" / "You told me where it went. What did it leave behind?" | "You left your bishop hanging." |
| The rude reply | They count on a helpful answer | "That's the polite answer. What's the rude one?" / "How would you punish that yourself?" | "What if they play Nc7?" |
| And then? | The line stops at the pleasant part | "And then?" / "You stopped at the best bit. Keep rolling." | "You didn't calculate far enough." |
| Count it like money | Several pieces meet on one square | "Who takes, with what, and what does it cost?" / "You've paid a rook. What's in the bag?" | "You miscounted." |
| Safest first | A choice between quiet moves | "Three moves. Put them in order, safest first." / "Which would you let a nervous friend play?" | "Which one is best?" |
| One notch more | A try failed | "Closer. Now look at the other side." / "Smaller question: which piece has nobody behind it?" | "Try again", with nothing added |
| Leave it quiet | After every real question | Nothing. / Once: "The board isn't going anywhere." | The same question in new words |
| Clear the room | Two hints did not help | "Too much furniture. I'll take some out." / "Same idea, five pieces. What now?" | "This one's easy." |
| Change one thing | They just solved it | "I move that pawn one square. Still works?" / "Now it's their move. Does that change anything?" | Changing three things |
| Same trick, new clothes | Next day, next week | "Different game. Something in it should feel familiar." / "I've moved the furniture. Find it again." | Naming the idea beforehand |
| Let it happen | They believe in a wrong move | "We'll do it your way and see what they say." / "It's on the board. My turn." | "That doesn't work because..." |
| Half each | They don't know how to think about it | "I do their moves, you do yours." / "I always start with: what do they want? Carry on from there." | A perfect monologue |
| Park it | Not today's subject, or it cost nothing | A pencil scribble. / "One for later. Carry on." | "Just a small thing, but..." |
| Blame the position | Before something hard; after a miss that is normal here | "The next one is hard." / "Most people at your level walk into that." | "You should have seen that." |
| Say it plainly | A wrong answer | "No. That loses the rook." / "The bishop goes. Nobody was guarding it." | "Interesting." |
| Slow the hand | Twice far below their own pace | "That took two seconds. Give the next one twenty." / "For five moves, tell me first, then move." | "You're rushing." |
| Take the sting out | A painful loss, a curse | "That one hurts. Get a glass of water, the board can wait." / "Twenty sound moves, one bad one. We'll find it." | "Everyone makes mistakes." |
| Bring back an old one | The same error, or this time avoided | "Same hole as on Tuesday, other side of the board." / "Last week you'd have taken that. What stopped you?" | "You always do this." |
| Notice one real thing | They did something hard for *them* | "You looked at their move first. That's new." / "That was hard, and you had no help." | Praise twice in a row |
| Two moves side by side | End of each mistake | "Yours lost the knight, this one wins the queen. What did you look at the second time?" / "Same board, two moves. Where did your eyes go?" | Stopping at the right move |

## Part E. A lesson worth coming back to

| Minute | What happens [I] | Why |
|---|---|---|
| 0-1 | A callback as a question: "Your line on Tuesday was 'look what it left'. Did it come up?" Then one homework position | Testing yourself is among the best ways to learn ([Dunlosky][dunlosky]) [V] |
| 1-2 | One goal in one sentence, with the reason from their own games. Two ways in, they choose | Choice motivates [A] |
| 2-5 | A position from their own game: silence, one question, one hint at a time | Solon's students do fine on puzzles and still struggle in their own games ([blog][solonboring]) [V] |
| 5-8 | Change one thing, then the same trick in new clothes | Pandolfini, Steps Method [V] |
| 8-9 | One they can solve alone | People chose to repeat hard study that ended on an easier stretch, although it gave no better test results ([Finn][finn]) [V] |
| 9-10 | Takeaway in their own words: "When ..., I ...". Then a small deal | If-then plans helped across 94 studies ([Gollwitzer and Oettingen][gollwitzer]) [V] |

* **Openings.** Start in the middle: a position already on the board, or their own sentence from last time. No greeting formula [I].
* **Silence.** Teachers wait about two seconds. Beyond three, answers get longer and more confident (26 studies, mostly children in class) ([review][wait]) [V]. Chess beginners took about 42 seconds to predict and explain a move (de Bruin) [V]. So no nudge before about 45 seconds, and any drawing, moving or typing resets the wait [I].
* **Humour.** About the position or the tutor, never the student [I]. Pandolfini likes a frightening "mate in six" in which every move turns out to be forced [V].
* **Stories.** The music teachers told one when a break was due [V]. But interesting extras that miss the point hurt learning, and most of those studies used sessions of only 6 to 12 minutes ([report on 58 studies][seductive]) [S]. So a story must carry the idea, in two or three sentences [I].
* **Callbacks.** Store the error, their own words, the opponent, the day and what happened just before [I]. Speak longer about progress than about errors, as the music teachers did [V].
* **Homework that gets done.** Five minutes, their own positions, an agreed day: "Three positions before Thursday's game. Too much?" [I] Heisman accepts a yes or an honest no; only silence is out ([guide][heismanguide]) [S]. Use it first thing next time. If it is undone, make it smaller, without blame [I].
* **Honesty.** An AI's messages made people feel more heard than human ones did, but the label "AI" cancelled the gain ([Yin et al.][yin]) [V]. So no invented feelings or past. Warmth shows in remembering, waiting and being right [I].

## What I could not read

* **Recorded lessons.** YouTube refused captions, so I did not watch or read any full lesson. Part B rests on excerpts, blogs, manuals, podcast transcripts and one retelling.
* **Andras Toth and Ben Finegold:** only episode notes. **Daniel Naroditsky and John Bartholomew:** only other people's notes. Nothing here leans on them.
* **Research:** the INSPIRE chapter, Lepper, Drake and O'Donnell-Johnson (1997), and the original assistance-dilemma paper.
* **Blocked:** chess.com, Medium, newer Lichess posts, the publisher's page for Waitzkin's book.
* **A gap:** most studies are about pupils or college students, often in maths. Only de Bruin's taught chess to beginners.

[aacl]: https://aclanthology.org/2026.aacl-long.106.pdf
[acm]: https://chessjournalism.org/wp-content/uploads/2023/06/acm-028-25-questions-for-bruce-pandolfini-pete-tamburro.pdf
[affect]: https://learninganalytics.upenn.edu/ryanbaker/dmello-arl14-affect.pdf
[ams]: https://blogs.ams.org/matheducation/2017/07/10/help-wanted-mathematics-tutor/
[anderson]: https://arxiv.org/pdf/1606.04956
[assist]: https://arxiv.org/pdf/2010.04124
[boyer]: https://cise.ufl.edu/research/learndialogue/pdf/LearnDialogue-Boyer-ComputerScienceEducation-2009.pdf
[chesslife]: https://bpb-us-e2.wpmucdn.com/sites.utdallas.edu/dist/1/1327/files/2023/03/Pages-from-Chess-Life-May-2019.pdf
[chi]: https://edgeoflearning.com/learning-from-human-tutoring/
[debruin]: https://repub.eur.nl/pub/8144/proefschrift_de_bruin_final2.pdf
[dmello]: https://cdn.aaai.org/ocs/1215/1215-7820-1-PB.pdf
[duke]: https://cml.music.utexas.edu/online-resources/the-nature-of-expertise
[dunlosky]: https://www.aft.org/ae/fall2013/dunlosky
[finn]: https://pmc.ncbi.nlm.nih.gov/articles/PMC2970645/
[friedel]: https://www.buzzsprout.com/1927819/16479263/transcript
[gollwitzer]: https://kops.uni-konstanz.de/server/api/core/bitstreams/eb48c8cf-7855-478e-90ec-1ea6d44f8252/content
[heisman]: https://www.newinchess.com/media/wysiwyg/product_pdf/81008.pdf
[heismanguide]: https://www.danheisman.com/adult-lesson-guide3.html
[heismansite]: https://www.danheisman.com/adult-lesson-guide2.html
[henderlong]: https://jwilson.coe.uga.edu/emat7050/Students/Ramsey/HenderlongLepper2002.pdf
[huberman]: https://www.hubermanlab.com/episode/josh-waitzkin-the-art-of-learning-living-life
[kabadayi]: https://www.buzzsprout.com/1927819/17033137/transcript
[kraai]: https://www.chessdojo.club/blog/live-classes
[lehman]: https://files.eric.ed.gov/fulltext/ED538834.pdf
[lizzy]: http://lizzyknowsall.blogspot.com/2013/07/
[mishra]: https://punyamishra.com/2008/04/30/mishra-2006/
[nuckles]: https://escholarship.org/uc/item/7sq3g7zf
[ono]: https://lichess.org/@/theonozone/blog/its-not-chess-its-you/hYGoISXk
[oren]: http://jorendorff.github.io/hackday/2013/tutoring/
[pando]: https://chess.utdallas.edu/files/2023/03/chess-educator-2012.pdf
[parrish]: https://bambooinnovator.com/2014/02/27/how-to-think/
[patall]: https://pubmed.ncbi.nlm.nih.gov/18298272/
[perrine]: https://chesschatter.substack.com/p/how-to-analyze-your-chess-games
[person]: https://talkbank.org/class/access/0docs/person1995.pdf
[seductive]: https://www.sciencedaily.com/releases/2020/03/200319103223.htm
[solonboring]: https://zwischenzug.substack.com/p/boring-calculation-wins-games
[soloncheck]: https://zwischenzug.substack.com/p/the-worst-way-to-change-your-thought
[solongroup]: https://zwischenzug.substack.com/p/peak-inside-group-coaching-game-review
[solonstudies]: https://zwischenzug.substack.com/p/the-4-lichess-studies-i-make-for
[steps2]: https://files.stappenmethode.nl/01a179cb-addf-75ce-be9f-0c78fee6f5c4/en_lp_h2.pdf
[steps3]: https://files.stappenmethode.nl/01a179cb-bc27-7e76-8535-58a89e081511/en_lp_h3.pdf
[vanlehn]: https://digitalcommons.memphis.edu/facpubs/3340/
[wait]: https://pmc.ncbi.nlm.nih.gov/articles/PMC11545128/
[wt]: https://pmc.ncbi.nlm.nih.gov/articles/PMC3292071/
[yin]: https://pmc.ncbi.nlm.nih.gov/articles/PMC10998586/
