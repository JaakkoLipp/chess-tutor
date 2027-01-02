/** The one AudioContext of the page. Browsers keep it silent until the first click or key, so everybody asks here first. */

let context: AudioContext | undefined;

export function audio(): AudioContext {
  context ??= new AudioContext({ latencyHint: 'interactive' });
  return context;
}

/** True when sound can really be heard now. */
export async function awake(): Promise<boolean> {
  if (!navigator.userActivation?.hasBeenActive) return false;
  const ctx = audio();
  if (ctx.state === 'suspended') await Promise.race([ctx.resume(), new Promise((done) => setTimeout(done, 200))]);
  return ctx.state === 'running';
}

/** Wake the context inside the first gesture; later it may not be allowed. */
export function wakeOnFirstTouch() {
  const wake = () => {
    void audio().resume();
    for (const e of ['pointerdown', 'keydown'] as const) window.removeEventListener(e, wake, true);
  };
  for (const e of ['pointerdown', 'keydown'] as const) window.addEventListener(e, wake, true);
}
