// The state of the session, as `mote serve` keeps it. The app reads `display`, which the picks agent sets, and writes
// `client`, which is its own part: a write there starts no turn and costs no tokens.

export type Response = 'booked' | 'not_for_me' | 'more_like_this';

export type Pick = {
  name: string;
  town: string;
  region: string;
  drive_minutes: number;
  price_from?: number | null; // absent when the host's site states no price: a merge patch drops a null
  sleeps: number;
  min_nights: number;
  manager: string;
  booking_url: string;
  photos: string[];
  why: string;
  description: string;
  month: string;
  weekend: string;
  nights: number;
};

export type Display = { month?: string; weekend?: string; nights?: number; picks?: Record<string, Pick> };

export type Client = {
  push_token?: string;
  responses?: Record<string, { response: Response; at: number }>;
  verdicts?: Record<string, { text: string; at: number }>;
};

export type State = { at?: number; display?: Display; client?: Client };

type Patch<T> = { [K in keyof T]?: T[K] extends object | undefined ? Patch<NonNullable<T[K]>> | null : T[K] | null };

const API = (process.env.EXPO_PUBLIC_API_URL ?? '').replace(/\/$/, '');
const KEY = process.env.EXPO_PUBLIC_APP_KEY ?? '';
const USER = process.env.EXPO_PUBLIC_USER ?? '';

export const configured = Boolean(USER);
/** Only the phone app has the key. Without it the app reads, as anyone may: the picks, and what was chosen. */
export const canWrite = Boolean(KEY);

const url = (query = '') => `${API}/v1/state?user=${encodeURIComponent(USER)}${query}`;
const headers: Record<string, string> = KEY ? { Authorization: `Bearer ${KEY}` } : {};

/** The state, whole. With `at`, the answer comes when the state is another one, or after `wait` seconds. */
export async function readState(at?: number, wait = 0, signal?: AbortSignal): Promise<State> {
  const answer = await fetch(url(at === undefined ? '' : `&at=${at}&wait=${wait}`), { headers, signal });
  if (answer.status === 404) return {}; // no picks were ever set, and the app wrote nothing yet
  if (!answer.ok) throw new Error(answer.status === 401 ? 'The app key is wrong.' : `The agent answered ${answer.status}.`);
  return answer.json();
}

/** Write the app's part of the state: a merge patch of `client`. The answer is the new state. */
export async function writeClient(patch: Patch<Client>): Promise<State> {
  if (!canWrite) throw new Error('This copy of the app only reads.');
  const answer = await fetch(url(), { method: 'PATCH', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify({ client: patch }) });
  if (!answer.ok) throw new Error(`The agent answered ${answer.status}.`);
  return answer.json();
}
