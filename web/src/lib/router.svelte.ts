/** The smallest router that does the job: the part after # is the screen. */

const read = () => location.hash.replace(/^#\/?/, '').split('?')[0];

class Route {
  path = $state(read());
  constructor() {
    window.addEventListener('hashchange', () => (this.path = read()));
  }
}

export const route = new Route();

export function go(path: string) {
  location.hash = `/${path}`;
}
