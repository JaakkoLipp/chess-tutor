<!-- A small board that only shows a position: no coordinates, no last move, no hint that something is going on. -->
<script lang="ts">
  import { read } from '@lichess-org/chessground/fen';
  import { pieceVar, usePieces } from '../../board/pieceset';
  import type { Color } from '../../lib/protocol';

  let { fen, side, label }: { fen: string; side: Color; label: string } = $props();
  usePieces();

  const pieces = $derived(
    [...read(fen)].map(([key, p]) => {
      const [file, rank] = [key.charCodeAt(0) - 97, Number(key[1]) - 1];
      const [x, y] = side === 'white' ? [file, 7 - rank] : [7 - file, rank];
      return { key, x, y, drawing: pieceVar(p.color, p.role) };
    }),
  );
</script>

<div class="still" role="img" aria-label={label}>
  {#each pieces as p (p.key)}<i style:left="{p.x * 12.5}%" style:top="{p.y * 12.5}%" style:background-image={p.drawing}></i>{/each}
</div>

<style>
  .still {
    position: relative;
    aspect-ratio: 1;
    border-radius: 2px;
    background: conic-gradient(var(--square-dark) 25%, var(--square-light) 0 50%, var(--square-dark) 0 75%, var(--square-light) 0) 0 0 / 25% 25%;
  }
  i {
    position: absolute;
    width: 12.5%;
    height: 12.5%;
    background-size: contain;
  }
</style>
