// Mirrors sf_harness.core.RunSummary / GateResult and the ledger rows written by evaluator.py.

export type Zone = "dev" | "select";
export type RunStatus = "ok" | "crash" | "timeout" | "causality_fail";

/** The four Promote Gate checks (stats.evaluate_promote_gate); absent in older summaries. */
export interface GateChecks {
  trimmed_gain_positive: boolean;
  block_bootstrap_p5_positive: boolean;
  risk_adj_not_worse: boolean;
  t_clears_required: boolean;
}

export interface Gate {
  passed: boolean;
  checks?: GateChecks;
  baseline_run_id: string;
  identical: boolean;
  raw_delta: number;
  t_stat: number;
  z_required: number;
  shrink_delta: number;
  n_tried: number;
  mde: number;
}

/** One overview row: a saved summary (status "ok") or a failed ledger attempt. */
export interface RunRow {
  run_id: string;
  timestamp_utc: string;
  problem: string;
  strategy: string;
  zone: Zone;
  status: RunStatus;
  kind?: string;
  metric_name?: string;
  higher_is_better?: boolean;
  mean_score?: number;
  median_score?: number;
  cvar_10?: number;
  risk_adj?: number;
  n_periods?: number;
  data_fingerprint?: string;
  params?: Record<string, unknown>;
  /** Problem-specific scalar summary metrics (e.g. auction_sim capture); keys differ per problem. */
  extra_metrics?: Record<string, number>;
  note?: string;
  gate?: Gate | null;
  causality_disabled?: boolean;
  reference?: boolean;
  error?: string;
}

/** Dev-only per-period detail (the server refuses other zones). */
export interface RunDetail {
  summary: RunRow;
  period_ids: string[];
  period_scores: number[];
  regimes: string[] | null;
}

export interface MarketHour {
  delivery_utc: string;
  day_ahead_price_eur_mwh: number | null;
  realised_price_eur_mwh: number | null;
  spread_eur_mwh: number | null;
  day_ahead_volume_mw: number | null;
}

export interface MarketDay {
  day: string;
  rows: MarketHour[];
  source: "live" | "archive";
}

export type ExchangeRound = {
  id: string;
  state: string;
  submission_deadline: string | null;
  opened_at: string | null;
  closed_at: string | null;
};

export type RoundFeed = {
  current: {
    game_state: string;
    server_time: string;
    observed_utc: string;
    round: ExchangeRound | null;
  } | null;
  rounds: { id: string; day: string | null; voided: boolean }[];
};

export type TeamOrder = {
  delivery_utc: string;
  side: "buy" | "sell";
  price_eur_mwh: number;
  volume_mw: number;
  filled?: number | null;
  da?: number | null;
  realised?: number | null;
  pnl?: number | null;
};

export type RoundDetail = {
  id: string;
  day: string | null;
  gate_utc?: string;
  status?: ExchangeRound;
  voided: boolean;
  superseded?: boolean;
  brief?: Record<string, unknown>;
  brief_seen_utc?: string;
  book: {
    revision: number;
    accepted_at?: string | null;
    observed_utc?: string | null;
    orders?: TeamOrder[] | null;
    source: "index" | "receipt" | "results";
    strategy_fingerprint?: string | null;
  } | null;
  bot: {
    utc?: string;
    error?: string;
    n_orders?: number;
    decide_s?: number;
    feeds?: string;
    revision?: number;
  } | null;
  results: { pnl_eur: number | null; traded_mwh: number | null; complete: boolean; logged_utc?: string } | null;
  release?: {
    seen_utc: string;
    complete: boolean;
    data_version: string | null;
    market: {
      delivery_start: string;
      day_ahead_price_eur_mwh: number | null;
      settlement_price_eur_mwh: number | null;
      day_ahead_volume_mw: number | null;
      realised_available: boolean;
    }[];
    own_results: {
      delivery_start: string;
      net_energy_mwh: number | null;
      pnl_eur: number | null;
      pnl_available: boolean;
    }[];
    outlook: Record<string, unknown>[];
    realised_fundamentals: Record<string, unknown>[];
  };
};
