import { existsSync, readdirSync } from 'node:fs';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig } from 'vitest/config';

const server = process.env.LUFT_SERVER ?? 'http://127.0.0.1:8011';

const people = new URL('./public/people/', import.meta.url);
const faces = existsSync(people) ? readdirSync(people).filter((f) => f.endsWith('.webp')).map((f) => f.slice(0, -5)) : [];

export default defineConfig({
  plugins: [svelte()],
  define: { __FACES__: JSON.stringify(faces) },
  server: {
    proxy: {
      '/api': server,
      '/ws': { target: server, ws: true },
    },
  },
  build: {
    target: 'es2022',
    // One student, one local server: a single small bundle beats a waterfall of chunks.
    chunkSizeWarningLimit: 700,
  },
  test: { include: ['src/**/*.test.ts'] },
});
