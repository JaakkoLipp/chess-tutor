<!--
  Maren's face. She answers everything within a moment, mostly without words: her look changes, a ring goes out,
  and when she writes something down for later you see the pencil move. A tap on her turns her voice off and on.
-->
<script lang="ts">
  import { onMount } from 'svelte';
  import type { Mood } from '../lib/protocol';
  import Face from './Face.svelte';
  import Icon from './Icon.svelte';

  interface Props {
    mood: Mood;
    scribbles: number;
    voice?: boolean;
    /** Without it she is a picture and not a button. */
    onvoice?: () => void;
    el?: HTMLElement;
  }
  let { mood, scribbles, voice = true, onvoice, el = $bindable() }: Props = $props();

  // "leaning" has no picture of its own: she comes a little closer.
  const look = $derived(mood === 'calm' || mood === 'leaning' ? '' : mood);
  // Her looks are fetched before they are needed, so that she can react at once.
  onMount(() => {
    for (const file of __FACES__) if (file.startsWith('maren')) new Image().src = `/people/${file}.webp`;
  });

  const label = $derived(voice ? 'Turn her voice off' : 'Turn her voice on');
</script>

<svelte:element
  this={onvoice ? 'button' : 'div'}
  class={['maren', { leaning: mood === 'leaning' || mood === 'concerned', silent: !voice }]}
  bind:this={el}
  aria-label={onvoice && `Maren. ${label}`}
  title={onvoice && label}
  onclick={onvoice}
  role={onvoice ? 'button' : undefined}
>
  <span class="face"><Face id="maren" name="Maren" mood={look} /></span>
  {#if onvoice}<span class="voice"><Icon name={voice ? 'sound' : 'mute'} size={18} /></span>{/if}
  {#if scribbles}
    {#key scribbles}
      <svg class="note" viewBox="0 0 60 34" aria-hidden="true">
        <path pathLength="1" d="M4 13c5-7 8-8 9-6s-4 9-1 9 6-10 10-10-3 9 0 10 6-9 10-9-2 8 1 9 6-7 9-6 1 5 5 4" />
        <path pathLength="1" d="M6 25c9-3 22-3 38-2" />
      </svg>
    {/key}
  {/if}
</svelte:element>

<style>
  .maren {
    position: relative;
    display: block;
    width: var(--portrait, 120px);
    height: var(--portrait, 120px);
    border-radius: 50%;
  }
  .maren:focus-visible {
    border-radius: 50%;
  }
  .face {
    display: block;
    width: 100%;
    height: 100%;
    border-radius: 50%;
    overflow: hidden;
    transition: scale var(--scene) var(--ease);
  }
  .leaning .face {
    scale: 1.045;
  }
  .voice {
    position: absolute;
    right: 3%;
    bottom: 3%;
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 50%;
    background: var(--sheet);
    color: var(--ink);
    opacity: 0;
    transition: opacity var(--quick);
  }
  .silent .voice,
  .maren:focus-visible .voice {
    opacity: 1;
  }
  @media (hover: hover) {
    .maren:hover .voice {
      opacity: 1;
    }
  }
  .note {
    position: absolute;
    left: calc(100% - 6px);
    bottom: 4%;
    width: 62px;
    fill: none;
    stroke: var(--lamp-fill);
    stroke-width: 2;
    stroke-linecap: round;
    animation: leave 700ms 1700ms forwards;
  }
  .note path {
    stroke-dasharray: 1 1;
    stroke-dashoffset: 1;
    animation: write 620ms ease-in-out forwards;
  }
  .note path + path {
    animation-duration: 180ms;
    animation-delay: 660ms;
  }
  @keyframes write {
    to {
      stroke-dashoffset: 0;
    }
  }
  @keyframes leave {
    to {
      opacity: 0;
    }
  }
</style>
