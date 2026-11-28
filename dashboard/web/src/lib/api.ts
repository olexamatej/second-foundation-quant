import { useEffect, useState } from "react";
import type {
  EvalBotMeta,
  EvalHubStatusResponse,
  EvalJobRecord,
  LiveDayAnalysis,
  MarketRange,
  MarketSource,
  OraclePartsResponse,
  RunDetail,
  RunRow,
  SubmitEvalJobRequest,
  TeamsDayDetail,
  TeamsOverview,
  TeamsSpan,
  WeatherResponse,
} from "./types";

type State<T> = { data?: T; error?: string };
const POLL_MS = 5000;

function useJson<T>(url: string | null, poll = false): State<T> {
  const [state, setState] = useState<State<T>>({});
  useEffect(() => {
    if (!url) return;
    const controller = new AbortController();
    let timer: number | undefined;
    let loading = false;
    let lastBody: string | undefined;
    let lastData: T | undefined;
    setState({});
    const load = async () => {
      window.clearTimeout(timer);
      if (loading || (poll && document.hidden)) return;
      loading = true;
      try {
        const response = await fetch(url, { signal: controller.signal });
        const body = await response.text();
        if (controller.signal.aborted) return;
        if (!response.ok) throw new Error(JSON.parse(body).error ?? response.statusText);
        if (body !== lastBody) {
          lastData = JSON.parse(body) as T;
          lastBody = body;
        }
        const data = lastData;
        setState((previous) => previous.data === data && !previous.error ? previous : { data });
      } catch (error) {
        if (!controller.signal.aborted) {
          const message = (error as Error).message;
          setState((previous) => previous.error === message ? previous : { ...previous, error: message });
        }
      } finally {
        loading = false;
        if (poll && !controller.signal.aborted && !document.hidden) {
          timer = window.setTimeout(load, POLL_MS);
        }
      }
    };
    load();
    if (poll) document.addEventListener("visibilitychange", load);
    return () => {
      controller.abort();
      window.clearTimeout(timer);
      if (poll) document.removeEventListener("visibilitychange", load);
    };
  }, [url, poll]);
  return state;
}

/** Run list, re-polled while the tab is visible; state only changes when the payload does. */
export function useRuns(): State<RunRow[]> {
  const [state, setState] = useState<State<RunRow[]>>({});
  useEffect(() => {
    let live = true;
    let last = "";
    const load = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch("api/runs");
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
  return useJson<RunDetail>(runId ? `api/runs/${encodeURIComponent(runId)}` : null);
}

export function useMarketDays() {
  return useJson<{
    archive_days: string[];
    live_days: string[];
    latest_settled?: string | null;
    live_strategies?: Record<string, string>;
    eval_bots?: EvalBotMeta[];
  }>("api/market/days", true);
}

export function useMarketRange(source: MarketSource, end: string, days: number) {
  const params = new URLSearchParams({ source, end, days: String(days) });
  return useJson<MarketRange>(`api/market/range?${params}`, source === "live");
}

export function useDayAnalysis(day?: string) {
  return useJson<LiveDayAnalysis>(`api/market/analysis${day ? `?day=${encodeURIComponent(day)}` : ""}`, true);
}

export function useTeamsOverview(days: TeamsSpan, end?: string) {
  const params = new URLSearchParams({ days });
  if (end) params.set("end", end);
  return useJson<TeamsOverview>(`api/teams/overview?${params}`, true);
}

export function useTeamsDay(day?: string) {
  return useJson<TeamsDayDetail>(`api/teams/day${day ? `?day=${encodeURIComponent(day)}` : ""}`, true);
}

export function useOracleParts(query = "strategy=current") {
  return useJson<OraclePartsResponse>(`api/oracle/parts${query ? `?${query}` : ""}`, true);
}

export function useWeather(source: MarketSource, end: string, days: number) {
  const params = new URLSearchParams({ source, end, days: String(days) });
  return useJson<WeatherResponse>(`api/weather?${params}`, source === "live");
}

export function useEvalHubStatus(limit = 30) {
  return useJson<EvalHubStatusResponse>(`api/eval-jobs?limit=${limit}`, true);
}

export async function submitEvalJob(payload: SubmitEvalJobRequest): Promise<EvalJobRecord> {
  const response = await fetch("api/eval-jobs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const text = await response.text();
  if (!response.ok) {
    let message = response.statusText;
    try {
      message = JSON.parse(text).error ?? message;
    } catch {
      if (text) message = text;
    }
    throw new Error(message);
  }
  return JSON.parse(text) as EvalJobRecord;
}

export async function cancelEvalJob(jobId: string): Promise<EvalJobRecord> {
  const response = await fetch(`api/eval-jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST" });
  const text = await response.text();
  if (!response.ok) {
    let message = response.statusText;
    try {
      message = JSON.parse(text).error ?? message;
    } catch {
      if (text) message = text;
    }
    throw new Error(message);
  }
  return JSON.parse(text) as EvalJobRecord;
}

export async function fetchEvalJobDetail(jobId: string): Promise<EvalJobRecord> {
  const response = await fetch(`api/eval-jobs/${encodeURIComponent(jobId)}`);
  const text = await response.text();
  if (!response.ok) {
    let message = response.statusText;
    try {
      message = JSON.parse(text).error ?? message;
    } catch {
      if (text) message = text;
    }
    throw new Error(message);
  }
  return JSON.parse(text) as EvalJobRecord;
}
