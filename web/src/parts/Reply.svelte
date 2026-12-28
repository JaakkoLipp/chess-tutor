<!-- The student's side of the conversation: what fits the moment, the talk button, and a line to write on. -->
<script lang="ts">
  import type { Desk } from '../lib/desk.svelte';
  import type { Button } from '../lib/protocol';
  import { go } from '../lib/router.svelte';
  import Icon from './Icon.svelte';

  let { desk }: { desk: Desk } = $props();

  let text = $state('');
  let pressed = $state(0); // when the finger or key went down; 0 when it is up

  /** Nothing is going on: the ways to start something. */
  const doors: Button[] = [
    { name: 'open', label: 'Play someone', args: { path: 'play' }, kind: 'primary' },
    { name: 'open', label: 'A lesson', args: { path: 'lesson' } },
    { name: 'open', label: 'Your positions', args: { path: 'positions' } },
  ];
  const choices = $derived(desk.room?.scene === 'lobby' && !desk.buttons.length ? doors : desk.buttons);

  const TAP = 350; // a shorter press is a tap: listen until the student stops talking
  const listening = $derived(desk.mic.state === 'listening' || desk.mic.state === 'asking');
  const note = $derived(desk.mic.problem || desk.error || (desk.online ? '' : 'The connection is gone. Trying again.'));
  const placeholder = $derived(listening ? 'Listening' : desk.mic.state === 'writing' ? 'Writing it down' : 'Say it or type it');

  function down() {
    if (listening) return void desk.mic.stop(); // the second tap
    pressed = performance.now();
    desk.talk(false);
  }

  function up() {
    if (!pressed) return;
    const held = performance.now() - pressed;
    pressed = 0;
    if (held < TAP) desk.mic.letGo();
    else void desk.mic.stop();
  }

  function send(e: Event) {
    e.preventDefault();
    if (!text.trim()) return;
    desk.say(text, 'text');
    text = '';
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

<div class="reply">
  <div class="offers">
    {#if desk.chips.length}
      <div class="chips">
        {#each desk.chips as chip (chip)}<button class="chip" onclick={() => desk.say(chip, 'text')}>{chip}</button>{/each}
      </div>
    {/if}
    <div class="choices" data-count={choices.length}>
      {#each choices as b (b.name + b.label)}
        <button class={['choice', { primary: b.kind === 'primary' }]} onclick={() => (b.name === 'open' ? go(b.args!.path as string) : desk.act(b.name, b.args))}>{b.label}</button>
      {/each}
    </div>
  </div>

  <form class="bar" onsubmit={send}>
    <button
      type="button"
      class={['talk', { listening, writing: desk.mic.state === 'writing' }]}
      aria-label={listening ? 'Stop and send' : 'Talk'}
      title="Tap, or hold Space, and talk"
      onpointerdown={(e) => {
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
      <Icon name={listening ? 'stop' : 'mic'} size={30} />
    </button>
    <div class={['line', { listening }]}>
      <input bind:value={text} {placeholder} aria-label="Say something to Maren" maxlength="600" autocomplete="off" enterkeyhint="send" oninput={() => desk.speaking && desk.interrupt()} />
      <button class={['send', { ready: text.trim() }]} aria-label="Send" tabindex={text.trim() ? 0 : -1}><Icon name="send" size={22} /></button>
    </div>
  </form>
  <p class="note" role="status">{#if note}<span class="problem">{note}</span>{:else if listening}<span>{pressed ? 'Let go to send' : 'Stops by itself when you pause'}</span>{:else}<span class="keys">Hold <kbd>Space</kbd> to talk</span>{/if}</p>
</div>

<style>
  .reply {
    display: grid;
    grid-template-columns: minmax(0, 1fr); /* otherwise the text field's own width stretches it */
    gap: 14px;
  }
  /* Always as high as two rows, so that the words above stay where they are when the buttons change. */
  .offers {
    display: grid;
    align-content: end;
    gap: 8px;
    min-height: var(--offers, 88px);
  }
  .chips {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .choices {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
  }
  .choices[data-count='1'] {
    grid-template-columns: max-content;
  }
  .choices[data-count='2'],
  .choices[data-count='4'] {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .choice,
  .chip {
    height: 40px;
    padding: 0 8px;
    border-radius: 8px;
    font-weight: 550;
    white-space: nowrap;
    background: color-mix(in oklab, var(--line) 42%, transparent);
    transition: background-color var(--quick);
    animation: appear var(--calm) backwards;
  }
  .choices[data-count='1'] .choice {
    padding-inline: 22px;
  }
  .choice:active,
  .chip:active {
    background: var(--line);
  }
  /* Ink, not amber: there is one amber button, and it is the one you talk with. */
  .choice.primary {
    background: var(--ink);
    color: var(--air);
  }
  .chip {
    padding-inline: 14px;
    background: none;
    box-shadow: inset 0 0 0 1px color-mix(in oklab, var(--sky) 45%, transparent);
    color: var(--sky);
    font-weight: 450;
  }
  .bar {
    display: flex;
    align-items: center;
    gap: 16px;
  }
  .talk {
    position: relative;
    flex: none;
    display: grid;
    place-items: center;
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: var(--lamp-fill);
    color: var(--on-lamp);
    touch-action: none;
    -webkit-user-select: none;
    user-select: none;
    transition: background-color var(--calm), color var(--calm);
  }
  .talk.listening,
  .talk.writing {
    background: var(--sky);
    color: var(--on-sky);
  }
  .talk.listening :global(path) {
    fill: currentColor;
  }
  .talk:focus-visible {
    border-radius: 50%;
  }
  .line {
    flex: 1;
    display: flex;
    align-items: center;
    min-width: 0;
    height: 48px;
    border-bottom: 1.5px solid color-mix(in oklab, var(--ink-2) 55%, transparent);
    transition: border-color var(--quick);
  }
  .line:focus-within,
  .line.listening {
    border-color: var(--sky);
  }
  input {
    flex: 1;
    min-width: 0;
    height: 100%;
    padding: 0;
    border: 0;
    outline: none;
    background: none;
    font-size: var(--t-4);
    color: var(--ink);
    caret-color: var(--sky);
  }
  input::placeholder {
    color: var(--ink-2);
    opacity: 1;
  }
  .send {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    margin-right: -8px;
    color: var(--sky);
    opacity: 0;
    transition: opacity var(--quick);
  }
  .send.ready {
    opacity: 1;
  }
  .note {
    min-height: 20px;
    margin-left: 84px;
    margin-top: -12px;
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .problem {
    color: var(--danger-text);
  }
  kbd {
    font: inherit;
    font-weight: 600;
  }
  @media not ((hover: hover) and (pointer: fine)) {
    .keys {
      display: none;
    }
  }
  /* Only for pointers that can hover: on a touch screen the colour would stick to the last button. */
  @media (hover: hover) {
    .choice:hover {
      background: color-mix(in oklab, var(--line) 78%, transparent);
    }
    .choice.primary:hover {
      background: color-mix(in oklab, var(--ink) 86%, var(--air));
    }
    .chip:hover {
      background: color-mix(in oklab, var(--sky) 9%, transparent);
    }
    .talk:not(.listening, .writing):hover {
      background: color-mix(in oklab, var(--lamp-fill) 90%, var(--ink));
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }

  /* In the hand: the talk button under the right thumb, and room only for what has something to say. */
  @media (max-width: 640px) {
    .reply {
      --offers: 0;
      gap: 10px;
    }
    .choice {
      height: 38px;
      font-size: 0.875rem;
    }
    .choices {
      gap: 6px;
    }
    .choice {
      padding: 0 4px;
      font-size: clamp(0.8125rem, 0.4rem + 1.8vw, 0.875rem);
    }
    .bar {
      flex-direction: row-reverse;
      gap: 14px;
    }
    .talk {
      width: 64px;
      height: 64px;
    }
    .note {
      min-height: 0;
      margin: 0;
    }
    .note:has(.keys) {
      display: none;
    }
  }
</style>
