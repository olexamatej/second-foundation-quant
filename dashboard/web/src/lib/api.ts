import { useEffect, useState } from "react";
import type { MarketDay, RunDetail, RunRow } from "./types";

type State<T> = { data?: T; error?: string };

function useJson<T>(url: string | null): State<T> {
  const [state, setState] = useState<State<T>>({});
  useEffect(() => {
    if (!url) return;
    let live = true;
    setState({});
    fetch(url)
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw new Error(body.error ?? r.statusText);
        if (live) setState({ data: body as T });
      })
      .catch((e: Error) => live && setState({ error: e.message }));
    return () => {
      live = false;
    };
  }, [url]);
  return state;
}

const POLL_MS = 5000;

/** Run list, re-polled while the tab is visible; state only changes when the payload does. */
export function useRuns(): State<RunRow[]> {
  const [state, setState] = useState<State<RunRow[]>>({});
  useEffect(() => {
    let live = true;
    let last = "";
    const load = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch("/api/runs");
        const text = await r.text();
        if (!r.ok) throw new Error(r.statusText);
        if (live && text !== last) {
          last = text;
          setState({ data: (JSON.parse(text) as { runs: RunRow[] }).runs });
        }
      } catch (e) {
        if (live && !last) setState({ error: (e as Error).message }); // keep showing data on a transient blip
      }
    };
    load();
    const t = window.setInterval(load, POLL_MS);
    document.addEventListener("visibilitychange", load);
    return () => {
      live = false;
      window.clearInterval(t);
      document.removeEventListener("visibilitychange", load);
    };
  }, []);
  return state;
}

export function useRunDetail(runId: string | null): State<RunDetail> {
  return useJson<RunDetail>(runId ? `/api/runs/${encodeURIComponent(runId)}` : null);
}

export function useMarketDays() {
  return useJson<{ days: string[] }>("/api/market/days");
}

export function useMarketDay(day: string) {
  return useJson<MarketDay>(`/api/market/days/${encodeURIComponent(day)}`);
}
