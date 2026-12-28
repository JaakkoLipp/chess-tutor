/** Apostrophes and quotation marks the way a printer sets them: She said “don’t”. The server writes them straight. */
export const curly = (text: string) =>
  text
    .replace(/(^|[\s([{—–-])"/g, '$1“')
    .replace(/"/g, '”')
    .replace(/(^|[\s([{—–“-])'(?=[A-Za-z][^']*')/g, '$1‘')
    .replace(/'/g, '’');

/** For JSON.parse: every text that comes from the server. */
export const typeset = (_: string, value: unknown) => (typeof value === 'string' ? curly(value) : value);
