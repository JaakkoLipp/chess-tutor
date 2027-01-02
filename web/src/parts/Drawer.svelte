<!--
  What does not fit on a small screen: the whole conversation and the score sheet. It covers the words and leaves the
  board free, so that you can walk through the moves and see them.
-->
<script lang="ts">
  import type { Desk } from '../lib/desk.svelte';
  import Icon from './Icon.svelte';
  import Moves from './Moves.svelte';
  import Transcript from './Transcript.svelte';

  let { desk }: { desk: Desk } = $props();

  let sheet: HTMLDialogElement;
  let open = $state(false);
  let tab = $state<'talk' | 'moves'>('talk');
  const game = $derived(desk.room?.game);
  const shown = $derived(game ? tab : 'talk');

  function show() {
    open = true;
    sheet.showModal();
  }
</script>

{#snippet head(name: 'talk' | 'moves', label: string)}
  <button role="tab" aria-selected={shown === name} class={{ here: shown === name }} onclick={() => (tab = name)}>{label}</button>
{/snippet}

<button class="opener" aria-label="Conversation and moves" onclick={show}><Icon name="menu" size={22} /></button>

<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<dialog bind:this={sheet} aria-label="Conversation and moves" onclose={() => (open = false)} onclick={(e) => e.target === sheet && sheet.close()}>
  {#if open}
    <div class="inner">
      <div class="head">
        <div role="tablist">{@render head('talk', 'Conversation')}{#if game}{@render head('moves', 'Moves')}{/if}</div>
        <button class="close" aria-label="Close" onclick={() => sheet.close()}><Icon name="close" size={22} /></button>
      </div>
      <div class="body" role="tabpanel">
        {#if shown === 'moves' && game}
          <Moves moves={game.moves} looking={desk.looking} onlook={(i) => desk.look(i)} />
        {:else}
          <Transcript lines={desk.now ? [...desk.past, desk.now] : desk.past} foe={game?.foe.name} headed />
        {/if}
      </div>
    </div>
  {/if}
</dialog>

<style>
  .opener,
  .close {
    display: grid;
    place-items: center;
    flex: none;
    width: 44px;
    height: 44px;
    margin-right: -10px;
    color: var(--ink-2);
  }
  dialog {
    width: 100%;
    max-width: none;
    height: max(300px, 100dvh - var(--board) - var(--strip) - var(--gap) - env(safe-area-inset-top) - 10px);
    max-height: none;
    margin: auto 0 0;
    padding: 0;
    border: 0;
    background: var(--sheet);
    color: var(--ink);
    box-shadow: 0 -18px 44px -30px rgb(var(--shadow) / 0.7);
    transition:
      translate var(--scene) var(--ease),
      overlay var(--scene) allow-discrete,
      display var(--scene) allow-discrete;
    translate: 0 100%;
  }
  dialog[open] {
    translate: 0 0;
  }
  @starting-style {
    dialog[open] {
      translate: 0 100%;
    }
  }
  dialog::backdrop {
    background: none;
  }
  .inner {
    display: flex;
    flex-direction: column;
    height: 100%;
    max-width: 640px;
    margin-inline: auto;
    padding: 0 18px env(safe-area-inset-bottom);
  }
  .head {
    display: flex;
    justify-content: space-between;
    align-items: center;
    height: 54px;
    flex: none;
  }
  .head [role='tablist'] {
    display: flex;
    gap: 22px;
  }
  .head [role='tab'] {
    height: 44px;
    color: var(--ink-2);
    font-weight: 550;
    border-bottom: 2px solid transparent;
  }
  .head .here {
    color: var(--ink);
    border-color: var(--ink);
  }
  .body {
    flex: 1;
    min-height: 0;
    display: flex;
    flex-direction: column;
    padding-bottom: 14px;
  }
  .body > :global(*) {
    flex: 1;
  }
</style>
