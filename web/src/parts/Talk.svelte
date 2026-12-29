<!-- The button to talk with. Hold it, or hold Space, while you speak; or tap it and just stop speaking. -->
<script lang="ts">
  import type { Desk } from '../lib/desk.svelte';
  import Icon from './Icon.svelte';

  /** `round`: the big one at the desk. `held`: a finger or the key is down, so letting go sends it. */
  let { desk, round = false, held = $bindable(false) }: { desk: Desk; round?: boolean; held?: boolean } = $props();

  const TAP = 350; // a shorter press is a tap: listen until the student stops talking
  let since = 0;
  const listening = $derived(desk.mic.state === 'listening' || desk.mic.state === 'asking');

  function down() {
    if (listening) return void desk.mic.stop(); // the second tap
    since = performance.now();
    held = true;
    desk.talk(false);
  }

  function up() {
    if (!held) return;
    held = false;
    if (performance.now() - since < TAP) desk.mic.letGo();
    else void desk.mic.stop();
  }

  /** Space talks from anywhere on the page, except where a space is meant. */
  const typing = (e: KeyboardEvent) => e.target instanceof HTMLElement && (/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName) || (e.target.tagName === 'BUTTON' && e.target.matches(':focus-visible')));

  function onkeydown(e: KeyboardEvent) {
    if (e.code === 'Space' && !typing(e) && !e.metaKey && !e.ctrlKey && !e.altKey) {
      e.preventDefault();
      if (!e.repeat) down();
    } else if (e.key === 'Escape' && listening) {
      desk.mic.cancel();
    }
  }
  function onkeyup(e: KeyboardEvent) {
    if (e.code === 'Space') up();
  }
</script>

<svelte:window {onkeydown} {onkeyup} onblur={up} />

<button
  type="button"
  class={['talk', { round, listening, writing: desk.mic.state === 'writing' }]}
  aria-label={listening ? 'Stop and send' : 'Talk to Maren'}
  title="Tap, or hold Space, and talk"
  onpointerdown={(e) => {
    if (e.button) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    down();
  }}
  onpointerup={up}
  onpointercancel={up}
  onclick={(e) => {
    // Pointers are dealt with above; this is Enter on the focused button.
    if (e.detail === 0) listening ? void desk.mic.stop() : desk.talk(true);
  }}
>
  <Icon name={listening ? 'stop' : 'mic'} size={round ? 30 : 21} />
</button>

<style>
  .talk {
    position: relative;
    flex: none;
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    color: var(--ink-2);
    touch-action: none;
    -webkit-user-select: none;
    user-select: none;
    transition: background-color var(--calm), color var(--calm);
  }
  .listening,
  .writing {
    color: var(--sky);
  }
  .round {
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: var(--lamp-fill);
    color: var(--on-lamp);
  }
  .round.listening,
  .round.writing {
    background: var(--sky);
    color: var(--on-sky);
  }
  .round.listening :global(path) {
    fill: currentColor;
  }
  .round:focus-visible {
    border-radius: 50%;
  }
  /* Only for pointers that can hover: on a touch screen the colour would stick to the last button. */
  @media (hover: hover) {
    .talk:not(.round):hover {
      color: var(--sky);
    }
    .round:not(.listening, .writing):hover {
      background: color-mix(in oklab, var(--lamp-fill) 90%, var(--ink));
    }
  }
  @media (max-width: 640px) {
    .round {
      width: 64px;
      height: 64px;
    }
  }
</style>
