/**
 * What the screens ask the server for. `ask('today')` gives an object whose `data` is null until the answer is there, and
 * whose `failed` says that none came. Answers are kept, so a screen you come back to is complete at once and then brought
 * up to date.
 */

import { createSubscriber } from 'svelte/reactivity';
import type { Color, Wishes } from './protocol';
import { typeset } from './typeset';

export interface Homework {
  kind: 'positions' | 'game';
  text: string;
  target: number;
  done: number;
  foe: string | null;
}
export interface Offer {
  kind: 'game' | 'lesson' | 'review' | 'positions' | 'play';
  title: string;
  line: string;
  button: string;
  act: string;
  args: Record<string, unknown>;
}
export interface Game {
  id: number;
  at: string;
  when: string;
  foe: string;
  foe_id: string;
  rating: number | null;
  you: Color;
  /** Null while it is unfinished; "stopped" is the short game of the first lesson. */
  result: 'won' | 'lost' | 'drawn' | 'stopped' | null;
  reason: string | null;
  moves: number;
  moments: number;
  /** Moments nobody has talked about yet. */
  open: number;
  /** Your chance to win before each half move; null where nobody looked. */
  curve: (number | null)[];
  /** Half moves that lie before this game, for games from a set position. */
  first: number;
  lesson: boolean;
}
export interface GameDetail {
  id: number;
  moments: { id: number; ply: number; words: string; solved: number }[];
}
interface Level {
  level: number;
  give: number;
  /** False until enough of your moves have been seen for the number to mean something. */
  known: boolean;
  levels: { at: string; level: number }[];
}
export interface Today extends Level {
  name: string;
  lessons: number;
  waiting: number;
  homework: Homework | null;
  offers: Offer[];
  last: Game | null;
  takeaway: { text: string; source: string } | null;
  goal: string | null;
}
export interface Skill {
  id: string;
  name: string;
  rating: number;
  n: number;
  /** 0 = never seen, 1 = well known. The fog is what is missing. */
  sure: number;
  history: number[];
  what: string;
  habit: string;
  tried: number;
  right: number;
  games: number;
  now: boolean;
  practice: boolean;
}
export interface SkillMap extends Level {
  skills: Skill[];
}
export interface ClubPerson {
  id: string;
  name: string;
  rating: number;
  job: string;
  line: string;
  visitor: boolean;
  /** Visitors only: the name of the skill they test. */
  attacks: string | null;
  record: { won: number; lost: number; drawn: number } | null;
  /** You have sat across from each other before, if only in a lesson or for half a game. */
  met: boolean;
}
export interface People {
  regulars: ClubPerson[];
  visitors: ClubPerson[];
  level: number;
}
export interface PastLesson {
  number: number;
  when: string;
  goal: string | null;
  why: string | null;
  takeaway: string | null;
  own_words: boolean;
  homework: { text: string; target: number; done: number; checked: number } | null;
  steps: { source: string; right: boolean }[];
}
export interface Lessons {
  number: number;
  goal: { skill: string; what: string; habit: string; why: string; again: boolean } | null;
  homework?: Homework | null;
  past: PastLesson[];
}
export interface Card {
  id: number;
  fen: string;
  you: Color;
  foe: string;
  when: string | null;
  stage: number;
  state: 'waiting' | 'coming' | 'learned';
  due: string;
}
export interface Positions {
  cards: Card[];
  waiting: number;
  homework: Homework | null;
  themes: { id: string; name: string; what: string }[];
}
export interface Note {
  id: number;
  kind: 'goal' | 'about' | 'takeaway';
  text: string;
  when: string;
  source: string;
}
export interface Notebook {
  notes: Note[];
  errors: { family: string; error: string | null; n: number }[];
  mistakes: { id: number; when: string; foe: string; what: string; words: string; solved: boolean; game: number | null; ply: number }[];
  waiting: number;
}
export interface Settings extends Wishes {
  llm: { api: string; model: string; has_key: boolean };
}
/** Speaking or listening. `why`: a sentence about what is missing. */
export interface Speech {
  ready: boolean;
  loading: boolean;
  why: string;
}
export interface Status {
  llm: { ready: boolean; model: string; calls: number; cost: number; trouble: string };
  voice: { speak: Speech; listen: Speech };
}

interface Answers {
  today: Today;
  map: SkillMap;
  people: People;
  games: Game[];
  lessons: Lessons;
  positions: Positions;
  notebook: Notebook;
  settings: Settings;
  status: Status;
  [game: `games/${number}`]: GameDetail;
}

/** One request. Rejects when there is no answer or not a good one. */
export async function call<T>(method: 'GET' | 'PUT' | 'DELETE', path: string, body?: unknown): Promise<T> {
  const init = body === undefined ? { method } : { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
  const answer = await fetch(`/api/${path}`, init);
  if (!answer.ok) throw new Error(`${path}: ${answer.status}`);
  return JSON.parse(await answer.text(), typeset) as T;
}

const kept = new Map<string, unknown>();
/** After everything has been erased: what was on the screens is about somebody who is gone. */
export const forget = () => kept.clear();

export class Ask<T> {
  private value: T | null;
  private broken = false;
  private changed = () => {};
  private listen = createSubscriber((update) => {
    this.changed = update;
    return () => (this.changed = () => {});
  });

  constructor(private path: string) {
    this.value = (kept.get(path) as T | undefined) ?? null;
    void this.load();
  }

  get data(): T | null {
    this.listen();
    return this.value;
  }
  /** Nothing to show at all. Old data is better than an error, so a failed refresh stays quiet. */
  get failed(): boolean {
    this.listen();
    return this.broken && !this.value;
  }

  async load() {
    try {
      this.put(await call<T>('GET', this.path));
    } catch {
      this.broken = true;
      this.changed();
    }
  }

  /** What the server has just told us in another answer. */
  put(value: T) {
    this.value = value;
    this.broken = false;
    kept.set(this.path, value);
    this.changed();
  }
}

export const ask = <K extends keyof Answers & string>(path: K) => new Ask<Answers[K]>(path);
