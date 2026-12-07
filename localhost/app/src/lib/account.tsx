// Who is signed in. `account` is undefined while the app asks the server, and null when no one is signed in.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';

import { call, inBrowser, keepToken, loadToken, Refused } from './api';
import { newPasskey, signWithPasskey, type MakeOptions, type UseOptions } from './passkey';
import { NAME } from './name';

export type Passkey = { id: string; created: number; used: number | null }; // times in seconds
export type Token = { id: string; created: number; used: number | null }; // an agent token, for MCP: only the server has it
export type Calendar = { created: number; read: number | null }; // a Google Calendar that is connected: only the server has its token
export type Account = { email: string; passkeys: Passkey[]; tokens: Token[]; calendar: Calendar | null };
type Signed = Account & { token?: string }; // the phone app's session comes as a token

type Accounts = {
  account: Account | null | undefined;
  problem: string; // the server could not be asked, and the app asks again
  signIn: (email: string, password: string) => Promise<void>;
  /** A new account, made with an invite, signed in but not yet shown: the screen first offers a passkey, then calls `enter`. */
  join: (email: string, password: string, invite: string) => Promise<Account>;
  enter: (account: Account) => void;
  signInWithPasskey: () => Promise<void>;
  addPasskey: () => Promise<Account>;
  removePasskey: (id: string) => Promise<void>;
  makeToken: () => Promise<{ id: string; token: string }>; // a new agent token, which the server gives this once
  removeToken: (id: string) => Promise<void>;
  calendarUrl: () => Promise<string>; // where to sign in with Google, to connect this account's own calendar
  removeCalendar: () => Promise<void>;
  again: () => Promise<void>; // ask the server for the account once more
  signOut: () => Promise<void>;
  leave: () => Promise<void>; // the account and its state, deleted
  lost: () => void; // the server said the session is over
};

const Context = createContext<Accounts | null>(null);

export function useAccount() {
  const accounts = useContext(Context);
  if (!accounts) throw new Error('useAccount outside AccountProvider');
  return accounts;
}

const shown = ({ email, passkeys, tokens, calendar }: Account): Account => ({ email, passkeys, tokens: tokens ?? [], calendar: calendar ?? null });
const app = !inBrowser; // asks for a token, not a cookie

export function AccountProvider({ children }: { children: ReactNode }) {
  const [account, setAccount] = useState<Account | null | undefined>(undefined);
  const [problem, setProblem] = useState('');

  useEffect(() => {
    let stop = false;
    (async () => {
      while (!stop) {
        try {
          const found = !inBrowser && !(await loadToken()) ? null : await call<Account>('GET', '/v1/account');
          if (stop) return;
          setProblem('');
          return setAccount(found && shown(found));
        } catch (e) {
          if (stop) return;
          if (e instanceof Refused && e.status === 401) {
            await keepToken(null);
            setProblem('');
            return setAccount(null);
          }
          setProblem(e instanceof Error ? e.message : `Could not reach ${NAME}.`);
          await new Promise((r) => setTimeout(r, 5000));
        }
      }
    })();
    return () => {
      stop = true;
    };
  }, []);

  const forget = useCallback(async () => {
    await keepToken(null);
    setAccount(null);
  }, []);

  const take = useCallback(async (signed: Signed) => {
    await keepToken(signed.token);
    return shown(signed);
  }, []);

  const signIn = useCallback(
    async (email: string, password: string) => setAccount(await take(await call<Signed>('POST', '/v1/session', { email, password, app }))),
    [take],
  );

  const join = useCallback(
    (email: string, password: string, invite: string) => call<Signed>('POST', '/v1/account', { email, password, invite, app }).then(take),
    [take],
  );

  const signInWithPasskey = useCallback(async () => {
    const { ticket, options } = await call<{ ticket: string; options: UseOptions }>('POST', '/v1/session/challenge', {});
    const credential = await signWithPasskey(options);
    setAccount(await take(await call<Signed>('POST', '/v1/session/passkey', { ticket, credential, app })));
  }, [take]);

  const addPasskey = useCallback(async () => {
    const { ticket, options } = await call<{ ticket: string; options: MakeOptions }>('POST', '/v1/passkeys/challenge', {});
    const credential = await newPasskey(options);
    const next = shown(await call<Account>('POST', '/v1/passkeys', { ticket, credential }));
    setAccount((old) => (old ? next : old)); // on the sign-in screen, `enter` shows it
    return next;
  }, []);

  const removePasskey = useCallback(async (id: string) => {
    setAccount(shown(await call<Account>('DELETE', `/v1/passkeys/${encodeURIComponent(id)}`)));
  }, []);

  const makeToken = useCallback(async () => {
    const { token, ...next } = await call<Account & { token: string }>('POST', '/v1/tokens', {});
    const mine = shown(next);
    setAccount(mine);
    return { id: mine.tokens[mine.tokens.length - 1]?.id ?? '', token }; // the tokens come oldest first
  }, []);

  const removeToken = useCallback(async (id: string) => {
    setAccount(shown(await call<Account>('DELETE', `/v1/tokens/${encodeURIComponent(id)}`)));
  }, []);

  const calendarUrl = useCallback(async () => (await call<{ url: string }>('POST', '/v1/calendar', {})).url, []);

  const removeCalendar = useCallback(async () => {
    setAccount(shown(await call<Account>('DELETE', '/v1/calendar')));
  }, []);

  const again = useCallback(async () => {
    setAccount(shown(await call<Account>('GET', '/v1/account')));
  }, []);

  const signOut = useCallback(async () => {
    try {
      await call('DELETE', '/v1/session');
    } catch (e) {
      if (!(e instanceof Refused && e.status === 401)) throw e;
    }
    await forget();
  }, [forget]);

  const leave = useCallback(async () => {
    await call('DELETE', '/v1/account');
    await forget();
  }, [forget]);

  const lost = useCallback(() => {
    forget().catch(() => {});
  }, [forget]);

  const value = useMemo<Accounts>(
    () => ({
      account,
      problem,
      signIn,
      join,
      enter: setAccount,
      signInWithPasskey,
      addPasskey,
      removePasskey,
      makeToken,
      removeToken,
      calendarUrl,
      removeCalendar,
      again,
      signOut,
      leave,
      lost,
    }),
    [account, problem, signIn, join, signInWithPasskey, addPasskey, removePasskey, makeToken, removeToken, calendarUrl, removeCalendar, again, signOut, leave, lost],
  );
  return <Context.Provider value={value}>{children}</Context.Provider>;
}
