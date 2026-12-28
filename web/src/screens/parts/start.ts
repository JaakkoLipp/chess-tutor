/** Starting things at the desk from another screen. */

import type { Desk } from '../../lib/desk.svelte';
import { go } from '../../lib/router.svelte';
import { within } from './words';

export const busy = (desk: Desk) => !!desk.room && desk.room.scene !== 'lobby';

const last = { wish: '', at: -Infinity };

/** True when the answer is still to come. The app leads to the desk as soon as the room has changed. */
export function start(desk: Desk, name: string, args?: Record<string, unknown>): boolean {
  const running = busy(desk);
  const wish = name + JSON.stringify(args ?? {});
  const now = performance.now();
  // A double click is one wish, not two games.
  if (wish !== last.wish || now - last.at > 900) desk.act(name, args);
  Object.assign(last, { wish, at: now });
  // What was asked for may be on the board already. Then the room does not change, so we go there ourselves.
  if (running) go('desk');
  return !running;
}

/** What becomes of the thing that is running when another one is started. Empty when there is nothing to say. */
export function leaves(desk: Desk): string {
  const { scene, lesson, game } = desk.room ?? {};
  if (!scene || scene === 'lobby') return '';
  if (lesson) return 'The lesson you are in stops here and starts again next time.';
  if (scene !== 'review' && game && !game.result && game.moves.length > 1) return `Your game with ${within(game.foe.name)} is kept. You can go on with it later.`;
  return '';
}
