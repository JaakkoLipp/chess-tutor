<!-- What the pawn becomes: four pieces in a strip that hangs from the promotion square. -->
<script lang="ts">
  import type { Color, Role } from '@lichess-org/chessground/types';
  import { onMount } from 'svelte';
  import { PROMOTIONS } from './moves';
  import { pieceVar } from './pieceset';

  interface Props {
    color: Color;
    at: { x: number; y: number };
    onpick: (role: Role, letter: string) => void;
    oncancel: () => void;
  }
  let { color, at, onpick, oncancel }: Props = $props();

  let strip: HTMLElement;
  onMount(() => strip.querySelector('button')?.focus({ preventScroll: true }));

  function onkeydown(e: KeyboardEvent) {
    const buttons = [...strip.querySelectorAll('button')];
    const i = buttons.indexOf(document.activeElement as HTMLButtonElement);
    const step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    const letter = PROMOTIONS.find((p) => p.letter === e.key.toLowerCase());
    if (step) buttons[(i + step + 4) % 4].focus();
    else if (letter) onpick(letter.role, letter.letter);
    else if (e.key === 'Escape') oncancel();
    else return;
    e.preventDefault();
    e.stopPropagation();
  }
</script>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
<div class="veil" onclick={oncancel} onpointerdown={(e) => e.stopPropagation()}></div>
<div class={['strip', { up: at.y > 3 }]} style:--x={at.x} role="menu" tabindex="-1" aria-label="What should the pawn become?" bind:this={strip} {onkeydown}>
  {#each PROMOTIONS as p (p.role)}
    <button role="menuitem" aria-label={p.role} style:background-image={pieceVar(color, p.role)} onpointerdown={(e) => e.stopPropagation()} onclick={() => onpick(p.role, p.letter)}></button>
  {/each}
</div>

<style>
  .veil {
    position: absolute;
    inset: 0 auto auto 0;
    width: var(--fit, 100%);
    height: var(--fit, 100%);
    z-index: 20;
    background: rgb(var(--shadow) / 0.34);
    border-radius: 3px;
    animation: appear var(--quick) backwards;
  }
  .strip {
    position: absolute;
    top: 0;
    left: calc(var(--x) * var(--square));
    width: var(--square);
    z-index: 21;
    display: flex;
    flex-direction: column;
    background: var(--square-light);
    border-radius: 5px;
    box-shadow: 0 0 0 1.5px var(--mark-you), 0 14px 30px -8px rgb(var(--shadow) / 0.6);
    animation: unroll var(--calm) var(--ease) backwards;
  }
  .strip.up {
    top: auto;
    bottom: 0;
    flex-direction: column-reverse;
    transform-origin: bottom;
  }
  button {
    aspect-ratio: 1;
    background: center / 92% no-repeat;
    border-radius: 5px;
    transition: background-color var(--quick);
  }
  button + button {
    box-shadow: 0 -1px rgb(18 37 44 / 0.12);
  }
  .up button + button {
    box-shadow: 0 1px rgb(18 37 44 / 0.12);
  }
  button:hover,
  button:focus-visible {
    background-color: color-mix(in srgb, var(--mark-you) 26%, transparent);
    outline: none;
  }
  @keyframes unroll {
    from {
      opacity: 0;
      clip-path: inset(0 0 75% 0 round 5px);
    }
    to {
      clip-path: inset(-40px -40px -60px -40px);
    }
  }
  .strip.up {
    animation-name: unroll-up;
  }
  @keyframes unroll-up {
    from {
      opacity: 0;
      clip-path: inset(75% 0 0 0 round 5px);
    }
    to {
      clip-path: inset(-40px -40px -60px -40px);
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
