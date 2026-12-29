<!-- The head of a lesson: what it is, what it is for, and how far you are. Takes the place of the opponent's strip. -->
<script lang="ts">
  import type { LessonState } from '../lib/protocol';
  /** `brief`: only how far you are, for a game or a set of positions inside the lesson. */
  let { lesson, brief = false }: { lesson: LessonState; brief?: boolean } = $props();
  const now = $derived(lesson.steps.findIndex((s) => s.now));
</script>

<div class={['lesson', { brief }]}>
  {#if !brief}
    <div class="what">
      <p class="title"><b>{lesson.title}</b>{#if lesson.minutes}<span class="tabular">{lesson.minutes} min</span>{/if}</p>
      <p class="goal">{lesson.goal}</p>
    </div>
  {/if}
  <ol aria-label="Steps of this lesson">
    {#each lesson.steps as step, i (i)}
      <li class={{ done: step.done, now: step.now }} aria-current={step.now ? 'step' : undefined}><span class="sr-only">{step.label}{step.done ? ', done' : ''}</span></li>
    {/each}
  </ol>
  {#if now >= 0}<p class="step">{lesson.steps[now].label}</p>{/if}
</div>

<style>
  .lesson {
    display: grid;
    grid-template-columns: 1fr auto;
    grid-template-rows: auto auto;
    align-content: center;
    column-gap: 20px;
    height: 100%;
  }
  .what {
    grid-row: span 2;
    min-width: 0;
  }
  .title {
    display: flex;
    align-items: baseline;
    gap: 9px;
    line-height: 1.3;
  }
  b {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    font-weight: 600;
    font-size: 1rem;
  }
  .title span {
    flex: none;
  }
  .title span,
  .goal,
  .step {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .goal {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
  ol {
    display: flex;
    align-items: center;
    justify-content: flex-end;
    gap: 5px;
    height: 21px;
  }
  li {
    width: 26px;
    height: 3px;
    border-radius: 2px;
    background: var(--line);
    transition: background-color var(--calm);
  }
  li.done {
    background: var(--ink-2);
  }
  li.now {
    background: var(--lamp-fill);
  }
  .step {
    text-align: right;
  }
  .brief {
    grid-template-columns: auto;
  }
  .brief li {
    width: 18px;
  }
  @media (max-width: 640px) {
    .lesson {
      column-gap: 14px;
    }
    ol {
      grid-row: span 2;
      height: auto;
    }
    li {
      width: 16px;
    }
    .brief li {
      width: 12px;
    }
    .step,
    .title span {
      display: none;
    }
  }
</style>
