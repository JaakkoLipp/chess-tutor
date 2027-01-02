/**
 * A scripted conversation that plays the server's part, so that the desk can be seen and judged without one.
 * The positions are real (mock-positions.json) and every sentence about them is true; Stockfish agrees that 5. c3 loses
 * the exchange and that 5. Na3 is the move.
 */

import type { Desk } from './desk.svelte';
import positions from './mock-positions.json';
import type { Beat, BoardState, Button, Connect, Cue, GameState, LessonState, Mood, RoomState, ServerMessage, Square, Tone, WireEvents } from './protocol';

type Dests = BoardState['movable']['dests'];

const squares = (uci: string) => [uci.slice(0, 2), uci.slice(2, 4)] as Square[];
const arrow = (from: string, to: string, tone: Tone): Cue => ({ do: 'arrow', from: from as Square, to: to as Square, tone });
const ring = (list: string, tone: Tone): Cue => ({ do: 'ring', squares: list.split(' ') as Square[], tone });
const play = (m: { uci: string; fen: string }): Cue => ({ do: 'play', uci: m.uci, fen: m.fen });
const wait = (ms: number): Cue => ({ do: 'wait', ms });

const birgit = { id: 'birgit', name: 'Birgit', rating: 1120, line: 'Says a knight is just a bee with better manners.', job: 'beekeeper' };
const HINT: Button = { name: 'hint', label: 'A hint' };
const BACK: Button = { name: 'takeback', label: 'Take it back' };
const ON: Button = { name: 'play_on', label: 'Play on' };

/** One thing that happens. A number is a pause in ms. */
type Event = ServerMessage | number | { student: 'say'; text: string } | { student: 'act' | 'move' };

let id = 0;
let boardId = 0;
let shown = '';

function room(fen: string, more: Partial<Omit<RoomState, 'board'>> & { board?: Partial<BoardState>; dests?: Dests; mood?: Mood; busy?: boolean }): RoomState {
  const { board, dests = {}, mood = 'calm', busy = false, ...rest } = more;
  if (fen !== shown) boardId++;
  shown = fen;
  const color = Object.keys(dests).length ? (fen.split(' ')[1] === 'w' ? 'white' : 'black') : null;
  return {
    t: 'state',
    scene: 'game',
    tutor: { mood, busy },
    buttons: [],
    overlays: { threats: [], weak: [], strength: 0 },
    noted: 0,
    ...rest,
    board: { id: boardId, fen, orientation: 'white', movable: { color, dests }, frame: 'game', ...board },
  };
}

const tutor = (act: string, beats: [string, ...Cue[]][], chips?: string[]): ServerMessage => ({
  t: 'tutor',
  id: `mock${++id}`,
  act,
  beats: beats.map(([text, ...cues]): Beat => ({ text, audio: null, cues })),
  chips,
});

const lesson: LessonState = {
  title: 'Where can the knight go?',
  goal: 'See a knight fork before it lands',
  minutes: 12,
  steps: ['Your last three games', 'One jump, two pieces', 'Find it yourself', 'Keep it from happening', 'Homework'].map((label, i) => ({ label, done: i < 1, now: i === 1 })),
};

const last = <T>(list: T[]) => list[list.length - 1];
const opening = positions.opening;
const start = last(opening);
const game = (moves: GameState['moves'], more: Partial<GameState> = {}): GameState => ({ id: 1, foe: birgit, you: 'white', moves, record: { won: 1, lost: 2, drawn: 0 }, ...more });

const mistaken = [...opening, positions.mistake];
const repaired = [...opening, ...positions.retry];

const beforeMistake = (more = {}) => room(start.fen, { game: game(opening), board: { last: squares(start.uci) }, dests: positions.openingDests as Dests, ...more });
const atMistake = (more = {}) =>
  room(positions.mistake.fen, { scene: 'moment', game: game(mistaken), board: { last: squares(positions.mistake.uci) }, mood: 'leaning', buttons: [HINT, BACK, ON], ...more });

/** The chapters of the script. Each one begins with a full state, so that any of them can be the first. */
export const chapters: { name: string; title: string; events: () => Event[] }[] = [
  {
    name: 'game',
    title: 'A quiet game',
    events: () => [
      room(opening[6].fen, { game: game(opening.slice(0, 7)), board: { last: squares(opening[6].uci) } }),
      tutor('comment', [['A solid little house you are building. Now watch what Birgit does with her knights.']]),
      3600,
      beforeMistake(),
      { t: 'foe', text: 'She likes the view from there.' },
      2600,
    ],
  },
  {
    name: 'mistake',
    title: 'The mistake',
    events: () => [
      beforeMistake(),
      900,
      { student: 'move' },
      room(positions.mistake.fen, { game: game(mistaken), board: { last: squares(positions.mistake.uci) }, mood: 'leaning' }),
      900,
      atMistake(),
      700,
      tutor('ask', [['Let us stop here for a moment.', wait(500)], ['You moved your c-pawn one step. What was it for?', arrow('c2', 'c3', 'you')]], ['To chase the knight', 'I just like it there']),
      5200,
    ],
  },
  {
    name: 'answer',
    title: 'The student answers',
    events: () => [
      atMistake(),
      { student: 'say', text: 'I wanted to chase the knight away.' },
      atMistake({ mood: 'listening', busy: true }),
      1500,
      atMistake({ mood: 'calm' }),
      tutor('ask', [['Fair enough, and your pawn does attack it.', arrow('c3', 'b4', 'you')], ['So where can the knight go from b4? Look for the rude squares, not the polite ones.', ring('b4', 'idea')]]),
      5600,
    ],
  },
  {
    name: 'hint',
    title: 'A hint',
    events: () => [
      atMistake(),
      { student: 'act' },
      { t: 'noted', count: 1 },
      900,
      tutor('hint', [['Look at your king, and at the rook in the corner.', ring('e1 a1', 'danger')], ['There is one square from which a knight touches both.']]),
      5400,
    ],
  },
  {
    name: 'line',
    title: 'The line',
    events: () => [
      atMistake({ noted: 1 }),
      { student: 'say', text: 'Knight to c2. That is check.' },
      atMistake({ noted: 1, mood: 'listening', busy: true }),
      1300,
      atMistake({ noted: 1, mood: 'amused' }),
      tutor('show', [
        ['Check, and the rook on a1 is hit at the same time.', arrow('b4', 'c2', 'danger'), wait(500), play(positions.punished[0]), ring('e1 a1', 'danger'), wait(700)],
        ['Your queen could take it, but the bishop on f5 is waiting for exactly that.', arrow('f5', 'c2', 'danger'), wait(1500)],
        ['So the king steps aside, and the rook goes.', { do: 'clear' }, play(positions.punished[1]), wait(350), play(positions.punished[2]), wait(900)],
        ['Your own pawn was keeping c2 shut. Take the move back and look again.', { do: 'set', fen: positions.mistake.fen, frame: 'game' }, ring('c2', 'idea')],
      ]),
      14500,
    ],
  },
  {
    name: 'takeback',
    title: 'Taking it back',
    events: () => [
      atMistake({ noted: 1 }),
      700,
      { student: 'act' },
      room(start.fen, { scene: 'moment', game: game(opening), board: { last: squares(start.uci), caption: 'Your move again' }, dests: positions.openingDests as Dests, noted: 1, buttons: [HINT, ON] }),
      700,
      tutor('ask', [['There. What can you do for c2 first, before you ask the knight to leave?', ring('c2', 'idea')]]),
      5200,
      { student: 'move' },
      room(positions.retry[0].fen, { game: game([...opening, positions.retry[0]]), board: { last: squares('b1a3') }, mood: 'amused', noted: 1 }),
      500,
      tutor('praise', [['Yes. Now your own knight looks after c2, and next time the pawn may knock.', arrow('a3', 'c2', 'good')]]),
      2200,
      room(positions.retry[1].fen, { game: game(repaired), board: { last: squares('e7e6') }, dests: positions.retryDests as Dests, mood: 'amused', noted: 1 }),
      { t: 'foe', text: 'You saw the sting. Pity.' },
      4200,
    ],
  },
  {
    name: 'whatif',
    title: 'What if',
    events: () => [
      atMistake({ noted: 1 }),
      { student: 'say', text: 'What if I just take the knight with my queen?' },
      1100,
      room(positions.punished[0].fen, { scene: 'explore', game: game(mistaken), board: { frame: 'whatif', last: squares('b4c2'), check: 'e1' }, noted: 1, buttons: [{ name: 'back', label: 'Back to the game' }] }),
      600,
      tutor('explore', [
        ['Then we look at it.', play(positions.queenTakes[1]), wait(500)],
        ['Bishop takes queen. You have a knight, and Birgit has your queen.', arrow('f5', 'c2', 'danger'), wait(300), play(positions.queenTakes[2]), wait(1400)],
      ]),
      9000,
    ],
  },
  {
    name: 'simple',
    title: 'The same idea, fewer pieces',
    events: () => {
      const { fen, dests, answer } = positions.simple;
      return [
        atMistake({ noted: 1 }),
        600,
        room(fen, { scene: 'moment', board: { frame: 'simple' }, dests: dests as Dests, noted: 1, buttons: [HINT, { name: 'back', label: 'Back to the game' }] }),
        900,
        tutor('simplify', [['Only a few pieces left, and this time the knight is yours. One jump, two pieces.']]),
        5000,
        { student: 'move' },
        room(answer.fen, { scene: 'moment', board: { frame: 'simple', last: squares(answer.uci), check: 'e1' }, mood: 'amused', noted: 1, buttons: [{ name: 'back', label: 'Back to the game' }] }),
        400,
        tutor('praise', [['King and rook, with one foot each.', ring('e1 a1', 'good')]]),
        4200,
      ];
    },
  },
  {
    name: 'lesson',
    title: 'A lesson',
    events: () => [
      room(positions.simple.fen, {
        scene: 'lesson',
        lesson,
        dests: positions.simple.dests as Dests,
        buttons: [HINT, { name: 'next', label: 'Next', kind: 'primary' }],
      }),
      800,
      tutor('teach', [['A knight does not see the pieces in between. It only sees where it lands.', ring('b4', 'idea')], ['Black to move. Which square touches the king and the rook?', ring('e1 a1', 'idea')]]),
      7000,
    ],
  },
  {
    name: 'puzzle',
    title: 'Your positions',
    events: () => [
      room(start.fen, {
        scene: 'cards',
        cards: { title: 'Your positions', done: 2, total: 5, right: 1, log: [{ source: 'own', right: true }, { source: 'own', right: false }] },
        board: { frame: 'puzzle', caption: 'Your game with Birgit, move 5', last: squares(start.uci) },
        dests: positions.openingDests as Dests,
        buttons: [HINT, { name: 'no_trick', label: 'There is no trick here' }],
      }),
      800,
      tutor('card', [['You have been here before, a week ago. The knight has just come to b4. What now?']]),
      6000,
    ],
  },
  {
    name: 'talk',
    title: 'A lesson, only talking',
    events: () => [
      room('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', { scene: 'lesson', lesson, buttons: [{ name: 'next', label: 'Go on', kind: 'primary' }] }),
      900,
      tutor('teach', [['A knight is the only piece that does not care who stands in its way.'], ['So nobody sees it coming. Shall we look at what it did to you last week?']]),
      7500,
      room(positions.simple.fen, {
        scene: 'cards',
        lesson: { ...lesson, steps: lesson.steps.map((s, i) => ({ ...s, done: i < 2, now: i === 2 })) },
        cards: { title: 'Forks', done: 3, total: 8, right: 2, log: [true, false, true].map((right) => ({ source: 'own', right })) },
        board: { frame: 'puzzle', caption: 'From one of your games', orientation: 'black' },
        dests: positions.simple.dests as Dests,
        buttons: [HINT, { name: 'show', label: 'Show me' }],
      }),
      5000,
    ],
  },
  {
    name: 'review',
    title: 'The talk after the game',
    events: () => {
      const all = positions.won;
      const at = (ply: number) => ({
        scene: 'review' as const,
        game: game(all, { result: 'won', reason: 'Checkmate' }),
        review: { curve: positions.curve, ply, moments: [{ ply: 20, solved: true, id: 1 }, { ply: 30, solved: false, id: 2 }], good: 40 },
        board: { last: squares(all[ply - 1].uci), check: ply === all.length ? ('f8' as Square) : null },
        buttons: [{ name: 'next', label: 'Show me', kind: 'primary' as const }, { name: 'leave', label: 'Leave it for today' }],
      });
      return [
        room(last(all).fen, at(all.length)),
        900,
        tutor('review', [['You won, and the knight on e5 did most of the work. There are two moments I would like to look at.']]),
        5000,
        room(all[20].fen, at(21)),
        6000,
      ];
    },
  },
  {
    name: 'over',
    title: 'You won',
    events: () => {
      const all = positions.won;
      const before = all[all.length - 2];
      const mate = last(all);
      const buttons: Button[] = [{ name: 'start_review', label: 'Look at the game', kind: 'primary' }, { name: 'rematch', label: 'Play Birgit again' }];
      return [
        room(before.fen, { game: game(all.slice(0, -1)), board: { last: squares(before.uci) }, noted: 2 }),
        1400,
        { student: 'move' },
        room(mate.fen, {
          game: game(all, { result: 'won', reason: 'Checkmate', record: { won: 2, lost: 2, drawn: 0 } }),
          board: { last: squares(mate.uci), check: 'f8' },
          mood: 'amused',
          noted: 2,
          buttons,
        }),
        900,
        tutor('result', [['Queen and knight. Nobody can take her on f7, because the knight on e5 looks after her.', arrow('e5', 'f7', 'good')], ['I wrote down two moments. Shall we look at them?']], ['Yes, let us look']),
        9000,
      ];
    },
  },
];

/** Plays the script into a desk. The student's part is played too, unless somebody does it at the desk first. */
export class Script {
  at = 0;
  onchapter: (index: number) => void = () => {};

  private events: WireEvents | null = null;
  private run = 0;
  private state: RoomState | null = null;

  constructor(
    private desk: Desk,
    private speed = 1,
  ) {}

  readonly connect: Connect = (events) => {
    this.events = events;
    return {
      send: (msg) => {
        // The recording cannot answer: a move that is not in the script slides back.
        if (msg.t === 'move' && this.state) events.message(this.state);
        if (msg.t === 'say' || msg.t === 'act') setTimeout(() => events.message({ t: 'error', text: 'This is a recording. It cannot answer you.' }), 300);
      },
      close: () => this.run++,
    };
  };

  async play(from = 0, on = true) {
    const run = ++this.run;
    this.desk.interrupt();
    this.at = from;
    this.onchapter(from);
    for (const e of chapters[from].events()) {
      await this.happen(e);
      if (run !== this.run) return;
    }
    if (on && from + 1 < chapters.length) void this.play(from + 1);
  }

  private async happen(e: Event) {
    if (typeof e === 'number') return this.sleep(e);
    if ('t' in e) {
      if (e.t === 'state') this.state = e;
      return this.events?.message(e);
    }
    if (e.student === 'say') {
      // Pretend that the microphone is open, for the rings.
      const { mic } = this.desk;
      const begin = performance.now();
      const real = mic.level;
      this.desk.interrupt();
      mic.state = 'listening';
      mic.level = () => {
        const t = (performance.now() - begin) / 1000;
        return Math.max(0, 0.62 * Math.abs(Math.sin(t * 9.1) * Math.sin(t * 2.3 + 0.6)) + 0.12 * Math.sin(t * 31));
      };
      await this.sleep(Math.max(1500, e.text.length * 60));
      mic.level = real;
      mic.state = 'idle';
      this.desk.said(e.text);
    } else {
      this.desk.interrupt(); // the state that follows shows what the button or the move did
    }
  }

  private sleep = (ms: number) => new Promise<void>((done) => setTimeout(done, ms / this.speed));
}
