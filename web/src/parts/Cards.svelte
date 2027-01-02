<!-- A set of positions: what it is, and one mark for each of them. A miss is an open ring, not a red cross. -->
<script lang="ts">
  import type { CardsState } from '../lib/protocol';
  let { cards, brief = false }: { cards: CardsState; brief?: boolean } = $props();

  const over = $derived(cards.done >= cards.total);
  const marks = $derived(Array.from({ length: cards.total }, (_, i) => (i === cards.done ? 'now' : i > cards.done ? 'later' : cards.log?.[i]?.right === false ? 'missed' : 'right')));
  const words = $derived(over ? `${cards.right ?? cards.total} of ${cards.total} found` : `${cards.done + 1} of ${cards.total}`);
</script>

<div class={['cards', { brief }]}>
  {#if !brief}<p class="title"><b>{cards.title || 'Your positions'}</b></p>{/if}
  <div class="far">
    {#if cards.total <= 24}<ol aria-hidden="true">{#each marks as mark, i (i)}<li class={mark}></li>{/each}</ol>{/if}
    <p class="tabular">{words}</p>
  </div>
</div>

<style>
  .cards {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
  }
  .title {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  b {
    font-weight: 600;
    font-size: 1rem;
  }
  .far,
  ol {
    display: flex;
    align-items: center;
  }
  .far {
    flex: none;
    gap: 16px;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  ol {
    gap: 7px;
  }
  li {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    box-shadow: inset 0 0 0 1.5px var(--line);
    transition: background-color var(--calm), box-shadow var(--calm);
  }
  .right {
    background: var(--good);
    box-shadow: none;
  }
  .missed {
    box-shadow: inset 0 0 0 2px var(--good);
  }
  .now {
    background: var(--ink);
    box-shadow: none;
  }
  @media (max-width: 640px) {
    .far {
      gap: 10px;
    }
    ol {
      gap: 4px;
    }
    li {
      width: 7px;
      height: 7px;
    }
  }
</style>
