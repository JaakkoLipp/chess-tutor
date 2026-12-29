/** Apostrophes and quotation marks the way a printer sets them: She said “don’t”. The server writes them straight. */
export const curly = (text: string) =>
  text
    .replace(/(^|[\s([{—–-])"/g, '$1“')
    .replace(/"/g, '”')
    .replace(/(^|[\s([{—–“-])'(?=[A-Za-z][^']*')/g, '$1‘')
    .replace(/'/g, '’');

/** Their own words, typed in a hurry: "when i like a move" is stored like that and shown as a sentence. */
export const tidy = (text: string) => text.replace(/\bi\b(?=[’'\s,.;!?]|$)(?!\.\s?e\b)/g, 'I').replace(/^([\s“"‘(]*)([a-z])(?![1-8]\b)/, (_, before: string, first: string) => before + first.toUpperCase());

/** For JSON.parse: every text that comes from the server. */
export const typeset = (_: string, value: unknown) => (typeof value === 'string' ? curly(value) : value);
