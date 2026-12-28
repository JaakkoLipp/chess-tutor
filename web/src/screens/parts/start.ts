/** Starting things at the desk from another screen. */

import type { Desk } from '../../lib/desk.svelte';
import { go } from '../../lib/router.svelte';

export const busy = (desk: Desk) => !!desk.room && desk.room.scene !== 'lobby';

export function start(desk: Desk, name: string, args?: Record<string, unknown>) {
  const running = busy(desk);
  desk.act(name, args);
  // From an idle room the app leads to the desk by itself. When something was running it does not notice the change.
  if (running) go('desk');
}

/** What becomes of the thing that is running when another one is started. Empty when there is nothing to say. */
export function leaves(desk: Desk): string {
  const { scene, lesson, game } = desk.room ?? {};
  if (!scene || scene === 'lobby') return '';
  if (lesson) return 'The lesson you are in stops here and starts again next time.';
  if (scene !== 'review' && game && !game.result && game.moves.length > 1) return `Your game with ${game.foe.name} is kept. You can go on with it later.`;
  return '';
}
