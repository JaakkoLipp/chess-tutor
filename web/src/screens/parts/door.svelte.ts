/**
 * What is said at the door. The desk's store keeps the latest line, wherever it was said; Home may only show what belongs
 * there: her greeting, the talk that follows it, and her last words after a game or a lesson that is over. Remembered for
 * a few hours, because she greets only once: a reload would leave her silent. Not longer, because what she said about
 * today is not true tomorrow; and the end of a talk only for a quarter of an hour.
 */

import { desk, type Line } from '../../lib/desk.svelte';

const KEY = 'luft.door';
const HOLDS = 3 * 60 * 60 * 1000; // ms
const TALK = 15 * 60 * 1000; // the end of a talk makes no sense for longer, without what came before it

function restore(): Line[] {
  try {
    const { at, lines } = JSON.parse(localStorage.getItem(KEY) ?? '{"at":0,"lines":[]}') as { at: number; lines: Line[] };
    const talk = new Set(lines.map((l) => l.msg)).size > 1; // more than her greeting
    return Date.now() - at > (talk ? TALK : HOLDS) ? [] : lines.map((l, i) => ({ ...l, id: i - lines.length })); // numbers begin anew after a reload; stay out of their way
  } catch {
    return [];
  }
}

class Door {
  lines = $state.raw<Line[]>(restore());
  private seen = 0;

  constructor() {
    $effect.root(() => {
      $effect(() => this.follow());
    });
  }

  private follow() {
    const [line, room, waiting] = [desk.now, desk.room, desk.thinking];
    if (!line || !room || line.id === this.seen || line.who === 'foe') return;
    this.seen = line.id;
    // Without a message id it was read back from the log after a reload, and nobody knows where it was said.
    if (line.who === 'maren' ? !line.msg : !waiting) return;
    const over = room.lesson ? room.lesson.steps.every((s) => s.done) : room.scene === 'game' && !!room.game?.result;
    this.lines = room.scene === 'lobby' || over ? [...this.lines.slice(-5), line] : [];
    try {
      localStorage.setItem(KEY, JSON.stringify({ at: Date.now(), lines: this.lines }));
    } catch {
      // A private window may refuse; then a reload starts without her words.
    }
  }
}

export const door = new Door();
