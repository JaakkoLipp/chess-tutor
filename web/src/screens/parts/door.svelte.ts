/**
 * What is said at the door. The desk's store keeps the latest line, wherever it was said; Home may only show what belongs
 * there: her greeting, the talk that follows it, and her last words after a game or a lesson that is over. Remembered for
 * this tab, so that a reload does not empty the room.
 */

import { desk, type Line } from '../../lib/desk.svelte';

const KEY = 'luft.door';

function restore(): Line[] {
  try {
    const lines = JSON.parse(sessionStorage.getItem(KEY) ?? '[]') as Line[];
    return lines.map((l, i) => ({ ...l, id: i - lines.length })); // numbers begin anew after a reload; stay out of their way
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
      sessionStorage.setItem(KEY, JSON.stringify(this.lines));
    } catch {
      // A private window may refuse; then a reload starts with an empty line.
    }
  }
}

export const door = new Door();
