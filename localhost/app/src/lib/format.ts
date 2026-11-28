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

const PHONE = /(\+?1[\s.-]?)?(\(?\d{3}\)?[\s.-]?)?\d{3}[\s.-]?\d{4}/;
const EDGE = /^[\s,;:·•|()–—-]+|[\s,;:·•|()–—-]+$/g;

/** "Ridge Property Management, 845-555-0102" as the name, the number as "(845) 555-0102", and the number to call. */
export function contact(manager: string): { name: string; phone?: string; tel?: string } {
  const found = manager.match(PHONE);
  if (!found) return { name: manager };
  const digits = found[0].replace(/\D/g, '').replace(/^1(?=\d{10}$)/, '');
  const [phone, tel] =
    digits.length === 10
      ? [`(${digits.slice(0, 3)}) ${digits.slice(3, 6)}-${digits.slice(6)}`, `tel:+1${digits}`]
      : [`${digits.slice(0, 3)}-${digits.slice(3)}`, `tel:${digits}`];
  return { name: manager.replace(found[0], '').replace(EDGE, ''), phone, tel };
}
