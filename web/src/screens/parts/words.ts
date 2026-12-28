/** Small pieces of plain English that several screens need. */

import type { ClubPerson, Game, Homework } from '../../lib/api';

const NUMBERS = ['none', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];

/** Numbers up to ten are words, as in a book. */
export const number = (n: number) => NUMBERS[n] ?? String(n);
export const cap = (s: string) => s.slice(0, 1).toUpperCase() + s.slice(1);
/** "Your game with the Locksmith": inside a sentence a visitor's article is small. */
export const within = (name: string) => name.replace(/^The /, 'the ');
export const count = (n: number, one: string, many = `${one}s`) => `${n ? number(n) : 'no'} ${n === 1 ? one : many}`;

export function outcome(g: Game): string {
  if (!g.result) return `Unfinished, at move ${g.moves}`;
  if (g.result === 'stopped') return `Stopped ${g.reason ?? ''}`.trim();
  const how = !g.reason ? '' : g.result !== 'drawn' && /^(checkmate|resignation)$/.test(g.reason) ? ` by ${g.reason}` : ` (${g.reason})`;
  return `${{ won: 'Won', lost: 'Lost', drawn: 'A draw' }[g.result]}${how}, ${count(g.moves, 'move')}`;
}

export function score({ record: r, met }: ClubPerson): string {
  if (!r) return met ? 'You have not finished a game with each other yet.' : 'You have not played each other yet.';
  const parts = [r.won && `won ${number(r.won)}`, r.lost && `lost ${number(r.lost)}`, r.drawn && `drawn ${number(r.drawn)}`].filter(Boolean) as string[];
  return `So far you have ${parts.length > 1 ? `${parts.slice(0, -1).join(', ')} and ${parts.at(-1)}` : parts[0]}.`;
}

export function progress(h: Homework): string {
  if (h.kind === 'game') return h.done >= h.target ? 'Played.' : 'Not played yet.';
  if (h.done >= h.target) return h.target === 1 ? 'Done, it is solved.' : `Done, ${h.target === 2 ? 'both' : `all ${number(h.target)}`} are solved.`;
  return h.done ? `${cap(number(h.done))} of ${number(h.target)} solved.` : 'None solved yet.';
}
