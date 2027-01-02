/** The WebSocket protocol from docs/ARCHITECTURE.md, as types. The server owns all state; this file owns none. */

export type Color = 'white' | 'black';
export type File = 'a' | 'b' | 'c' | 'd' | 'e' | 'f' | 'g' | 'h';
export type Rank = '1' | '2' | '3' | '4' | '5' | '6' | '7' | '8';
export type Square = `${File}${Rank}`;

export type SceneName = 'lobby' | 'game' | 'moment' | 'explore' | 'cards' | 'lesson' | 'review';
export type Mood = 'calm' | 'leaning' | 'thinking' | 'listening' | 'amused' | 'concerned';
export type Frame = 'game' | 'whatif' | 'simple' | 'puzzle';
/** idea = Maren's ink, danger, good, you = the student's ink. */
export type Tone = 'idea' | 'danger' | 'good' | 'you';

export interface BoardState {
  id: number;
  fen: string;
  orientation: Color;
  last?: Square[] | null;
  check?: Square | null;
  movable: { color: Color | 'both' | null; dests: Partial<Record<Square, Square[]>> };
  frame: Frame;
  caption?: string | null;
}

export interface Person {
  id: string;
  name: string;
  rating?: number | null;
  line?: string;
  job?: string;
  /** Visitors only: the skill they test. */
  attacks?: string | null;
}

export interface PlayedMove {
  san: string;
  uci: string;
  fen: string;
}

export interface GameState {
  id: number | string;
  foe: Person;
  you: Color;
  /** Where the game began, when that is not the usual starting position. */
  start?: string | null;
  moves: PlayedMove[];
  /** From the student's side. A short game in a lesson is `stopped`. */
  result?: 'won' | 'lost' | 'drawn' | 'stopped' | null;
  reason?: string | null;
  /** Your score against this person so far. */
  record?: { won: number; lost: number; drawn: number } | null;
  /** Against visitors: traps they have set, and how many of them you saw coming. */
  traps?: { seen: number; set: number } | null;
}

export interface LessonState {
  title: string;
  goal: string;
  steps: { label: string; done: boolean; now: boolean }[];
  minutes?: number;
}

/** The talk after a game. Plies count half moves; the position at ply p is the one after p half moves. */
export interface ReviewState {
  /** Your chance to win before move i, 0 to 100, for i = 0 to the number of moves. Null where nobody has looked. */
  curve: (number | null)[];
  /** The position on the board. */
  ply: number;
  /** The moves worth talking about, by the ply they were played at (counted from the start of chess, not of the game). */
  moments: { ply: number; solved: boolean; id: number }[];
  /** The move she wrote down because it was good, counted in the same way. */
  good: number | null;
}

export interface CardsState {
  title?: string;
  done: number;
  total: number;
  right?: number;
  /** One entry for each position that is finished. */
  log?: { source: string; right: boolean }[];
}

export interface Button {
  name: string;
  label: string;
  args?: Record<string, unknown>;
  kind?: 'primary' | 'quiet';
}

export type Mark =
  | { do: 'arrow'; from: Square; to: Square; tone: Tone }
  | { do: 'ring'; squares: Square[]; tone: Tone }
  | { do: 'shade'; squares: Square[]; tone: Tone };

export type Cue =
  | Mark
  | { do: 'clear' }
  | { do: 'play'; uci: string; fen: string }
  | { do: 'set'; fen: string; frame: Frame; caption?: string }
  | { do: 'wait'; ms: number };

export interface RoomState {
  t: 'state';
  scene: SceneName;
  board: BoardState;
  game?: GameState | null;
  lesson?: LessonState | null;
  cards?: CardsState | null;
  review?: ReviewState | null;
  tutor: { mood: Mood; busy: boolean };
  buttons: Button[];
  /** What to look out for. strength 1 = beginner, 0 = faded out; `after`: ms the student first looks for themselves. */
  /** She has asked "shall we?", and no button says yes to it yet. */
  offer?: boolean;
  overlays: { threats: Mark[]; weak: Square[]; strength: number; after?: number };
  noted: number;
}

export interface Beat {
  text: string;
  audio?: string | null;
  cues: Cue[];
}

export interface TutorMessage {
  t: 'tutor';
  id: string;
  act: string;
  beats: Beat[];
  /** Things the student might answer; tapping one says it. */
  chips?: string[];
}

export interface LogEntry {
  who: string; // 'maren', 'you', the id of an opponent, or nothing for a heading
  text: string;
  at?: string;
  name?: string; // of the opponent
  now?: boolean; // said since the student sat down for what is going on
}

/** Settings that can also be changed by asking her. */
export interface Wishes {
  name: string;
  voice: boolean;
  pace: number;
  interrupts: 'none' | 'few' | 'some' | 'many';
  overlays: 'auto' | 'on' | 'off';
}

export type ServerMessage =
  | RoomState
  | TutorMessage
  | { t: 'foe'; text: string; who?: string; audio?: string | null }
  | { t: 'noted'; count: number }
  | { t: 'log'; entries: LogEntry[] }
  | { t: 'heading'; text: string; at: string }
  | ({ t: 'prefs' } & Partial<Wishes>)
  | { t: 'error'; text: string };

export type ClientMessage =
  | { t: 'hello' }
  | { t: 'move'; uci: string; ms: number; board: number }
  | { t: 'refused'; from: string; to: string; board: number }
  | { t: 'say'; text: string; via: 'text' | 'voice' }
  | { t: 'act'; name: string; args?: Record<string, unknown> }
  | { t: 'heard'; id: string; beat: number; cut: boolean }
  | ({ t: 'prefs' } & Record<string, unknown>);

/** One end of the conversation. The real one is a WebSocket, the other one is the script in mock.ts. */
export interface Wire {
  send(msg: ClientMessage): void;
  close(): void;
}
export interface WireEvents {
  message(msg: ServerMessage): void;
  online(up: boolean): void;
}
export type Connect = (events: WireEvents) => Wire;
