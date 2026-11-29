import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { AppState } from 'react-native';

import { canWrite, configured, readState, writeClient, type Pick, type Response, type State } from './state';

type Store = {
  state: State;
  loaded: boolean;
  problem: string;
  picks: [string, Pick][]; // this month's, in the order of their names
  saved: [string, Pick][]; // booked or "more like this", of any month, newest first
  respond: (slug: string, response: Response) => void;
  review: (slug: string, text: string) => void;
  setPushToken: (token: string) => void;
};

const Context = createContext<Store | null>(null);

export function useStore() {
  const store = useContext(Context);
  if (!store) throw new Error('useStore outside StoreProvider');
  return store;
}

const now = () => Math.round(Date.now() / 10) / 100;

export function StoreProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({});
  const [loaded, setLoaded] = useState(false);
  const [problem, setProblem] = useState(configured ? '' : 'Set EXPO_PUBLIC_USER, then build again.');
  const at = useRef<number | undefined>(undefined);

  const take = useCallback((next: State) => {
    at.current = next.at;
    setState(next);
    setLoaded(true);
    setProblem('');
  }, []);

  // Read the state, then wait for the next change, for as long as the app is open.
  useEffect(() => {
    if (!configured) return;
    let stop = false;
    let control = new AbortController();
    const loop = async () => {
      while (!stop) {
        try {
          take(await readState(at.current, at.current === undefined ? 0 : 25, control.signal));
          if (at.current === undefined) await new Promise((r) => setTimeout(r, 15000)); // nothing there yet: ask again later
        } catch (e) {
          if (stop) return;
          if (!control.signal.aborted) {
            setLoaded(true);
            setProblem(e instanceof Error ? e.message : 'Could not reach the agent.');
            await new Promise((r) => setTimeout(r, 5000));
          }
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
  }, [take]);

  const write = useCallback(
    (patch: Parameters<typeof writeClient>[0], shown: (old: State) => State) => {
      if (!canWrite) return; // the web build reads only: it shows nothing to tap
      setState(shown); // what was tapped shows at once
      writeClient(patch).then(take, (e) => setProblem(e instanceof Error ? e.message : 'Could not save.'));
    },
    [take],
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
      if (configured && canWrite) writeClient({ push_token: token }).then(take, () => {});
    },
    [take],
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
    return { state, loaded, problem, picks, saved, respond, review, setPushToken };
  }, [state, loaded, problem, respond, review, setPushToken]);

  return <Context.Provider value={store}>{children}</Context.Provider>;
}
