import { useEffect, useMemo, useRef, useState } from "react";
import * as echarts from "echarts";
import { AlertTriangle, Crown, Layers, Radio, Sparkles, TrendingUp } from "lucide-react";
import { Kpi, Message, Panel, Pill } from "@/components/common";
import { useOracleParts } from "@/lib/api";
import { useTheme } from "@/lib/app-state";
import { cn } from "@/lib/utils";
import type {
  OracleHistoricalReport,
  OracleHistoricalStrategy,
  OracleLackItem,
  OracleLivePayload,
} from "@/lib/types";

const PART_TABS = [
  { id: "overview", label: "Prehľad & Lacks" },
  { id: "waterfall", label: "Waterfall (L0→L2)" },
  { id: "fundamentals", label: "Fundamenty" },
  { id: "volatility", label: "Volatilita & Konfidencia" },
  { id: "time_calendar", label: "Čas & Kalendár" },
  { id: "execution_mm", label: "Execution & MM" },
  { id: "crowd", label: "Crowd Stress" },
] as const;

type PartTabId = (typeof PART_TABS)[number]["id"];
type Mode = "live" | "historical";

function eur(v: number | null | undefined, signed = false): string {
  if (v == null || !Number.isFinite(v)) return "—";
  const sign = signed && v > 0 ? "+" : v < 0 ? "−" : "";
  return `${sign}${Math.round(Math.abs(v)).toLocaleString("cs-CZ")} €`;
}

function pct(v: number | null | undefined): string {
  if (v == null || !Number.isFinite(v)) return "—";
  return `${v.toFixed(1)}%`;
}

function severityTone(sev: OracleLackItem["severity"]): "bad" | "warn" | "neutral" {
  if (sev === "HIGH") return "bad";
  if (sev === "MEDIUM") return "warn";
  return "neutral";
}

function shortStrat(name: string): string {
  return name.replace(/^bot\./, "").replace(/:decide$/, "");
}

function EChartBox({ option, height = 250 }: { option: echarts.EChartsOption; height?: number }) {
  const theme = useTheme();
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const chart = echarts.init(el);
    chart.setOption(option);
    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el);
    return () => {
      ro.disconnect();
      chart.dispose();
    };
  }, [option, theme]);

  return <div ref={ref} style={{ height }} className="w-full" />;
}

function DataTable({
  rows,
  title,
  highlightCol,
}: {
  rows: Record<string, number | string | null>[];
  title?: string;
  highlightCol?: string;
}) {
  if (!rows || rows.length === 0) return null;
  const cols = Object.keys(rows[0]);
  return (
    <div className="overflow-x-auto">
      {title && <div className="mb-1.5 px-2 text-xs font-medium text-muted-foreground">{title}</div>}
      <table className="w-full text-xs tnum">
        <thead>
          <tr className="border-b text-left text-[11px] text-muted-foreground">
            {cols.map((c, idx) => (
              <th key={c} className={cn("px-2.5 py-2 font-medium whitespace-nowrap", idx > 0 && "text-right")}>
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={ri} className="border-b border-border/50 last:border-0 hover:bg-muted/30">
              {cols.map((c, ci) => {
                const raw = r[c];
                const numVal = typeof raw === "number" ? raw : null;
                const isPct = c.includes("%") || c.includes("pct");
                const isEur = c.toLowerCase().includes("eur") || c.includes("/d") || c.includes("pnl");
                const isGap = c.toLowerCase().includes("gap");
                const tone =
                  highlightCol === c && numVal != null
                    ? numVal < 15
                      ? "text-bad font-medium"
                      : numVal >= 35
                        ? "text-good font-medium"
                        : ""
                    : isEur && !isGap && numVal != null && numVal < 0
                      ? "text-bad"
                      : "";
                let text = raw == null ? "—" : String(raw);
                if (numVal != null) {
                  if (isPct) text = `${numVal.toFixed(1)}%`;
                  else if (Math.abs(numVal) >= 100 && Number.isInteger(numVal)) text = numVal.toLocaleString("cs-CZ");
                  else if (Math.abs(numVal) >= 1000) text = Math.round(numVal).toLocaleString("cs-CZ");
                }
                return (
                  <td
                    key={c}
                    className={cn(
                      "px-2.5 py-1.5 whitespace-nowrap",
                      ci === 0 ? "font-medium" : "text-right font-mono",
                      tone,
                    )}
                  >
                    {text}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function LacksPanel({ lacks, subtitle }: { lacks: OracleLackItem[]; subtitle: string }) {
  return (
    <Panel
      title="Kde náš model najviac lackuje (Ranked Bottlenecks)"
      subtitle={subtitle}
      action={<AlertTriangle className="size-4 text-warn" />}
    >
      {lacks.length === 0 ? (
        <div className="px-3 py-4 text-xs text-muted-foreground">Žiadne kritické diery nad prahom.</div>
      ) : (
        <div className="divide-y divide-border/60 px-2">
          {lacks.map((item, idx) => (
            <div key={idx} className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-[11px] text-muted-foreground">#{item.rank ?? idx + 1}</span>
                  <Pill tone={severityTone(item.severity)}>{item.severity}</Pill>
                  <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                    {item.part}
                  </span>
                  <span className="text-sm font-medium">{item.label}</span>
                </div>
                <div className="mt-1 text-xs text-muted-foreground">
                  {item.evidence ?? item.metric}
                  {item.diagnosis ? ` — ${item.diagnosis}` : ""}
                </div>
              </div>
              {item.impact_eur_day != null && (
                <div className="shrink-0 text-right font-mono text-sm font-semibold text-warn tnum">
                  {eur(item.impact_eur_day, true)}/d
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </Panel>
  );
}

function LiveOracleView({ live }: { live: OracleLivePayload }) {
  const theme = useTheme();
  const isDark = theme === "dark";
  const textCol = isDark ? "#a1a1aa" : "#52525b";
  const gridCol = isDark ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.08)";

  const s = live.summary;
  const orcTotal = Number(s.oracle_pnl_eur ?? 0);
  const teamTotal = Number(s.team_pnl_eur ?? 0);
  const capPct = Number(s.capture_pct ?? 0);
  const gapTotal = Number(s.gap_eur ?? orcTotal - teamTotal);

  const cumOption = useMemo<echarts.EChartsOption>(() => {
    const days = live.daily_trend.map((d) => d.day.slice(5));
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 4, textStyle: { color: textCol, fontSize: 11 } },
      grid: { left: 64, right: 54, top: 34, bottom: 26 },
      xAxis: { type: "category", data: days, axisLabel: { color: textCol, fontSize: 10 } },
      yAxis: [
        {
          type: "value",
          name: "Kumul. EUR",
          nameTextStyle: { color: textCol, fontSize: 10 },
          axisLabel: { color: textCol, fontSize: 10, formatter: (v: number) => `${Math.round(v / 1000)}k` },
          splitLine: { lineStyle: { color: gridCol } },
        },
        {
          type: "value",
          name: "Den. cap%",
          max: 120,
          nameTextStyle: { color: textCol, fontSize: 10 },
          axisLabel: { color: textCol, fontSize: 10, formatter: "{value}%" },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Oracle kumulatívne",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 2, type: "dashed", color: "#f59e0b" },
          itemStyle: { color: "#f59e0b" },
          data: live.daily_trend.map((d) => d.cum_oracle_eur),
        },
        {
          name: "Náš tím kumulatívne",
          type: "line",
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 2.5, color: "#10b981" },
          itemStyle: { color: "#10b981" },
          areaStyle: { color: "rgba(16,185,129,0.12)" },
          data: live.daily_trend.map((d) => d.cum_team_eur),
        },
        {
          name: "Denný capture %",
          type: "bar",
          yAxisIndex: 1,
          barMaxWidth: 10,
          itemStyle: { color: "rgba(99,102,241,0.35)" },
          data: live.daily_trend.map((d) => d.capture_pct),
        },
      ],
    };
  }, [live.daily_trend, textCol, gridCol]);

  const fundBarOption = useMemo<echarts.EChartsOption>(() => {
    const items = live.fundamentals.filter((f) => f.component !== "residual");
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      legend: { top: 2, textStyle: { color: textCol, fontSize: 11 } },
      grid: { left: 56, right: 20, top: 32, bottom: 26 },
      xAxis: { type: "category", data: items.map((i) => i.component.toUpperCase()), axisLabel: { color: textCol } },
      yAxis: {
        type: "value",
        axisLabel: { color: textCol, formatter: "{value}%" },
        splitLine: { lineStyle: { color: gridCol } },
      },
      series: [
        { name: "Podiel na Oracle strope %", type: "bar", data: items.map((i) => i.share_pct), itemStyle: { color: "#f59e0b" } },
        { name: "Náš capture keď dominuje %", type: "bar", data: items.map((i) => i.dom_capture_pct), itemStyle: { color: "#10b981" } },
      ],
    };
  }, [live.fundamentals, textCol, gridCol]);

  const volHourOption = useMemo<echarts.EChartsOption>(() => ({
    tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
    grid: { left: 50, right: 16, top: 24, bottom: 28 },
    xAxis: {
      type: "category",
      data: live.hour_blocks.map((b) => `${b.block} UTC`),
      axisLabel: { color: textCol, fontSize: 11 },
    },
    yAxis: {
      type: "value",
      axisLabel: { color: textCol, formatter: "{value}%" },
      splitLine: { lineStyle: { color: gridCol } },
    },
    series: [
      {
        name: "Capture %",
        type: "bar",
        barMaxWidth: 42,
        data: live.hour_blocks.map((b) => ({
          value: b.capture_pct,
          itemStyle: {
            color: b.capture_pct < 22 ? "#ef4444" : b.capture_pct >= 30 ? "#10b981" : "#6366f1",
          },
        })),
      },
    ],
  }), [live.hour_blocks, textCol, gridCol]);

  const recent14 = useMemo(() => live.daily_trend.slice(-14).reverse(), [live.daily_trend]);

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Kpi
          label="Live Oracle strop"
          value={eur(orcTotal)}
          hint={`${live.meta.days} dní · ${live.meta.paired_hours} paired hod · coverage ${live.meta.coverage_pct}%`}
        />
        <Kpi
          label="Náš tím (live)"
          value={eur(teamTotal, true)}
          tone={teamTotal >= 0 ? "good" : "bad"}
          hint={`Hra ${live.meta.game_id}`}
        />
        <Kpi
          label="Oracle Capture"
          value={pct(capPct)}
          tone={capPct >= 30 ? "good" : capPct < 20 ? "bad" : undefined}
          hint={`Kladné ${pct(live.meta.pos_capture_pct)} · Záporné ${pct(live.meta.neg_capture_pct)}`}
        />
        <Kpi
          label="Nechávame na stole"
          value={eur(gapTotal)}
          tone="bad"
          hint={`${eur(gapTotal / Math.max(1, live.meta.days))}/deň`}
        />
        <Kpi
          label="Impact tax (Oracle)"
          value={pct(Number(s.impact_tax_pct ?? 0))}
          hint={`Frictionless: ${eur(Number(s.frictionless_pnl_eur ?? 0))}`}
        />
      </div>

      <Panel title="Execution gap (disjunktné stavy)" subtitle="Wrong-side a flat sú primárne live lacks; fundamentálne rezy nižšie sa prekrývajú a nesčítavajú sa">
        <DataTable
          rows={live.execution.map((row) => ({
            stav: row.fill_status,
            hodín: row.hours,
            "Oracle EUR": row.oracle_pnl_eur,
            "Tím EUR": row.team_pnl_eur,
            "capture %": row.capture_pct,
            "gap EUR": row.gap_eur,
          }))}
        />
      </Panel>

      <LacksPanel
        lacks={live.lacks}
        subtitle={`Automatická diagnostika živého trhu VM (${live.meta.start} – ${live.meta.end})`}
      />

      <Panel
        title="Kumulatívny PnL: Náš tím vs Live Oracle"
        subtitle="Prerušovaná = teoretický Oracle strop s real-impactom, zelená = náš tím, stĺpce = denný capture %"
      >
        <EChartBox option={cumOption} height={270} />
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel
          title="Fundamenty: kde sa tvorí strop vs koľko berieme"
          subtitle="Porovnanie podielu na Oracle PnL s naším capture % v hodinách keď fundament dominuje"
        >
          <EChartBox option={fundBarOption} height={230} />
        </Panel>
        <Panel
          title="Časové okná (UTC): kde padá capture"
          subtitle="Červená < 22% (hlavná slabina), zelená ≥ 30%"
        >
          <EChartBox option={volHourOption} height={230} />
        </Panel>
      </div>

      <Panel title="Fundamentálna atribúcia (Live VM)" subtitle="Korelácia našej MW pozície s reálnou chybou predpovede každého fundamentu">
        <DataTable
          highlightCol="dom_capture_pct"
          rows={live.fundamentals.map((f) => ({
            fundament: f.component,
            "strop %": f.share_pct,
            "príspevok EUR": f.contrib_eur,
            "standalone EUR": f.standalone_eur,
            "corr(spread)": f.corr_spread,
            "corr(team_mw)": f.corr_team_mw,
            "dom hod": f.dom_hours,
            "dom capture %": f.dom_capture_pct,
            "dom hit %": f.dom_hit_pct,
            "dom gap EUR": f.dom_gap_eur,
          }))}
        />
      </Panel>

      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Volatilita (|spread| kvartily Q1–Q4)" subtitle="Q1 calm = najtichšie hodiny, Q4 extreme = najväčšie pohyby">
          <DataTable
            highlightCol="capture %"
            rows={live.vol_regimes.map((v) => ({
              režim: v.bucket,
              hod: v.hours,
              "avg |sp|": v.avg_abs_spread,
              "Oracle EUR": Math.round(v.oracle_pnl_eur),
              "Tím EUR": Math.round(v.team_pnl_eur),
              "capture %": v.capture_pct,
            }))}
          />
        </Panel>

        <Panel title="Asymetria chvostov (záporné vs kladné spready)" subtitle="Kde robíme chyby na smer a veľkosť">
          <DataTable
            highlightCol="capture %"
            rows={live.signed_tails.map((t) => ({
              pásmo: t.bucket,
              hod: t.hours,
              "Oracle EUR": t.oracle_pnl_eur,
              "Tím EUR": t.team_pnl_eur,
              "capture %": t.capture_pct,
              "hit %": t.hit_pct,
            }))}
          />
        </Panel>
      </div>

      <Panel title="Posledných 14 live dní (denný capture %)" subtitle="Rýchly check progresu po nasadení nových stratégií">
        <DataTable
          highlightCol="capture %"
          rows={recent14.map((d) => ({
            deň: d.day,
            "cap MW": d.cap_mw,
            "avg |sp|": d.avg_abs_spread,
            "Oracle EUR": d.oracle_pnl_eur,
            "Tím EUR": d.team_pnl_eur,
            "capture %": d.capture_pct,
          }))}
        />
      </Panel>
    </div>
  );
}

function HistoricalOracleView({
  reports,
}: {
  reports: OracleHistoricalReport[];
}) {
  const theme = useTheme();
  const isDark = theme === "dark";
  const textCol = isDark ? "#a1a1aa" : "#52525b";
  const gridCol = isDark ? "rgba(255,255,255,0.08)" : "rgba(0,0,0,0.08)";

  const [reportIdx, setReportIdx] = useState(0);
  const report = reports[reportIdx] ?? reports[0];
  const stratNames = Object.keys(report.strategies);
  const [selectedStrat, setSelectedStrat] = useState<string>(stratNames[stratNames.length - 1] ?? "");
  const [partTab, setPartTab] = useState<PartTabId>("overview");

  useEffect(() => {
    if (!stratNames.includes(selectedStrat) && stratNames.length > 0) {
      setSelectedStrat(stratNames[stratNames.length - 1]);
    }
  }, [report.id, stratNames, selectedStrat]);

  const strat: OracleHistoricalStrategy | undefined = report.strategies[selectedStrat] ?? report.strategies[stratNames[0]];

  const waterfallOption = useMemo<echarts.EChartsOption | null>(() => {
    const wf = strat?.parts?.waterfall;
    const rows = wf?.tables?.waterfall;
    if (!rows || rows.length === 0) return null;
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 170, right: 32, top: 16, bottom: 26 },
      xAxis: {
        type: "value",
        axisLabel: { color: textCol, formatter: (v: number) => `${Math.round(v / 1000)}k` },
        splitLine: { lineStyle: { color: gridCol } },
      },
      yAxis: {
        type: "category",
        inverse: true,
        data: rows.map((r) => String(r.stage ?? "")),
        axisLabel: { color: textCol, fontSize: 11 },
      },
      series: [
        {
          name: "EUR/deň",
          type: "bar",
          data: rows.map((r) => {
            const v = Number(r["EUR/d"] ?? 0);
            const st = String(r.stage ?? "");
            const color = st.startsWith("L0")
              ? "#f59e0b"
              : st.startsWith("L2")
                ? "#10b981"
                : st.includes("SIGN")
                  ? "#6366f1"
                  : "#3b82f6";
            return { value: v, itemStyle: { color } };
          }),
        },
      ],
    };
  }, [strat, textCol, gridCol]);

  const monthlyOption = useMemo<echarts.EChartsOption | null>(() => {
    const tc = strat?.parts?.time_calendar;
    const rows = tc?.tables?.monthly;
    if (!rows || rows.length === 0) return null;
    return {
      tooltip: { trigger: "axis" },
      legend: { top: 2, textStyle: { color: textCol, fontSize: 11 } },
      grid: { left: 56, right: 50, top: 32, bottom: 26 },
      xAxis: { type: "category", data: rows.map((r) => String(r.month ?? "")), axisLabel: { color: textCol } },
      yAxis: [
        {
          type: "value",
          name: "EUR/d",
          axisLabel: { color: textCol, formatter: (v: number) => `${Math.round(v / 1000)}k` },
          splitLine: { lineStyle: { color: gridCol } },
        },
        {
          type: "value",
          name: "cap%",
          axisLabel: { color: textCol, formatter: "{value}%" },
          splitLine: { show: false },
        },
      ],
      series: [
        { name: "Oracle EUR/d", type: "bar", data: rows.map((r) => Number(r["oracle/d"] ?? 0)), itemStyle: { color: "rgba(245,158,11,0.4)" } },
        { name: "Bot EUR/d", type: "bar", data: rows.map((r) => Number(r["bot/d"] ?? 0)), itemStyle: { color: "#10b981" } },
        { name: "Capture %", type: "line", yAxisIndex: 1, data: rows.map((r) => Number(r["capture%"] ?? 0)), itemStyle: { color: "#6366f1" } },
      ],
    };
  }, [strat, textCol, gridCol]);

  if (!strat) return <Message>Report neobsahuje žiadne stratégie.</Message>;

  const wfSum = strat.parts.waterfall?.summary ?? {};
  const volSum = strat.parts.volatility?.summary ?? {};
  const exSum = strat.parts.execution_mm?.summary ?? {};
  const fundSum = strat.parts.fundamentals?.summary ?? {};

  return (
    <div className="space-y-5">
      {/* Selector bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border bg-card px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-muted-foreground">Stratégia:</span>
          {stratNames.map((name) => (
            <button
              key={name}
              onClick={() => setSelectedStrat(name)}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium transition-colors",
                selectedStrat === name
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:text-foreground",
              )}
            >
              {shortStrat(name)}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-xs text-muted-foreground">
          {reports.length > 1 && (
            <select
              value={reportIdx}
              onChange={(e) => setReportIdx(Number(e.target.value))}
              className="rounded-md border bg-background px-2 py-1 text-xs"
            >
              {reports.map((r, i) => (
                <option key={r.id} value={i}>{r.file}</option>
              ))}
            </select>
          )}
          <span className="font-mono">
            {strat.meta.n_days}d ({strat.meta.start}..{strat.meta.end}) · {strat.meta.limit_mw} MW · {strat.meta.max_orders} ord/side
          </span>
        </div>
      </div>

      {/* Multi-strategy comparison table */}
      {report.comparison.length > 1 && (
        <Panel
          title="Porovnanie stratégií po častiach (Oracle Capture Scorecard)"
          subtitle="Rýchle porovnanie celkového PnL, fundamentov, Q1 bleed-u, víkendov, exekúcie a crowd stressu"
          action={<Crown className="size-4 text-warn" />}
        >
          <DataTable
            highlightCol="cap%"
            rows={report.comparison.map((row) => ({
              ...row,
              strategy: shortStrat(String(row.strategy ?? "")),
            }))}
          />
        </Panel>
      )}

      {/* KPI row for selected strategy */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        <Kpi
          label="Bot EUR/deň"
          value={eur(Number(wfSum.bot_daily_eur ?? 0))}
          tone="good"
          hint={`Capture ${pct(Number(wfSum.bot_capture_pct ?? 0))} z Oracle (${eur(Number(wfSum.oracle_full_daily_eur ?? 0))}/d)`}
        />
        <Kpi
          label="Direction gap"
          value={eur(Number(wfSum.direction_gap_daily_eur ?? 0), true)}
          tone="bad"
          hint="Prínos presného smeru pri rovnakom sizingu"
        />
        <Kpi
          label="Q1 Calm Bleed"
          value={eur(Number(volSum.q1_calm_bot_pnl ?? 0), true)}
          tone={Number(volSum.q1_calm_bot_pnl ?? 0) < 0 ? "bad" : "good"}
          hint={`Q1 cap ${pct(Number(volSum.q1_calm_capture_pct ?? 0))} vs Q4 ${pct(Number(volSum.q4_extreme_capture_pct ?? 0))}`}
        />
        <Kpi
          label="Limit vs Taker"
          value={eur(Number(exSum.limit_vs_taker_daily_eur ?? 0), true)}
          tone={Number(exSum.limit_vs_taker_daily_eur ?? 0) >= 0 ? "good" : "bad"}
          hint={`Fill ${pct(Number(exSum.fill_rate_hrs_pct ?? 0))} · Hit ${pct(Number(exSum.hit_rate_pct ?? 0))}`}
        />
        <Kpi
          label="Signal corr / bias"
          value={fundSum.s_hat_corr != null ? String(fundSum.s_hat_corr) : "—"}
          hint={`s_hat bias ${fundSum.s_hat_bias ?? "—"} · d_hat bias ${fundSum.d_hat_bias ?? "—"}`}
        />
      </div>

      {/* Sub-navigation across the 6 historical parts */}
      <div className="flex flex-wrap gap-1.5 border-b pb-2">
        {PART_TABS.map((t) => (
          <button
            key={t.id}
            onClick={() => setPartTab(t.id)}
            className={cn(
              "rounded-md px-3 py-1.5 text-xs font-medium transition-colors",
              partTab === t.id
                ? "bg-muted text-foreground ring-1 ring-border"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* Overview tab: ranked lacks + waterfall chart */}
      {partTab === "overview" && (
        <div className="space-y-4">
          <LacksPanel
            lacks={strat.findings}
            subtitle={`Zoradené podľa EUR/deň dopadu pre ${shortStrat(selectedStrat)}`}
          />
          {waterfallOption && (
            <Panel title="Waterfall: kde mizne Oracle strop (EUR/deň)" subtitle="L0 strop → L1 ablácie (smer, DA cena, volatilita, taker, 2-sided MM) → L2 bot">
              <EChartBox option={waterfallOption} height={300} />
            </Panel>
          )}
        </div>
      )}

      {/* Specific part tabs */}
      {partTab !== "overview" && strat.parts[partTab] && (
        <div className="space-y-4">
          {partTab === "waterfall" && waterfallOption && (
            <Panel title="Waterfall graf (EUR/deň)">
              <EChartBox option={waterfallOption} height={300} />
            </Panel>
          )}
          {partTab === "time_calendar" && monthlyOption && (
            <Panel title="Mesačná stabilita (Oracle vs Bot EUR/deň & Capture %)">
              <EChartBox option={monthlyOption} height={260} />
            </Panel>
          )}

          {/* Summary metrics chips */}
          <Panel title={strat.parts[partTab].title} subtitle="Kľúčové metriky tejto časti">
            <div className="grid gap-2 px-2 py-2 sm:grid-cols-2 lg:grid-cols-4">
              {Object.entries(strat.parts[partTab].summary)
                .filter(([, v]) => v != null && typeof v !== "object")
                .map(([k, v]) => (
                  <div key={k} className="rounded-lg border bg-muted/20 px-3 py-2">
                    <div className="text-[11px] text-muted-foreground">{k}</div>
                    <div className="mt-0.5 font-mono text-sm font-semibold tnum">{String(v)}</div>
                  </div>
                ))}
            </div>
          </Panel>

          {/* All tables belonging to this part */}
          {Object.entries(strat.parts[partTab].tables).map(([tname, rows]) => (
            <Panel key={tname} title={tname.replace(/_/g, " ").toUpperCase()}>
              <DataTable rows={rows} highlightCol="capture%" />
            </Panel>
          ))}
        </div>
      )}
    </div>
  );
}

export function OraclePartsPage() {
  const [scope, setScope] = useState<"current" | "r2" | "mixed">("current");
  const { data, error } = useOracleParts(scope === "current" ? "strategy=current" : scope === "r2" ? "round=r2" : "");
  const [mode, setMode] = useState<Mode>("live");

  const hasLive = Boolean(data?.live);
  const hasHist = Boolean(data?.historical_reports && data.historical_reports.length > 0);

  useEffect(() => {
    if (data && !hasLive && hasHist && mode === "live") {
      setMode("historical");
    }
  }, [data, hasLive, hasHist, mode]);

  if (error) return <Message tone="bad">Nepodarilo sa načítať Oracle diagnostiku: {error}</Message>;
  if (!data) return <Message>Načítavam Oracle per-parts diagnostiku…</Message>;

  return (
    <div className="space-y-6">
      {/* Header + Live / Historical switcher */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="flex items-center gap-2 text-lg font-semibold tracking-tight">
            <Sparkles className="size-5 text-warn" />
            Oracle Diagnostika (Per-Parts)
          </h1>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Rozklad teoretického stropu po častiach (signál, fundamenty, volatilita, čas, exekúcia/MM, crowd) a presný zoznam kde náš model lackuje.
          </p>
        </div>

        <div className="inline-flex rounded-lg border bg-card p-1 text-xs">
          <button
            onClick={() => setMode("live")}
            disabled={!hasLive}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors",
              mode === "live"
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground disabled:opacity-40",
            )}
          >
            <Radio className="size-3.5" />
            Live VM trh
          </button>
          <button
            onClick={() => setMode("historical")}
            disabled={!hasHist}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 font-medium transition-colors",
              mode === "historical"
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground disabled:opacity-40",
            )}
          >
            <Layers className="size-3.5" />
            Historický per-parts ({data.historical_reports.length})
          </button>
        </div>
      </div>

      {mode === "live" && (
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <div className="inline-flex rounded-lg border bg-card p-1">
            <button onClick={() => setScope("current")} className={cn("rounded-md px-3 py-1.5", scope === "current" ? "bg-primary text-primary-foreground" : "text-muted-foreground")}>Current strategy</button>
            <button onClick={() => setScope("r2")} className={cn("rounded-md px-3 py-1.5", scope === "r2" ? "bg-primary text-primary-foreground" : "text-muted-foreground")}>Round 2</button>
            <button onClick={() => setScope("mixed")} className={cn("rounded-md px-3 py-1.5", scope === "mixed" ? "bg-primary text-primary-foreground" : "text-muted-foreground")}>All live history</button>
          </div>
          {data.live?.meta && <span className="text-muted-foreground">{data.live.meta.strategy_filter ?? "mixed strategies"} · {data.live.meta.days} dní · coverage {data.live.meta.coverage_pct}% · {data.live.meta.start} → {data.live.meta.end}</span>}
        </div>
      )}

      {mode === "live" && data.live ? (
        <LiveOracleView live={data.live} />
      ) : mode === "historical" && hasHist ? (
        <HistoricalOracleView reports={data.historical_reports} />
      ) : (
        <Message>
          <div className="flex flex-col items-center gap-2">
            <TrendingUp className="size-5 text-muted-foreground" />
            <div>Žiadne Oracle per-parts dáta nie sú k dispozícii.</div>
            <div className="font-mono text-xs">
              Spusti: uv run python -m bot.oracle_eval --json-out runs/oracle_parts.json
            </div>
          </div>
        </Message>
      )}
    </div>
  );
}
