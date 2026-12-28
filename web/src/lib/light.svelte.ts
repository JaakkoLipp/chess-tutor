/** The light in the room: follows the clock, or stays where the student put it. */

import { lightAt, prefs } from './prefs.svelte';

class Light {
  private hour = $state(new Date().getHours());
  now = $derived(lightAt(prefs.light, this.hour));

  /** Keep <html> in step. Call once, from the root component. */
  follow() {
    $effect(() => {
      document.documentElement.dataset.light = this.now;
      document.querySelector('meta[name=theme-color]')?.setAttribute('content', this.now === 'morning' ? '#E8EDEE' : '#0E1B21');
    });
    $effect(() => {
      const timer = setInterval(() => (this.hour = new Date().getHours()), 60_000);
      return () => clearInterval(timer);
    });
  }
}

export const light = new Light();
