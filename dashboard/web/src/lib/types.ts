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
  oracle_eval: { pnl_eur: number; net_energy_mwh: number } | null;
  oracle_eval_gap_eur: number | null;
  spread_components_eur_mwh: Record<SpreadComponent, number> | null;
}

export interface LiveDayAnalysis {
  day: string;
  oracle_eval_run_id: string | null;
  round_id: string;
  strategy: string | null;
  complete: boolean;
  first_seen_utc: string;
  gate_utc: string | null;
  order_constraints: { max_buy_mw_per_product: number; max_sell_mw_per_product: number } | null;
  rows: AnalysisHour[];
}

export type TeamsSpan = "1" | "7" | "14" | "30" | "r2" | "all";
export type TeamsRegime = "one_sided_sell" | "one_sided_buy" | "mixed" | "unknown";
export type TeamsTone = "bad" | "warn" | "good" | "info";

export interface TeamsInsight {
  title: string;
  detail: string;
  tone: TeamsTone;
  impact_eur?: number;
}

export interface TeamsStandingRow {
  team_id: string;
  team_name: string;
  is_us: boolean;
  overall_rank: number;
  overall_pnl_eur: number;
  window_rank: number;
  window_pnl_eur: number;
  gap_vs_us_eur: number;
  active_days: number;
  positive_days: number;
  beat_us_days: number;
  exact_match_us_days: number;
  corr_with_us: number | null;
  corr_with_full_buy: number | null;
  full_buy_days: number;
  full_sell_days: number;
  near_oracle_days: number;
  oracle_capture_pct: number | null;
  pnl_on_trend_days_eur: number;
  pnl_on_mixed_days_eur: number;
  style_tag: string;
}

export interface TeamsDailyRow {
  day: string;
  round_number: number | null;
  settled_hours: number;
  cap_mw: number;
  strategy: string | null;
  our_pnl_eur: number;
  our_net_mwh: number | null;
  our_gross_mwh: number | null;
  our_fill_pct: number | null;
  our_day_rank: number;
  best_team_id: string;
  best_team_name: string;
  best_pnl_eur: number;
  best_gap_eur: number;
  best_cluster_size: number;
  best_style: string;
  best_match: string | null;
  beating_us_count: number;
  beating_us_avg_pnl_eur: number | null;
  median_pnl_eur: number;
  full_buy_eur: number | null;
  full_sell_eur: number | null;
  hourly_bias_eur: number | null;
  oracle_eur: number | null;
  regime: TeamsRegime;
  dominant_driver: SpreadComponent | null;
  diff_summary: string;
}

export interface TeamsCumulativeSeries {
  days: string[];
  us: { team_id: string; team_name: string; daily: number[]; cumulative: number[] };
  rivals: { team_id: string; team_name: string; window_rank: number; daily: number[]; cumulative: number[] }[];
  full_sell_cumulative: number[] | null;
  full_buy_cumulative: number[] | null;
}

export interface TeamsOverview {
  fetched_at_utc: string;
  source_url: string;
  stale: boolean;
  warning: string | null;
  has_live_index: boolean;
  our_team: {
    team_id: string;
    team_name: string;
    overall_rank: number;
    overall_pnl_eur: number;
    detected_by: string;
  };
  available_days: string[];
  window: {
    start: string;
    end: string;
    days_count: number;
    span: TeamsSpan;
    span_label: string;
  };
  summary: {
    our_pnl_eur: number;
    our_window_rank: number;
    total_teams: number;
    best_team_name: string;
    best_team_pnl_eur: number;
    best_gap_eur: number;
    leader_overall_name: string;
    leader_overall_pnl_eur: number;
    median_team_pnl_eur: number;
    beating_us_teams_count: number;
    days_we_won: number;
    days_beaten_by_any: number;
    days_positive_us: number;
    benchmarks: {
      full_buy_eur: number;
      full_sell_eur: number;
      hourly_bias_eur: number;
      oracle_eur: number;
    } | null;
    insights: TeamsInsight[];
  };
  teams: TeamsStandingRow[];
  daily: TeamsDailyRow[];
  cumulative_series: TeamsCumulativeSeries;
}

export interface TeamsDayTeamRow {
  team_id: string;
  team_name: string;
  is_us: boolean;
  day_rank: number;
  overall_rank: number;
  pnl_eur: number;
  gap_vs_us_eur: number;
  oracle_capture_pct: number | null;
  inferred_style: string;
  matches_benchmark: string | null;
  cluster_size: number;
  implied_avg_mw: number | null;
}

export interface TeamsDayHourRow {
  delivery_utc: string;
  hour_utc: number;
  day_ahead_price_eur_mwh: number | null;
  realised_price_eur_mwh: number | null;
  spread_eur_mwh: number | null;
  our_net_mwh: number | null;
  our_pnl_eur: number | null;
  full_buy_pnl_eur: number | null;
  full_sell_pnl_eur: number | null;
  oracle_pnl_eur: number | null;
  winner_proxy_pnl_eur: number | null;
  missed_vs_oracle_eur: number | null;
  missed_vs_winner_proxy_eur: number | null;
  status: "hit_full" | "hit_partial" | "flat" | "wrong_side" | "pending";
  dominant_driver: SpreadComponent | null;
  spread_components_eur_mwh: Record<SpreadComponent, number> | null;
}

export interface TeamsDayDetail {
  fetched_at_utc: string;
  stale: boolean;
  warning: string | null;
  day: string;
  round_number: number | null;
  available_days: string[];
  strategy: string | null;
  complete: boolean;
  settled_hours: number;
  cap_mw: number;
  regime: TeamsRegime;
  regime_label: string;
  winner_proxy: "full_sell" | "full_buy" | "oracle";
  winner_proxy_label: string;
  our_team: {
    team_id: string;
    team_name: string;
    detected_by: string;
    pnl_eur: number;
    day_rank: number;
    overall_rank: number;
    net_mwh: number | null;
    gross_mwh: number | null;
    buy_hours: number;
    sell_hours: number;
    flat_hours: number;
    max_possible_mwh: number | null;
    fill_pct: number | null;
  };
  benchmarks: {
    full_buy_eur: number | null;
    full_sell_eur: number | null;
    hourly_bias_eur: number | null;
    oracle_eur: number | null;
    mean_spread_eur_mwh: number | null;
    positive_spread_hours: number;
    negative_spread_hours: number;
    best_team_name: string;
    best_team_pnl_eur: number;
    beating_us_count: number;
    beating_us_avg_pnl_eur: number | null;
  };
  diagnosis: TeamsInsight[];
  clusters: { pnl_eur: number; count: number; teams: string[]; style: string }[];
  teams: TeamsDayTeamRow[];
  hours: TeamsDayHourRow[];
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
    paired_hours: number;
    position_hours: number;
    coverage_pct: number;
    strategy_filter: string | null;
    scope: "current" | "mixed_strategies";
    oracle_model: string;
    k_eur_per_mwh_per_mw: number;
    diagnostic_note: string;
    pos_capture_pct: number;
    neg_capture_pct: number;
  };
  summary: Record<string, number | string | null>;
  execution: {
    fill_status: string;
    hours: number;
    oracle_pnl_eur: number;
    team_pnl_eur: number;
    capture_pct: number | null;
    gap_eur: number;
  }[];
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

export type WeatherTech = "wind" | "solar" | "load";
export type WeatherComponent = WeatherTech | "thermal";
export type WeatherForecasterKey = "forecaster_1" | "forecaster_2" | "forecaster_3" | "forecaster_4";

export interface WeatherTechHour {
  forecasters: [number | null, number | null, number | null, number | null];
  da_view: number | null;
  realised: number | null;
  error_mw: number | null;
  implied_eur: number | null;
}

export interface WeatherThermalHour {
  announced: number | null;
  available: number | null;
  error_mw: number | null;
  implied_eur: number | null;
}

export interface WeatherHour {
  delivery_utc: string;
  day: string;
  hour: number;
  wind: WeatherTechHour;
  solar: WeatherTechHour;
  load: WeatherTechHour;
  thermal: WeatherThermalHour;
  implied_total_eur: number | null;
  spread_eur_mwh: number | null;
}

export interface WeatherImpliedBreakdown {
  wind: number | null;
  solar: number | null;
  load: number | null;
  thermal: number | null;
  total: number | null;
}

export interface WeatherDaily {
  day: string;
  outlook_hours: number;
  realised_hours: number;
  mean_error_mw: Record<WeatherComponent, number | null>;
  implied_eur: WeatherImpliedBreakdown;
  rolling_7d_implied_eur: WeatherImpliedBreakdown;
  mean_spread_eur_mwh: number | null;
}

export interface WeatherTechMae {
  forecaster_1: number | null;
  forecaster_2: number | null;
  forecaster_3: number | null;
  forecaster_4: number | null;
  da_view: number | null;
  hours: number;
}

export interface WeatherPredictionTechHour {
  da_view: number | null;
  bias_mw: number | null;
  estimate_mw: number | null;
  implied_eur: number | null;
}

export interface WeatherPredictionThermalHour {
  announced: number | null;
  bias_mw: number | null;
  estimate_mw: number | null;
  implied_eur: number | null;
}

export interface WeatherPredictionHour {
  delivery_utc: string;
  hour: number;
  wind: WeatherPredictionTechHour;
  solar: WeatherPredictionTechHour;
  load: WeatherPredictionTechHour;
  thermal: WeatherPredictionThermalHour;
  implied_total_eur: number | null;
}

export interface WeatherPredictionSummary {
  mean_da_view_mw: Record<WeatherComponent, number | null>;
  mean_estimate_mw: Record<WeatherComponent, number | null>;
  mean_bias_mw: Record<WeatherComponent, number | null>;
  mean_implied_eur: WeatherImpliedBreakdown;
}

export interface WeatherPrediction {
  day: string;
  gate_utc: string | null;
  basis_days: string[];
  /** Realised days averaged per hour for the thermal estimate (longer than basis_days). */
  thermal_basis_days: number;
  summary: WeatherPredictionSummary;
  hours: WeatherPredictionHour[];
}

export interface WeatherResponse {
  source: MarketSource;
  start: string;
  end: string;
  days_requested: number;
  constants: {
    da_weights: Record<WeatherTech, [number, number, number, number]>;
    spread_per_mw: Record<WeatherComponent, number>;
  };
  hours: WeatherHour[];
  daily: WeatherDaily[];
  provider_mae: Record<WeatherTech, WeatherTechMae>;
  prediction: WeatherPrediction | null;
}

export type EvalDatasetId = "historical" | "full";

export interface EvalDatasetOption {
  id: EvalDatasetId;
  problem: string;
  label: string;
  description: string;
}

export interface EvalStrategyOption {
  spec: string;
  id: string;
  label: string;
}

export interface EvalWorkerStatus {
  worker_id: string;
  online: boolean;
  host?: string;
  mode?: string;
  cpus?: number;
  max_parallel?: number;
  active_jobs?: number;
  pbs_job_id?: string;
  last_seen_utc?: string;
}

export interface EvalJobRecord {
  job_id: string;
  kind: "eval" | "live_replay";
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  spec: {
    problem?: string;
    dataset?: EvalDatasetId;
    strategy?: string;
    zone?: string;
    params?: Record<string, unknown>;
    baseline?: string | null;
    note?: string;
    timeout?: number;
    causality_check?: boolean | null;
    env?: Record<string, string>;
  };
  submitted_by: string;
  has_bundle: boolean;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  worker_id: string | null;
  result?: {
    run_id?: string | null;
    exit_code?: number;
  } | null;
  error?: string | null;
  stdout?: string;
  stderr?: string;
}

export interface EvalHubStatusResponse {
  configured: boolean;
  online: boolean;
  workers: EvalWorkerStatus[];
  jobs: EvalJobRecord[];
  datasets: EvalDatasetOption[];
  strategies: EvalStrategyOption[];
  problems: string[];
  error?: string;
}

export interface SubmitEvalJobRequest {
  dataset: EvalDatasetId;
  problem?: string;
  strategy: string;
  params?: Record<string, unknown>;
  baseline?: string;
  note?: string;
  start?: string;
  stop?: string;
  timeout?: number;
  causality_check?: boolean;
  submitted_by?: string;
}
