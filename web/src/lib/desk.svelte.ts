/** What the browser knows about the desk. The server decides; this file shows it, plays it and passes input on. */

import { read as readFen } from '@lichess-org/chessground/fen';
import type { Shown } from '../board/Board.svelte';
import type { Landing } from '../board/glide';
import { checked, sayMove } from '../board/moves';
import { Mic } from './mic.svelte';
import { Player } from './player';
import type { Button, Color, Connect, Cue, Frame, LogEntry, Mark, Mood, RoomState, ServerMessage, Square, TutorMessage, Wire } from './protocol';
import { prefs } from './prefs.svelte';
import * as sounds from './sounds';
import { curly } from './typeset';

export interface Line {
  id: number;
  who: 'maren' | 'you' | 'foe' | 'heading';
  text: string;
  /** Lines of the same message belong together. */
  msg?: string;
  /** The opponent who said it. */
  name?: string;
  /** When something new began; only headings have it. */
  at?: string;
}

interface Demo {
  fen: string;
  last: Square[] | null;
  frame: Frame;
  caption: string | null;
  scene: boolean;
}

const START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';

const placement = (fen: string) => fen.split(' ')[0];
const squares = (uci: string) => [uci.slice(0, 2), uci.slice(2, 4)] as Square[];
const sideToMove = (fen: string): Color => (fen.split(' ')[1] === 'b' ? 'black' : 'white');

export class Desk {
  room = $state.raw<RoomState | null>(null);
  /** False only after the connection has been gone long enough to matter. */
  online = $state(true);
  error = $state('');

  past = $state.raw<Line[]>([]);
  now = $state.raw<Line | null>(null);
  /** The id of the first line that belongs to this game or lesson; what is older is there, but not in the way. */
  since = $state(0);
  /** Share of the current line that is on screen, 0 to 1. */
  shown = $state(1);
  /** The game has gone on since this line was said, so it steps back. */
  old = $state(false);
  chips = $state.raw<string[]>([]);
  foeLine = $state('');
  /** For screen readers: whole sentences, once. */
  aloud = $state('');

  mine = $state.raw<Mark[]>([]);
  /** Goes up by one whenever Maren reacts without words; the portrait and the rings watch it. */
  nods = $state(0);
  scribbles = $state(0);
  noted = $state(0);
  speaking = $state(false);
  thinking = $state(false);
  /** Her words are here, her voice is not yet. */
  private waiting = $state(false);
  /** Set while the student looks at an earlier position: index into game.moves, -1 for the start. */
  looking = $state<number | null>(null);

  /** A square the student points at in her words. */
  pointed = $state<Square | null>(null);

  readonly player: Player;
  readonly mic = new Mic((text) => this.say(text, 'voice'));

  private demo = $state.raw<Demo | null>(null);
  /** The real position came back after a demonstration: glide, do not move. */
  private returned = $state(false);
  private drawn = $state.raw<{ mark: Mark; on: string }[]>([]);
  private wire: Wire | null = null;
  private lines = 0;
  /** Something new has begun; it gets its line as soon as somebody speaks. */
  private heading: Omit<Line, 'id'> | null = null;
  private lostTimer: ReturnType<typeof setTimeout> | undefined;
  private backTimer: ReturnType<typeof setTimeout> | undefined;

  constructor() {
    this.player = new Player(
      {
        begin: (msg, beat) => this.begin(msg, beat),
        reveal: (share) => (this.shown = share),
        cue: (cue) => this.cue(cue),
        heard: (msg, beat, cut) => this.wire?.send({ t: 'heard', id: msg.id, beat, cut }),
        finish: (cut) => this.finish(cut),
        unsaid: (lines) => {
          for (const text of lines) this.speakLine({ who: 'maren', text });
          this.shown = 1;
        },
      },
      () => (prefs.voice ? prefs.volume : 0),
    );
  }

  /** The position on the screen: a line being played, an earlier move, or the real one. */
  board: Shown | null = $derived.by(() => {
    const room = this.room;
    if (!room) return null;
    const still = { ...room.board, movable: { color: null, dests: {} } };
    const glow = (fen: string) => checked(readFen(fen), sideToMove(fen));
    if (this.demo) return { ...still, ...this.demo, check: glow(this.demo.fen) };
    if (this.looking !== null && room.game) {
      const move = room.game.moves[this.looking] as { uci: string; fen: string } | undefined;
      const fen = move?.fen ?? room.game.start ?? START;
      return { ...still, fen, last: move ? squares(move.uci) : null, check: glow(fen) };
    }
    return this.returned ? { ...room.board, scene: true } : room.board;
  });

  marks: Mark[] = $derived.by(() => {
    const here = placement(this.board?.fen ?? '');
    return this.drawn.filter((d) => d.on === here).map((d) => d.mark);
  });

  /** Which move is on the board: index into game.moves, -1 for the start, null for the last one. */
  seen: number | null = $derived.by(() => {
    const [review, moves] = [this.room?.review, this.room?.game?.moves.length ?? 0];
    if (!review || this.looking !== null) return this.looking;
    return review.ply >= moves ? null : review.ply - 1;
  });
  /** The desk is for talking: nothing on the board matters now, so it steps back. */
  quiet = $derived(this.room?.scene === 'lesson' && !this.room.game && this.room.board.frame === 'game' && !this.demo);

  /** She has been asked and has not answered yet. */
  busy = $derived(this.thinking || this.waiting);
  mood: Mood = $derived(this.mic.state === 'listening' ? 'listening' : this.busy ? 'thinking' : (this.room?.tutor.mood ?? 'calm'));
  buttons: Button[] = $derived(this.room?.buttons ?? []);
  /** A line is being shown that is not the real position. */
  away = $derived(this.demo !== null || this.looking !== null);

  connect(connect: Connect) {
    this.wire ??= connect({
      message: (m) => this.receive(m),
      online: (up) => {
        clearTimeout(this.lostTimer);
        if (up) this.online = true;
        else this.lostTimer = setTimeout(() => (this.online = false), 1500);
      },
    });
  }

  private clicked = { name: '', at: 0 };

  disconnect() {
    this.player.cut();
    this.mic.cancel();
    this.wire?.close();
    this.wire = null;
  }

  // -- what the student does ---------------------------------------------------------------------------------------------

  move(uci: string, ms: number) {
    this.interrupt();
    this.old = true;
    this.wire?.send({ t: 'move', uci, ms, board: this.room?.board.id ?? 0 });
  }

  /** A piece was dropped where it may not go. If there is a reason worth knowing, she says it. */
  refused(from: string, to: string) {
    if (!this.away) this.wire?.send({ t: 'refused', from, to, board: this.room?.board.id ?? 0 });
  }

  say(text: string, via: 'text' | 'voice') {
    const words = text.trim();
    if (!words) return;
    this.interrupt();
    this.said(words);
    this.wire?.send({ t: 'say', text: words, via });
  }

  /** Put the student's words on the screen; Maren begins to think at once. */
  said(text: string) {
    this.speakLine({ who: 'you', text: curly(text) });
    this.shown = 1;
    this.thinking = true;
  }

  act(name: string, args?: Record<string, unknown>) {
    const at = performance.now();
    if (name !== 'goto' && name === this.clicked.name && at - this.clicked.at < 500) return; // a double click is one click
    this.clicked = { name, at };
    this.interrupt();
    this.wire?.send({ t: 'act', name, args });
  }

  sendPrefs(changed: Record<string, unknown>) {
    this.wire?.send({ t: 'prefs', ...changed });
  }

  /** Listen. Whoever starts to speak has the floor. */
  talk(automatic: boolean) {
    this.interrupt();
    void this.mic.start(automatic);
  }

  /** Stop talking and put the real position back. */
  interrupt() {
    this.player.cut();
    this.finish(true);
    this.looking = null;
    this.error = '';
    this.mic.problem = '';
    this.chips = [];
  }

  /** Touching the board while a line is played means: enough, my turn. Her words may go on if only she is talking. */
  touched() {
    if (this.away) this.interrupt();
  }

  /** Look at an earlier position; the last one is the present. */
  look(index: number) {
    const moves = this.room?.game?.moves ?? [];
    // In the talk after the game the server turns the pages, because Maren has to know what is being looked at.
    if (this.room?.scene === 'review') return this.act('goto', { ply: Math.max(0, Math.min(moves.length, index + 1)) });
    if (this.demo) this.interrupt();
    this.looking = index >= moves.length - 1 ? null : Math.max(-1, index);
  }

  // -- what the server says ----------------------------------------------------------------------------------------------

  private receive(m: ServerMessage) {
    switch (m.t) {
      case 'state':
        return this.enter(m);
      case 'tutor':
        // She goes on thinking until the voice is ready and the first word is on the screen (see begin).
        this.waiting = true;
        return this.player.play(m);
      case 'foe':
        this.foeLine = m.text;
        this.aloud = `${this.room?.game?.foe.name ?? 'Your opponent'} says: ${m.text}`;
        if (m.audio) this.player.play({ aside: m.audio });
        return;
      case 'noted':
        this.noted = m.count;
        this.scribbles++;
        sounds.pencil();
        return;
      case 'log':
        return this.recall(m.entries);
      case 'heading':
        this.heading = { who: 'heading', text: m.text, at: m.at };
        return;
      case 'prefs':
        // They have asked her to speak up, to be quiet, to slow down. The settings page asks the server when it opens.
        if (m.voice === undefined || m.voice === prefs.voice) return;
        prefs.voice = m.voice;
        prefs.save();
        if (!m.voice) this.player.hush();
        return;
      case 'error':
        this.thinking = false;
        this.error = m.text;
        return;
    }
  }

  private enter(next: RoomState) {
    const before = this.room;
    const moved = before && placement(before.board.fen) !== placement(next.board.fen);
    if (moved) {
      this.looking = null;
      const here = placement(next.board.fen);
      this.drawn = this.drawn.filter((d) => d.on === here);
    }
    if (before && before.scene !== next.scene) {
      if (next.scene === 'moment' && !next.review) sounds.stopped();
      else if (before.scene !== 'moment') sounds.page();
    }
    if (next.board.check && moved) sounds.check();
    if (before && (before.tutor.mood !== next.tutor.mood || moved)) this.nods++;
    const sits = before?.scene === 'lobby' && next.scene !== 'lobby';
    if (before && (sits || before.game?.id !== next.game?.id)) {
      this.foeLine = '';
      // A new game, a lesson or a round of positions begins with a clean table: what was said before belongs to the past.
      if ((next.game || sits) && !this.speaking) this.stepBack();
      this.since = this.lines + (this.speaking ? 0 : 1);
    }
    // What she said about the last position does not belong under the next one.
    if (before?.cards && next.cards && before.cards.done !== next.cards.done && !this.speaking) this.stepBack();
    this.announce(before, next);
    this.thinking = next.tutor.busy && !this.speaking;
    this.noted = next.noted;
    if (!this.demo) this.returned = false;
    this.room = next;
  }

  /** Her last line joins the ones above it, and the large type is free for what comes next. */
  private stepBack() {
    if (this.now) this.past = [...this.past.slice(-200), this.now];
    if (this.heading) this.past = [...this.past, { id: ++this.lines, ...this.heading }];
    this.heading = null;
    this.now = null;
  }

  /** Say the opponent's move in words, for people who do not see the board. */
  private announce(before: RoomState | null, next: RoomState) {
    const [had, moves] = [before?.game?.moves.length ?? 0, next.game?.moves ?? []];
    if (!before?.game || !next.game || moves.length <= had) return;
    const foes = moves.slice(had).find((_, i) => ((had + i) % 2 === 0 ? 'white' : 'black') !== next.game!.you);
    if (!foes) return;
    const i = moves.indexOf(foes);
    const position = readFen(moves[i - 1]?.fen ?? before.board.fen);
    this.aloud = `${next.game.foe.name}: ${sayMove(foes.uci, position, !!next.board.check)}`;
  }

  private recall(entries: LogEntry[]) {
    if (this.now && entries.length) return; // only useful after a reload, or when everything has been erased
    const lines = entries.map((e): Line => ({ id: ++this.lines, who: e.who === 'maren' || e.who === 'you' ? e.who : e.who ? 'foe' : 'heading', text: e.text, name: e.name, at: e.at }));
    const first = entries.findIndex((e) => e.now && e.who);
    this.since = first < 0 ? this.lines + 1 : lines[first].id;
    this.now = first < 0 ? null : lines.pop()!;
    this.past = lines;
    this.shown = 1;
  }

  // -- the stage the player works on -------------------------------------------------------------------------------------

  private begin(msg: TutorMessage, beat: number) {
    clearTimeout(this.backTimer);
    // New drawings replace the old ones; a message without drawings leaves them where they are.
    if (beat === 0 && msg.beats.some((b) => b.cues.some((c) => c.do !== 'wait'))) this.drawn = [];
    if (beat === 0) {
      this.chips = [];
      this.aloud = msg.beats.map((b) => b.text).join(' ');
    }
    this.speaking = true;
    this.thinking = this.waiting = false;
    this.shown = 0;
    this.speakLine({ who: 'maren', text: msg.beats[beat].text, msg: msg.id });
    if (beat === msg.beats.length - 1) this.chips = msg.chips ?? [];
  }

  private speakLine(line: Omit<Line, 'id'>) {
    this.stepBack();
    this.now = { id: ++this.lines, ...line };
    this.old = false;
  }

  private cue(cue: Cue): number {
    switch (cue.do) {
      case 'arrow':
      case 'ring':
      case 'shade': {
        const on = placement(this.board?.fen ?? '');
        this.drawn = [...this.drawn, { mark: cue, on }];
        return 240;
      }
      case 'clear':
        this.drawn = [];
        return 120;
      case 'play': {
        const frame = (this.demo ?? this.board)?.frame ?? 'game';
        this.looking = null;
        // The caption of the position that comes next belongs to that position, not to the line she is showing now.
        this.demo = { fen: cue.fen, last: squares(cue.uci), frame, caption: this.demo?.caption ?? null, scene: false };
        return 660;
      }
      case 'set':
        this.looking = null;
        this.demo = { fen: cue.fen, last: null, frame: cue.frame, caption: cue.caption || null, scene: true };
        return 700;
      case 'wait':
        return cue.ms;
    }
  }

  private finish(cut: boolean) {
    this.speaking = this.waiting = false;
    clearTimeout(this.backTimer);
    if (!this.demo) return;
    const back = () => {
      this.demo = null;
      this.returned = true;
    };
    // Leave the last position standing for a breath before it glides back.
    if (cut) back();
    else this.backTimer = setTimeout(back, 1100);
  }

  /** A piece has landed on the board. */
  landed(what: Landing, inMs: number) {
    if (what === 'scene') return;
    sounds[what](inMs);
  }
}

export const desk = new Desk();
