const SHORT = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

const day = (iso: string) => {
  const [y, m, d] = iso.split('-').map(Number);
  return new Date(y, m - 1, d);
};

/** "Dec 18 – 20", or "Jan 30 – Feb 1". */
export function weekendSpan(friday: string, nights: number) {
  const from = day(friday);
  const to = new Date(from.getFullYear(), from.getMonth(), from.getDate() + nights);
  const end = to.getMonth() === from.getMonth() ? `${to.getDate()}` : `${SHORT[to.getMonth()]} ${to.getDate()}`;
  return `${SHORT[from.getMonth()]} ${from.getDate()} – ${end}`;
}

export function isOver(friday: string, nights: number) {
  const from = day(friday);
  return Date.now() > new Date(from.getFullYear(), from.getMonth(), from.getDate() + nights, 12).getTime();
}

/** "2 h 15 min", "3 h" or "45 min". */
export function drive(minutes: number) {
  const h = Math.floor(minutes / 60);
  const m = Math.round((minutes % 60) / 5) * 5;
  return h ? (m ? `${h} h ${m} min` : `${h} h`) : `${m} min`;
}

export const nights = (n: number) => (n === 1 ? '1 night' : `${n} nights`);
