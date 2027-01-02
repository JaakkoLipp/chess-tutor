<!-- The end of a game, said once and plainly. Maren does the talking, the buttons below do the rest. -->
<script lang="ts">
  import type { GameState } from '../lib/protocol';
  import { within } from '../screens/parts/words';
  let { game }: { game: GameState } = $props();

  const won = $derived(game.result === 'won');
  const head = $derived({ won: 'You won', drawn: 'A draw', lost: `${game.foe.name} won`, stopped: 'Stopped here' }[game.result ?? 'stopped']);
  const count = $derived(Math.ceil(game.moves.length / 2));
</script>

<section class={['result', { won }]} aria-label="Result">
  <p class="head">{head}</p>
  <dl>
    <div hidden={!game.reason}><dt>How</dt><dd class="how">{game.reason}</dd></div>
    <div><dt>Moves</dt><dd class="tabular">{count}</dd></div>
    {#if game.record}<div><dt>You and {within(game.foe.name)}</dt><dd class="tabular">{game.record.won} : {game.record.lost}{game.record.drawn ? `, ${game.record.drawn} drawn` : ''}</dd></div>{/if}
    {#if game.traps}<div><dt>Traps you saw</dt><dd class="tabular">{game.traps.seen} of {game.traps.set}</dd></div>{/if}
  </dl>
</section>

<style>
  .result {
    padding: 14px 0 16px;
    border-block: 1px solid var(--line);
    animation: appear var(--scene);
  }
  .head {
    font-size: var(--t-5);
    font-weight: 600;
    letter-spacing: -0.01em;
  }
  .won .head {
    color: var(--lamp-text);
  }
  dl {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 26px;
    margin-top: 8px;
  }
  dt {
    font-size: var(--t-1);
    color: var(--ink-2);
  }
  dd {
    font-size: var(--t-3);
  }
  .how::first-letter {
    text-transform: uppercase;
  }
  /* On a phone: one line of facts under the result. */
  @media (max-width: 640px) {
    .result {
      padding: 6px 0 8px;
    }
    .head {
      font-size: var(--t-4);
    }
    dl {
      gap: 0 14px;
      margin-top: 0;
    }
    dt {
      position: absolute;
      clip-path: inset(50%);
    }
    dd {
      font-size: var(--t-2);
      color: var(--ink-2);
    }
    div:nth-child(2) dd::after {
      content: ' moves';
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
