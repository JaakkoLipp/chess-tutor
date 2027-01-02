import '@fontsource-variable/newsreader/opsz.css';
import '@fontsource-variable/schibsted-grotesk';
import { mount } from 'svelte';
import App from './App.svelte';
import { wakeOnFirstTouch } from './lib/audio';
import './styles/tokens.css';
import './styles/base.css';

wakeOnFirstTouch();

// The fonts come from our own server in a few milliseconds. Waiting for them (but not for ever) avoids a page that
// changes its shape right after it appears.
const fonts = ['400 26px "Newsreader Variable"', '400 15px "Schibsted Grotesk Variable"'].map((f) => document.fonts.load(f));
const patience = new Promise((done) => setTimeout(done, 500));

void Promise.race([Promise.all(fonts), patience]).then(() => mount(App, { target: document.getElementById('app')! }));
