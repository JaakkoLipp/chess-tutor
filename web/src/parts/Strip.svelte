<!-- One side of the board: who sits there, and what they have taken. -->
<script lang="ts">
  import type { Snippet } from 'svelte';
  import type { Color, Person } from '../lib/protocol';
  import Captured from './Captured.svelte';
  import Face from './Face.svelte';
  import { pieceVar } from '../board/pieceset';

  interface Props {
    color: Color;
    fen: string;
    /** The opponent; without one this is the student's own strip. */
    foe?: Person;
    /** What the opponent has just said, in place of the line about them. */
    said?: string;
    turn: boolean;
    /** A set-up position: counting what is missing from it would mean nothing. */
    bare?: boolean;
    children?: Snippet;
  }
  let { color, fen, foe, said = '', turn, bare = false, children }: Props = $props();
</script>

<div class={['strip', { turn, mine: !foe }]}>
  {#if foe}
    <span class="face"><Face id={foe.id} name={foe.name} /></span>
    <div class="who">
      <p class="name"><b>{foe.name}</b>{#if foe.rating}<span class="tabular">{foe.rating}</span>{/if}<i class="dot" title="To move"></i></p>
      {#key said}<p class={['line', { said: !!said }]}>{said ? `“${said}”` : (foe.line ?? foe.job ?? '')}</p>{/key}
    </div>
  {:else}
    <span class="face own" style:background-image={pieceVar(color, 'king')}></span>
    <div class="who">
      <p class="name"><b>You</b>{#if bare}<span>{color === 'white' ? 'White' : 'Black'}</span>{/if}<i class="dot" title="Your move"></i></p>
    </div>
  {/if}
  <div class="right">
    {#if !bare}<Captured {fen} by={color} />{/if}
    {@render children?.()}
  </div>
</div>

<style>
  .strip {
    display: flex;
    align-items: center;
    gap: 12px;
    min-width: 0;
    height: 100%;
  }
  .face {
    flex: none;
    width: 44px;
    height: 44px;
    border-radius: 4px;
    background: center / 88% no-repeat;
  }
  .own {
    width: 34px;
    height: 34px;
    margin-left: 2px;
    background-color: color-mix(in oklab, var(--line) 55%, transparent);
  }
  .who {
    flex: 1;
    min-width: 0;
  }
  .name {
    display: flex;
    align-items: center;
    gap: 8px;
    line-height: 1.25;
  }
  b {
    font-weight: 600;
    font-size: 1rem;
  }
  .name span {
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  .line {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    font-size: var(--t-2);
    color: var(--ink-2);
    animation: appear var(--calm);
  }
  .said {
    color: var(--ink);
  }
  /* Whose move it is: one still dot. */
  .dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: var(--ink-2);
    opacity: 0;
    transition: opacity var(--calm);
  }
  .mine .dot {
    background: var(--sky);
  }
  .turn .dot {
    opacity: 1;
  }
  .right {
    display: flex;
    align-items: center;
    gap: 14px;
    flex: none;
  }
  @media (max-width: 640px) {
    .strip {
      gap: 10px;
    }
    .face:not(.own) {
      width: 40px;
      height: 40px;
    }
    /* What the opponent says may take two lines; the line about them may not. */
    .said {
      display: -webkit-box;
      -webkit-box-orient: vertical;
      -webkit-line-clamp: 2;
      line-clamp: 2;
      white-space: normal;
      line-height: 1.2;
    }
    /* While the game stands still the frame's label needs the second line. */
    :global(.desk.moment) .said {
      -webkit-line-clamp: 1;
      line-clamp: 1;
    }
    .right {
      gap: 8px;
    }
    /* The student's strip carries the moves as well: how much they are ahead is enough. */
    .mine :global(.captured .kind) {
      display: none;
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
