<!-- A line to answer Maren on, away from the desk: type, or talk. -->
<script lang="ts">
  import type { Desk } from '../../lib/desk.svelte';
  import Icon from '../../parts/Icon.svelte';
  import Talk from '../../parts/Talk.svelte';

  let { desk, hint = 'Say it or type it' }: { desk: Desk; hint?: string } = $props();

  let text = $state('');
  const chips = $derived([...(desk.room?.offer ? ['Yes, please'] : []), ...desk.chips]);
  const listening = $derived(desk.mic.state === 'listening' || desk.mic.state === 'asking');
  const placeholder = $derived(listening ? 'Listening' : desk.mic.state === 'writing' ? 'Writing it down' : hint);
  const note = $derived(desk.mic.problem || desk.error || (desk.online ? '' : 'The connection is gone. Trying again.'));

  function send(e: SubmitEvent) {
    e.preventDefault();
    if (!text.trim()) return;
    desk.say(text, 'text');
    text = '';
  }
</script>

<div class="answer">
  {#if chips.length}
    <div class="chips">
      {#each chips as chip (chip)}<button onclick={() => desk.say(chip, 'text')}>{chip}</button>{/each}
    </div>
  {/if}
  <form class={{ listening }} onsubmit={send}>
    <span class="mic"><Talk {desk} /></span>
    <input bind:value={text} {placeholder} aria-label="Say something to Maren" maxlength="600" autocomplete="off" enterkeyhint="send" oninput={() => desk.speaking && desk.interrupt()} />
    <button class={['send', { ready: text.trim() }]} aria-label="Send" tabindex={text.trim() ? 0 : -1}><Icon name="send" size={21} /></button>
  </form>
  {#if note}<p role="status">{note}</p>{/if}
</div>

<style>
  form {
    display: flex;
    align-items: center;
    height: 52px;
    border-bottom: 1px solid var(--line);
    transition: border-color var(--quick);
  }
  form:focus-within,
  .listening {
    border-color: var(--sky);
  }
  .send {
    display: grid;
    place-items: center;
    flex: none;
    width: 44px;
    height: 44px;
    margin-right: -12px;
    color: var(--sky);
    opacity: 0;
    transition: opacity var(--quick);
  }
  .mic {
    margin-left: -12px;
  }
  .ready {
    opacity: 1;
  }
  input {
    flex: 1;
    min-width: 0;
    height: 100%;
    padding: 0 4px;
    border: 0;
    outline: none;
    background: none;
    font-size: 1rem;
    caret-color: var(--sky);
  }
  input::placeholder {
    color: var(--ink-2);
    opacity: 1;
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    padding-bottom: 8px;
  }
  .chips button {
    min-height: 40px;
    padding: 0 14px;
    border-radius: 8px;
    box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--sky) 45%, transparent);
    color: var(--sky);
  }
  p {
    padding-top: 8px;
    font-size: var(--t-2);
    color: var(--danger-text);
  }
</style>
