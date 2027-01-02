<!-- The task from the last lesson, and how it honestly stands. The numbers are counted by the server. -->
<script lang="ts">
  import type { Homework } from '../../lib/api';
  import { progress } from './words';
  let { task }: { task: Homework } = $props();
</script>

<div>
  <p class="small">Homework</p>
  <p>{task.text}</p>
  <p class="small stands">
    {#if task.kind === 'positions'}<span aria-hidden="true">{#each { length: task.target }, i}<i class={{ on: i < task.done }}></i>{/each}</span>{/if}
    {progress(task)}
  </p>
</div>

<style>
  p + p {
    padding-top: 3px;
  }
  .small {
    font-size: var(--t-2);
    color: var(--ink-2);
  }
  .stands {
    display: flex;
    align-items: center;
    gap: 9px;
  }
  span {
    display: flex;
    gap: 5px;
  }
  i {
    width: 9px;
    height: 9px;
    border-radius: 50%;
    box-shadow: inset 0 0 0 1.5px var(--sky);
  }
  .on {
    background: var(--sky);
  }
</style>
