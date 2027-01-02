/**
 * All screens of the app. To add or replace one: write a component in this folder and name it here, nothing else.
 * Every screen gets the prop `desk` (lib/desk.svelte.ts): `desk.room` is the server's state, `desk.act(...)` a button.
 */

import '@fontsource-variable/newsreader/opsz-italic.css'; // your own sentences and the names on the map
import type { Component } from 'svelte';
import type { Desk as DeskStore } from '../lib/desk.svelte';
import type { SceneName } from '../lib/protocol';
import type { IconName } from '../parts/Icon.svelte';
import Desk from './Desk.svelte';
import Home from './Home.svelte';
import Lesson from './Lesson.svelte';
import SkillMap from './Map.svelte';
import Notebook from './Notebook.svelte';
import Play from './Play.svelte';
import Positions from './Positions.svelte';
import Settings from './Settings.svelte';

export interface Screen {
  /** What stands after `#/` in the address. */
  path: string;
  view: Component<{ desk: DeskStore }>;
  /** Extra props, for screens that share a component. */
  props?: Record<string, unknown>;
  /** Its place in the rail. Without one the screen exists but is not listed. */
  rail?: { label: string; icon: IconName };
  /** While one of these scenes is on, the rail entry leads to the desk, where it is happening. */
  scenes?: SceneName[];
}

export const screens: Screen[] = [
  { path: '', view: Home, rail: { label: 'Home', icon: 'window' } },
  { path: 'play', view: Play, rail: { label: 'Play', icon: 'pawn' }, scenes: ['game', 'moment', 'explore', 'review'] },
  { path: 'lesson', view: Lesson, rail: { label: 'Lesson', icon: 'lamp' }, scenes: ['lesson'] },
  { path: 'positions', view: Positions, rail: { label: 'Positions', icon: 'squares' }, scenes: ['cards'] },
  { path: 'map', view: SkillMap, rail: { label: 'Map', icon: 'contours' } },
  { path: 'notebook', view: Notebook, rail: { label: 'Notebook', icon: 'notebook' } },
  { path: 'settings', view: Settings, rail: { label: 'Settings', icon: 'dials' } },
  { path: 'desk', view: Desk },
];
