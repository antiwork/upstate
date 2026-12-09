import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';

import { useAccount } from './account';
import { Refused } from './api';
import { readState, writeClient, type Pick, type Response, type State } from './state';
import { NAME } from './name';

type Store = {
  state: State;
  loaded: boolean;
  problem: string;
  picks: [string, Pick][]; // this month's, in the order of their names
  saved: [string, Pick][]; // booked or "more like this", of any month, newest first
  respond: (slug: string, response: Response) => void;
  review: (slug: string, text: string) => void;
  setPushToken: (token: string) => void;
  /** Before a sign-out: this phone's token leaves the account, so its picks no longer come here. */
  dropPushToken: (token: string) => Promise<void>;
};

const Context = createContext<Store | null>(null);

export function useStore() {
  const store = useContext(Context);
  if (!store) throw new Error('useStore outside StoreProvider');
  return store;
}

const now = () => Math.round(Date.now() / 10) / 100;

export function StoreProvider({ children }: { children: ReactNode }) {
  const { account, lost } = useAccount();
  const who = account?.email;
  const [state, setState] = useState<State>({});
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState('');
  const at = useRef<number | undefined>(undefined);
  const owner = useRef(who); // whose state is shown: an answer for an account that signed out is dropped

  const take = useCallback((next: State) => {
    at.current = next.at;
    setState(next);
    setLoaded(true);
    setProblem('');
  }, []);

  const failed = useCallback(
    (e: unknown, otherwise: string) => {
      if (e instanceof Refused && e.status === 401) lost(); // the session is over: sign in again
      else setProblem(e instanceof Error ? e.message : otherwise);
    },
    [lost],
  );

  // Read the state of the account that is signed in, then wait for the next change, for as long as the app is open.
  useEffect(() => {
    owner.current = who;
    at.current = undefined;
    setState({});
    setLoaded(false);
    setProblem('');
    if (!who) return;
    let stop = false;
    let control = new AbortController();
    let misses = 0; // asks in a row that failed: one failure is not yet news
    const loop = async () => {
      while (!stop) {
        const { signal } = control; // this request's own: a wake from sleep aborts it and makes the next one
        try {
          const next = await readState(at.current, at.current === undefined ? 0 : 25, signal);
          if (stop) return;
          misses = 0;
          take(next);
          if (at.current === undefined) await new Promise((r) => setTimeout(r, 15000)); // nothing there yet: ask again later
        } catch (e) {
          if (stop) return;
          if (signal.aborted) continue;
          // A phone that slept drops the connection it held, so the first ask after a wake fails while the server is fine:
          // ask again at once and say nothing. Saying it needs the same failure three times in a row.
          misses += 1;
          if (misses < 3) {
            await new Promise((r) => setTimeout(r, 1000));
            continue;
          }
          setLoaded(true);
          failed(e, `Could not reach ${NAME}.`);
          await new Promise((r) => setTimeout(r, 5000));
        }
      }
    };
    loop();
    const back = AppState.addEventListener('change', (status) => {
      if (status === 'active') {
        control.abort(); // a request that slept with the phone is dropped, and the loop asks again
        control = new AbortController();
      }
    });
    return () => {
      stop = true;
      control.abort();
      back.remove();
    };
  }, [who, take, failed]);

  /** What was tapped shows at once, and is saved for the account that is signed in. An answer that comes after a
   *  sign-out is dropped. */
  const write = useCallback(
    (patch: Parameters<typeof writeClient>[0], shown: (old: State) => State) => {
      const mine = owner.current;
      if (!mine) return;
      setState(shown);
      writeClient(patch).then(
        (next) => owner.current === mine && take(next),
        (e) => owner.current === mine && failed(e, 'Could not save.'),
      );
    },
    [take, failed],
  );

  const respond = useCallback(
    (slug: string, response: Response) => {
      const entry = { response, at: now() };
      write({ responses: { [slug]: entry } }, (old) => ({
        ...old,
        client: { ...old.client, responses: { ...old.client?.responses, [slug]: entry } },
      }));
    },
    [write],
  );

  const review = useCallback(
    (slug: string, text: string) => {
      const entry = { text: text.trim(), at: now() };
      if (!entry.text) return;
      write({ verdicts: { [slug]: entry } }, (old) => ({
        ...old,
        client: { ...old.client, verdicts: { ...old.client?.verdicts, [slug]: entry } },
      }));
    },
    [write],
  );

  const setPushToken = useCallback(
    (token: string) => {
      const mine = owner.current;
      if (mine) writeClient({ push_token: token }).then((next) => owner.current === mine && take(next), () => {}); // no push is no harm
    },
    [take],
  );

  const known = state.client?.push_token;
  const dropPushToken = useCallback(
    async (token: string) => {
      if (token && token === known) await writeClient({ push_token: null }).catch(() => {}); // a sign-out goes on without it
    },
    [known],
  );

  const store = useMemo<Store>(() => {
    const all = Object.entries(state.display?.picks ?? {});
    const responses = state.client?.responses ?? {};
    const picks = all
      .filter(([, pick]) => pick.month === state.display?.month)
      .sort(([, a], [, b]) => a.name.localeCompare(b.name));
    const saved = all
      .filter(([slug]) => responses[slug]?.response === 'booked' || responses[slug]?.response === 'more_like_this')
      .sort(([, a], [, b]) => b.weekend.localeCompare(a.weekend) || a.name.localeCompare(b.name));
    return { state, loaded, problem, picks, saved, respond, review, setPushToken, dropPushToken };
  }, [state, loaded, problem, respond, review, setPushToken, dropPushToken]);

  return <Context.Provider value={store}>{children}</Context.Provider>;
}
