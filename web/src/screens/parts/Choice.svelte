<!-- One of a few: plain words, and half a line about what each of them means. -->
<script lang="ts" generics="T extends string">
  interface Props {
    name: string;
    legend: string;
    options: { value: T; label: string; text: string }[];
    value: T;
    onpick: (value: T) => void;
  }
  let { name, legend, options, value, onpick }: Props = $props();
</script>

<fieldset>
  <legend class="sr-only">{legend}</legend>
  {#each options as o (o.value)}
    <label>
      <input type="radio" {name} value={o.value} checked={o.value === value} onchange={() => onpick(o.value)} />
      <i></i><b>{o.label}</b><span>{o.text}</span>
    </label>
  {/each}
</fieldset>

<style>
  fieldset {
    margin: 0;
    padding: 0;
    border: 0;
  }
  label {
    display: grid;
    grid-template-columns: 18px minmax(84px, max-content) 1fr;
    align-items: baseline;
    column-gap: 12px;
    padding: 8px 0;
    cursor: pointer;
  }
  input {
    position: absolute;
    opacity: 0;
    pointer-events: none;
  }
  i {
    align-self: start;
    margin-top: 0.25em; /* the middle of the first line */
    width: 16px;
    height: 16px;
    border-radius: 50%;
    border: 1.5px solid color-mix(in oklab, var(--ink-2) 70%, transparent);
    transition: border var(--quick);
  }
  input:checked + i {
    border: 5px solid var(--sky);
  }
  input:focus-visible + i {
    outline: 2px solid var(--sky);
    outline-offset: 3px;
  }
  b {
    font-weight: 500;
  }
  input:checked ~ b {
    font-weight: 600;
  }
  span {
    color: var(--ink-2);
    font-size: var(--t-2);
  }
  label:hover i {
    border-color: var(--sky);
  }
</style>
