/** A day and a time the way people say them: "today, 19:20", "yesterday, 19:20", "Tuesday, 19:20", "12 December". */
export function when(at: string, now = new Date()): string {
  const then = new Date(at);
  if (Number.isNaN(then.getTime())) return '';
  const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const days = Math.round((midnight(now) - midnight(then)) / 86_400_000);
  const time = then.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  if (days === 0) return `today, ${time}`;
  if (days === 1) return `yesterday, ${time}`;
  if (days > 1 && days < 7) return `${then.toLocaleDateString('en-GB', { weekday: 'long' })}, ${time}`;
  return then.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
}
