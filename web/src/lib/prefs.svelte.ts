/** Settings that live in this browser. The ones the server cares about are also sent to it (see Desk.sendPrefs). */

export type Light = 'auto' | 'morning' | 'evening';

const KEY = 'luft.prefs';

class Prefs {
  light = $state<Light>('auto');
  /** Loudness of everything, 0 to 1. */
  volume = $state(0.8);
  sounds = $state(true);
  voice = $state(true);

  constructor() {
    try {
      Object.assign(this, JSON.parse(localStorage.getItem(KEY) ?? '{}'));
    } catch {
      // Private windows may refuse storage; the defaults are fine.
    }
  }

  save() {
    const { light, volume, sounds, voice } = this;
    try {
      localStorage.setItem(KEY, JSON.stringify({ light, volume, sounds, voice }));
    } catch {
      // As above.
    }
  }
}

export const prefs = new Prefs();

/** 07 to 18 is morning; the lamp is on for the rest of the day. */
export const lightAt = (light: Light, hour: number): 'morning' | 'evening' => (light !== 'auto' ? light : hour >= 7 && hour < 18 ? 'morning' : 'evening');
