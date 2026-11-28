// Pure domain calculations for the dashboard. No React, no I/O.
import type { Gate, GateChecks, RunDetail, RunRow } from "./types";

/** Score oriented so that higher is always better (mirrors diagnose.py `gain`). */
export function orient(scores: number[], higherIsBetter: boolean): number[] {
  return higherIsBetter ? scores : scores.map((s) => -s);
}

export function cumulative(xs: number[]): number[] {
  let acc = 0;
  return xs.map((x) => (acc += x));
}

/** Distance below the running peak of a cumulative curve (≤ 0); the peak starts at 0. */
export function drawdown(cum: number[]): number[] {
  let peak = 0;
  return cum.map((c) => {
    peak = Math.max(peak, c);
    return c - peak;
  });
}

export function mean(xs: number[]): number {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : NaN;
}

export interface RegimeStat {
  regime: string;
  n: number;
  mean: number;
  total: number;
  winRate: number; // share of periods > 0
}

/** Mean/total per regime label, sorted by label (as in diagnose.py). */
export function byRegime(values: number[], regimes: string[]): RegimeStat[] {
  const groups = new Map<string, number[]>();
  values.forEach((v, i) => {
    const key = regimes[i] ?? "?";
    groups.set(key, [...(groups.get(key) ?? []), v]);
  });
  return [...groups.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([regime, xs]) => ({
      regime,
      n: xs.length,
      mean: mean(xs),
      total: xs.reduce((a, b) => a + b, 0),
      winRate: xs.filter((x) => x > 0).length / xs.length,
    }));
}

export interface PeriodPoint {
  index: number;
  periodId: string;
  regime: string | null;
  score: number;
}

/** The k worst periods by oriented score (worst first). */
export function worstPeriods(detail: RunDetail, k = 5): PeriodPoint[] {
  const hib = detail.summary.higher_is_better ?? true;
  const oriented = orient(detail.period_scores, hib);
  return oriented
    .map((v, index) => ({ v, index }))
    .sort((a, b) => a.v - b.v)
    .slice(0, k)
    .map(({ index }) => ({
      index,
      periodId: detail.period_ids[index],
      regime: detail.regimes?.[index] ?? null,
      score: detail.period_scores[index],
    }));
}

export interface RunCurve {
  cum: number[];
  dd: number[];
  maxDrawdown: number;
  total: number;
  winRate: number;
}

export function runCurve(detail: RunDetail): RunCurve {
  const oriented = orient(detail.period_scores, detail.summary.higher_is_better ?? true);
  const cum = cumulative(oriented);
  const dd = drawdown(cum);
  return {
    cum,
    dd,
    maxDrawdown: Math.min(0, ...dd),
    total: cum.at(-1) ?? 0,
    winRate: oriented.filter((x) => x > 0).length / Math.max(1, oriented.length),
  };
}

/** Why two runs can't be paired, or null (same checks as diagnose.py). */
export function pairingError(a: RunDetail, b: RunDetail): string | null {
  if (a.summary.problem !== b.summary.problem) return "Běhy jsou z různých problémů.";
  if (a.summary.data_fingerprint !== b.summary.data_fingerprint) return "Liší se data_fingerprint, běhy nejsou srovnatelné.";
  if (a.period_ids.length !== b.period_ids.length || a.period_ids.some((p, i) => p !== b.period_ids[i]))
    return "Liší se period_ids.";
  return null;
}

/** Paired per-period gain of candidate B over baseline A (positive = B better). */
export function pairedGain(a: RunDetail, b: RunDetail): number[] {
  const hib = a.summary.higher_is_better ?? true;
  return b.period_scores.map((sb, i) => (hib ? sb - a.period_scores[i] : a.period_scores[i] - sb));
}

/** Oracle / ceiling runs (causality probe off) don't compete, as in store.is_research_run. */
export function isCeiling(r: RunRow): boolean {
  return (r.kind ?? "eval") !== "eval" || r.causality_disabled === true;
}

export type Tone = "good" | "bad" | "warn" | "neutral";
export interface Verdict {
  label: string;
  tone: Tone;
  detail?: string;
}

/** The CLI's GATE + VERDICT line reduced to one tag (cli.py). KEEP = PASS with no tag. */
export function verdict(r: RunRow): Verdict {
  if (r.status !== "ok") return { label: r.status.replace("_", " "), tone: "bad", detail: r.error };
  const g = r.gate;
  if (!g) {
    if (isCeiling(r)) return { label: "strop", tone: "neutral", detail: "oracle, mimo žebříček" };
    return { label: r.reference ? "baseline" : "bez gate", tone: "neutral" };
  }
  const detail = `t ${g.t_stat.toFixed(2)} / ${g.z_required.toFixed(2)} · tried #${g.n_tried}`;
  if (g.identical) return { label: "IDENTICAL", tone: "neutral", detail };
  if (g.t_stat <= -g.z_required) return { label: "WORSE", tone: "bad", detail };
  if (g.t_stat < g.z_required) return { label: "NOISE", tone: "warn", detail };
  if (g.shrink_delta <= 0) return { label: "WINNER'S CURSE", tone: "warn", detail };
  return g.passed ? { label: "PASS", tone: "good", detail } : { label: "FAIL", tone: "bad", detail };
}

/** Champion = latest research select run with GATE: PASS (leaderboard.py). */
export function championId(rows: RunRow[]): string | null {
  const passed = rows.filter((r) => r.zone === "select" && r.status === "ok" && !isCeiling(r) && r.gate?.passed);
  return passed.length ? passed.sort((a, b) => a.timestamp_utc.localeCompare(b.timestamp_utc)).at(-1)!.run_id : null;
}

export interface ProblemGroup {
  problem: string;
  metric: string;
  higherIsBetter: boolean;
  rows: RunRow[];
}

const ZONE_ORDER: Record<string, number> = { select: 0, dev: 1 };

/** Group by problem; within a group: select before dev, then research runs best first, ceiling runs, failed attempts. */
export function leaderboard(rows: RunRow[]): ProblemGroup[] {
  const problems = [...new Set(rows.map((r) => r.problem))].sort();
  return problems.map((problem) => {
    const own = rows.filter((r) => r.problem === problem);
    const scored = own.find((r) => r.status === "ok");
    const hib = scored?.higher_is_better ?? true;
    const sign = hib ? -1 : 1;
    const sorted = [...own].sort(
      (a, b) =>
        (ZONE_ORDER[a.zone] ?? 9) - (ZONE_ORDER[b.zone] ?? 9) ||
        Number(a.status !== "ok") - Number(b.status !== "ok") ||
        Number(isCeiling(a)) - Number(isCeiling(b)) ||
        sign * ((a.mean_score ?? 0) - (b.mean_score ?? 0)),
    );
    return { problem, metric: scored?.metric_name ?? "", higherIsBetter: hib, rows: sorted };
  });
}

/** Order two picked runs as [baseline, candidate]: the gate's baseline if one was gated on the other, else older first. */
export function comparePair(x: RunRow, y: RunRow): [RunRow, RunRow] {
  if (y.gate?.baseline_run_id === x.run_id) return [x, y];
  if (x.gate?.baseline_run_id === y.run_id) return [y, x];
  return x.timestamp_utc <= y.timestamp_utc ? [x, y] : [y, x];
}

/** Share of the oracle maximum (extra_metrics.capture), or null when the problem doesn't report it. */
export function captureOf(r: RunRow): number | null {
  const c = r.extra_metrics?.capture;
  return typeof c === "number" && Number.isFinite(c) ? c : null;
}

export interface GateCheckItem {
  key: string;
  label: string;
  ok: boolean;
}

const GATE_CHECK_LABELS: [keyof GateChecks, string][] = [
  ["trimmed_gain_positive", "Náskok je kladný i bez extrémních period"],
  ["block_bootstrap_p5_positive", "Náskok drží i v pesimistickém přepočtu"],
  ["risk_adj_not_worse", "Po započtení rizika není horší"],
  ["t_clears_required", "Náskok je dost silný, aby nebyl náhoda"],
];

/** The gate's four checks in a fixed order with plain labels; empty when the summary predates them. */
export function gateChecklist(g: Gate): GateCheckItem[] {
  const checks = g.checks;
  if (!checks) return [];
  return GATE_CHECK_LABELS.filter(([key]) => key in checks).map(([key, label]) => ({ key, label, ok: checks[key] }));
}

export interface ExtraMetric {
  key: string;
  label: string;
  value: number;
  percent: boolean;
}

/** Plain labels for known extra_metrics keys (auction_sim); unknown keys fall back to the raw key. */
const EXTRA_LABELS: Record<string, { label: string; percent?: boolean }> = {
  total_PnL: { label: "Zisk celkem" },
  oracle_PnL: { label: "Nejvyšší možný zisk (oracle)" },
  capture: { label: "Podíl z nejvyššího možného zisku", percent: true },
  bid_rate: { label: "Hodiny s nabídkou", percent: true },
  fill_rate: { label: "Hodiny, kdy nabídka uspěla", percent: true },
  edge_per_fill: { label: "Čistý zisk na úspěšnou nabídku" },
  adverse_sel: { label: "Výběr obchodů (záporné = nevýhodný)" },
  missed_edge: { label: "Ušlý zisk v hodinách bez obchodu" },
};

/** Numeric extra_metrics as labelled rows, in the order the problem reported them. */
export function extraMetricRows(extra: Record<string, unknown> | undefined): ExtraMetric[] {
  return Object.entries(extra ?? {})
    .filter((e): e is [string, number] => typeof e[1] === "number")
    .map(([key, value]) => ({ key, value, label: EXTRA_LABELS[key]?.label ?? key, percent: EXTRA_LABELS[key]?.percent ?? false }));
}
