// How the app talks to bin/front. A browser's session is a cookie that its pages cannot read; the phone app keeps its
// own in the keychain, and sends it as a bearer token.
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import { NAME } from './name';

const API = (process.env.EXPO_PUBLIC_API_URL ?? '').replace(/\/$/, '');
export const inBrowser = Platform.OS === 'web';
const KEPT = 'session'; // its name in the keychain
let token: string | null = null;

/** The address of bin/front: an agent that speaks MCP is given it, with /mcp after it. */
export const site = () => API || (inBrowser && typeof window !== 'undefined' ? window.location.origin : '');

/** What the server said no to, and its status: 401 is a session that is over. */
export class Refused extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** The phone app's session, from the keychain, before the first call. */
export async function loadToken() {
  if (!inBrowser) token = await SecureStore.getItemAsync(KEPT);
  return token;
}

/** Keep the token of a new session, or forget it with null. A browser keeps its cookie instead. */
export async function keepToken(next: string | null | undefined) {
  if (inBrowser) return;
  token = next ?? null;
  if (token) await SecureStore.setItemAsync(KEPT, token);
  else await SecureStore.deleteItemAsync(KEPT);
}

/** Call bin/front with a JSON body, or none, and give its JSON answer. */
export async function call<T>(method: 'GET' | 'POST' | 'PATCH' | 'DELETE', path: string, body?: object, signal?: AbortSignal): Promise<T> {
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
  if (body) headers['Content-Type'] = 'application/json';
  let answer: Response;
  try {
    answer = await fetch(API + path, { method, headers, body: body && JSON.stringify(body), signal });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new Refused(0, `Could not reach ${NAME}.`);
  }
  const data = await answer.json().catch(() => ({}));
  if (!answer.ok) throw new Refused(answer.status, typeof data?.error === 'string' ? data.error : `The server answered ${answer.status}.`);
  return data as T;
}
