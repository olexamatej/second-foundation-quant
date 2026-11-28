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

export interface OracleHour extends BotHour {
  frictionless_pnl_eur?: number;
  impact_tax_eur?: number;
  cap_mw?: number;
  components_eur?: Record<string, number>;
  standalone_eur?: Record<string, number>;
}

export interface MarketHour {
  delivery_utc: string;
  day_ahead_price_eur_mwh: number | null;
  realised_price_eur_mwh: number | null;
  spread_eur_mwh: number | null;
  day_ahead_volume_mw: number | null;
  team_result?: BotHour & { strategy?: string | null };
  oracle_result?: OracleHour;
}

export interface OracleComponentSummary {
  component: string;
  contribution_eur: number;
  share_pct: number;
  standalone_eur: number;
}

export interface OracleRegimeSummary {
  regime: string;
  hours: number;
  avg_abs_spread: number;
  oracle_pnl_eur: number;
  team_pnl_eur: number | null;
  capture_pct: number | null;
}

export interface OracleHourBlockSummary {
  block: string;
  hours: number;
  oracle_pnl_eur: number;
  team_pnl_eur: number | null;
  capture_pct: number | null;
}

export interface OracleWindowSummary {
  settled_hours: number;
  cap_mw_values?: number[];
  oracle_pnl_eur?: number;
  frictionless_pnl_eur?: number;
  impact_tax_eur?: number;
  oracle_mwh?: number;
  team_hours?: number;
  team_pnl_eur?: number | null;
  team_mwh?: number | null;
  team_filled_hours?: number | null;
  team_win_rate_pct?: number | null;
  capture_pct?: number | null;
  gap_eur?: number | null;
  components?: OracleComponentSummary[];
  vol_regimes?: OracleRegimeSummary[];
  hour_blocks?: OracleHourBlockSummary[];
}

export interface BotHour {
  pnl_eur: number;
  net_energy_mwh?: number | null;
}

export interface MarketDay {
  day: string;
  rows: MarketHour[];
}

export type MarketSource = "live" | "archive";

export interface EvalBotMeta {
  id: string;
  name: string;
  hours_count: number;
}

export interface EvalBotRange {
  id: string;
  name: string;
  hours: Array<BotHour & { delivery_utc: string }>;
}

export interface MarketRange {
  source: MarketSource;
  days: MarketDay[];
  oracle_summary?: OracleWindowSummary;
  eval_bots?: EvalBotRange[];
}

export type SpreadComponent = "wind" | "solar" | "load" | "thermal" | "residual";

export interface AnalysisHour extends Omit<MarketHour, "team_result" | "oracle_result"> {
  realised_available: boolean;
  pnl_eur: number | null;
  net_energy_mwh: number | null;
  pnl_from_spread_eur: number | null;
  spread_components_eur_mwh: Record<SpreadComponent, number> | null;
}

export interface LiveDayAnalysis {
  day: string;
  round_id: string;
  strategy: string | null;
  complete: boolean;
  first_seen_utc: string;
  gate_utc: string | null;
  order_constraints: { max_buy_mw_per_product: number; max_sell_mw_per_product: number } | null;
  rows: AnalysisHour[];
}

// ---- Oracle Per-Parts Diagnostics (`/api/oracle/parts`)

export interface OracleLackItem {
  rank?: number;
  severity: "HIGH" | "MEDIUM" | "LOW" | "INFO";
  part: string;
  label: string;
  impact_eur_day: number | null;
  evidence?: string;
  metric?: string;
  diagnosis?: string;
}

export interface OracleLiveFundamentalRow {
  component: string;
  share_pct: number;
  contrib_eur: number;
  standalone_eur: number;
  std_eur: number;
  corr_spread: number | null;
  corr_team_mw: number | null;
  dom_hours: number;
  dom_capture_pct: number;
  dom_hit_pct: number;
  dom_gap_eur: number;
}

export interface OracleLivePayload {
  meta: {
    game_id: string;
    start: string;
    end: string;
    days: number;
    settled_hours: number;
    pos_capture_pct: number;
    neg_capture_pct: number;
  };
  summary: Record<string, number | string | null>;
  fundamentals: OracleLiveFundamentalRow[];
  vol_regimes: {
    bucket: string;
    hours: number;
    avg_abs_spread: number;
    oracle_pnl_eur: number;
    team_pnl_eur: number;
    capture_pct: number;
  }[];
  signed_tails: {
    bucket: string;
    hours: number;
    avg_abs_spread: number;
    oracle_pnl_eur: number;
    team_pnl_eur: number;
    capture_pct: number;
    hit_pct: number;
  }[];
  hour_blocks: {
    block: string;
    hours: number;
    oracle_pnl_eur: number;
    team_pnl_eur: number;
    capture_pct: number;
  }[];
  daily_trend: {
    day: string;
    hours: number;
    cap_mw: number;
    avg_abs_spread: number;
    oracle_pnl_eur: number;
    team_pnl_eur: number | null;
    capture_pct: number | null;
    cum_oracle_eur: number;
    cum_team_eur: number;
  }[];
  lacks: OracleLackItem[];
}

export interface OracleHistoricalPart {
  title: string;
  summary: Record<string, number | string | null>;
  tables: Record<string, Record<string, number | string | null>[]>;
}

export interface OracleHistoricalStrategy {
  meta: {
    strategy: string;
    start: string;
    end: string;
    n_days: number;
    limit_mw: number;
    max_orders: number;
  };
  findings: OracleLackItem[];
  parts: Record<string, OracleHistoricalPart>;
}

export interface OracleHistoricalReport {
  id: string;
  file: string;
  updated_ts: number;
  parts_requested: string[];
  comparison: Record<string, number | string | null>[];
  strategies: Record<string, OracleHistoricalStrategy>;
}

export interface OraclePartsResponse {
  live: OracleLivePayload | null;
  historical_reports: OracleHistoricalReport[];
}
