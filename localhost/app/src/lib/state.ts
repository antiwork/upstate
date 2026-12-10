// The state of the session, as `mote serve` keeps it. The app reads `display`, which the picks agent sets, and writes
// `client`, which is its own part: a write there starts no turn and costs no tokens. Each account has its own.
import { call, Refused } from './api';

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
  dates?: 'open' | 'taken'; // read from the host's own calendar for this weekend; absent when it could not be read
  nights_total?: number; // the rates of the nights of the stay, before fees and taxes, when the calendar states them
  also_on_airbnb?: boolean;
  lat?: number; // where the house is, when the verifier found it on the map
  lng?: number;
};

export type Display = {
  month?: string;
  weekend?: string;
  nights?: number;
  home?: { lat: number; lng: number }; // where the person starts from, the middle of their region
  picks?: Record<string, Pick>;
};

export type Client = {
  push_token?: string;
  responses?: Record<string, { response: Response; at: number }>;
  verdicts?: Record<string, { text: string; at: number }>;
};

export type State = { at?: number; display?: Display; client?: Client };

type Patch<T> = { [K in keyof T]?: T[K] extends object | undefined ? Patch<NonNullable<T[K]>> | null : T[K] | null };

/** The state of the account that is signed in, whole. With `at`, the answer comes when the state is another one, or
 *  after `wait` seconds. */
export async function readState(at?: number, wait = 0, signal?: AbortSignal): Promise<State> {
  try {
    return await call<State>('GET', at === undefined ? '/v1/state' : `/v1/state?at=${at}&wait=${wait}`, undefined, signal);
  } catch (e) {
    if (e instanceof Refused && e.status === 404) return {}; // no picks were ever set, and the app wrote nothing yet
    throw e;
  }
}

/** Write the app's part of the state: a merge patch of `client`. The answer is the new state. */
export function writeClient(patch: Patch<Client>): Promise<State> {
  return call<State>('PATCH', '/v1/state', { client: patch });
}
