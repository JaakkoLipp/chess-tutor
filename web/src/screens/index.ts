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
import SkillMap from './Map.svelte';
import Soon from './Soon.svelte';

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

const soon = (path: string, label: string, icon: IconName, text: string, scenes?: SceneName[]): Screen => ({
  path,
  view: Soon as unknown as Screen['view'],
  props: { title: label, text },
  rail: { label, icon },
  scenes,
});

export const screens: Screen[] = [
  { path: '', view: Home, rail: { label: 'Home', icon: 'window' } },
  soon('play', 'Play', 'pawn', 'The people you can play against will sit here.', ['game', 'moment', 'explore', 'review']),
  soon('lesson', 'Lesson', 'lamp', 'Today’s lesson will wait for you here.', ['lesson']),
  soon('positions', 'Positions', 'squares', 'Moments from your own games will come back here.', ['cards']),
  { path: 'map', view: SkillMap, rail: { label: 'Map', icon: 'contours' } },
  soon('notebook', 'Notebook', 'notebook', 'What Maren has written down about your games will be here.'),
  soon('settings', 'Settings', 'dials', 'Light, sound, voice and how often Maren may interrupt.'),
  { path: 'desk', view: Desk },
];
