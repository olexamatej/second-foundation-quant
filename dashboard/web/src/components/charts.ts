// ECharts option builders (presentation only; numbers come from lib/metrics).
import type { ChartOption, Palette } from "./EChart";
import { tooltipBase } from "./EChart";
import { num, pct } from "@/lib/format";
import type { MarketBot } from "@/lib/market-bots";
import type { RegimeStat } from "@/lib/metrics";
import type { AnalysisHour, MarketDay, TeamsCumulativeSeries, TeamsDailyRow, TeamsDayHourRow, WeatherComponent, WeatherDaily, WeatherHour, WeatherPrediction, WeatherTech } from "@/lib/types";

const FONT = "IBM Plex Sans Variable, sans-serif";

function axisCommon(p: Palette) {
  return {
    axisLine: { lineStyle: { color: p.border } },
    axisTick: { show: false },
    axisLabel: { color: p.axis, fontSize: 11, fontFamily: FONT },
    splitLine: { lineStyle: { color: p.grid } },
  };
}

export const marketSeries = [
  { key: "day_ahead_price_eur_mwh", label: "Denní aukce", axis: 0, unit: "EUR/MWh" },
  { key: "realised_price_eur_mwh", label: "Vypořádání", axis: 0, unit: "EUR/MWh" },
  { key: "spread_eur_mwh", label: "Rozdíl cen", axis: 1, unit: "EUR/MWh" },
  { key: "day_ahead_volume_mw", label: "Objem aukce", axis: 2, unit: "MW" },
] as const;

const utcHours = Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, "0")}:00`);

export function marketOption(p: Palette, days: MarketDay[], bots: MarketBot[]): ChartOption {
  const multiDay = days.length > 1;
  const timestamps = days.flatMap(({ day }) => utcHours.map((hour) => `${day} ${hour}`));
  const byHour = new Map(days.flatMap(({ rows }) => rows.map((row) => [row.delivery_utc.slice(0, 16).replace("T", " "), row] as const)));
  const colors = [p.accent, p.good, p.bad, p.muted];
  const axes = bots.length ? [0, 1, 2, 3] : [0, 1, 2];
  return {
    animation: false,
    color: colors,
    grid: [
      { left: 66, right: 24, top: 24, height: 108 },
      { left: 66, right: 24, top: 172, height: 75 },
      { left: 66, right: 24, top: 287, height: 75 },
      ...(bots.length ? [{ left: 66, right: 24, top: 402, height: 75 }] : []),
    ],
    legend: bots.length > 1 ? {
      type: "scroll", top: 377, right: 22, width: "62%", selectedMode: false,
      data: bots.map(({ name }) => name), textStyle: { color: p.muted, fontSize: 11 },
      pageTextStyle: { color: p.muted }, pageIconColor: p.muted,
    } : undefined,
    xAxis: axes.map((gridIndex) => ({
      ...axisCommon(p),
      type: "category",
      gridIndex,
      data: timestamps,
      axisLabel: {
        ...axisCommon(p).axisLabel,
        show: gridIndex === axes.at(-1),
        hideOverlap: true,
        formatter: (label: string) => multiDay ? label.slice(5) : label.slice(11),
      },
    })),
    yAxis: ["Cena (EUR/MWh)", "Rozdíl (EUR/MWh)", "Objem (MW)", "Zisk a ztráta (EUR)"].slice(0, axes.length).map((name, gridIndex) => ({
      ...axisCommon(p),
      type: "value",
      gridIndex,
      name,
      nameTextStyle: { color: p.muted, align: "left" },
      scale: gridIndex === 0,
      splitNumber: 3,
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (value: number) => num(value, 0) },
    })),
    axisPointer: { link: [{ xAxisIndex: axes }] },
    tooltip: { ...tooltipBase(p), valueFormatter: (value: number | null) => num(value) },
    dataZoom: [
      { type: "inside", xAxisIndex: axes, zoomOnMouseWheel: "ctrl", moveOnMouseWheel: false },
      ...(multiDay ? [{
        type: "slider", xAxisIndex: axes, bottom: 12, height: 22, showDataShadow: false,
        textStyle: { color: p.muted },
      }] : []),
    ],
    series: [...marketSeries.map(({ key, label, axis }) => ({
      name: label,
      type: axis === 0 ? "line" : "bar",
      xAxisIndex: axis,
      yAxisIndex: axis,
      data: timestamps.map((time) => byHour.get(time)?.[key] ?? null),
      symbolSize: multiDay ? 2.5 : 5,
      barMaxWidth: 16,
    })), ...bots.map((bot, index) => ({
      name: bot.name,
      type: bots.length === 1 ? "bar" : "line",
      xAxisIndex: 3,
      yAxisIndex: 3,
      barMaxWidth: 16,
      symbolSize: multiDay ? 3 : 5,
      itemStyle: { color: colors[index % colors.length] },
      lineStyle: { color: colors[index % colors.length] },
      data: timestamps.map((time) => {
        const value = bot.hours.get(time)?.pnl_eur ?? null;
        return bots.length === 1 && value != null
          ? { value, itemStyle: { color: value < 0 ? p.bad : p.good } }
          : value;
      }),
    }))],
  };
}

export function spreadProfileOption(p: Palette, profile: { mean: number | null; count: number }[]): ChartOption {
  return {
    animation: false,
    grid: { left: 54, right: 18, top: 18, bottom: 28 },
    xAxis: {
      ...axisCommon(p), type: "category", data: utcHours,
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: { ...axisCommon(p), type: "value", splitNumber: 3 },
    tooltip: {
      ...tooltipBase(p),
      formatter: ([point]: { dataIndex: number }[]) => {
        if (!point) return "";
        const { mean, count } = profile[point.dataIndex];
        return `${utcHours[point.dataIndex]} UTC · ${num(mean, 2, true)} EUR/MWh<br/>Počet pozorování: ${count}`;
      },
    },
    series: [{
      type: "bar", barMaxWidth: 22,
      data: profile.map(({ mean }) => ({
        value: mean,
        itemStyle: { color: (mean ?? 0) < 0 ? p.bad : p.good },
      })),
    }],
  };
}

export function dayPnlOption(p: Palette, rows: AnalysisHour[]): ChartOption {
  const byHour = new Map(rows.map((row) => [row.delivery_utc.slice(11, 16), row]));
  const hasOracle = rows.some((row) => row.oracle_eval != null);
  return {
    animation: false,
    grid: { left: 72, right: 16, top: hasOracle ? 32 : 12, bottom: 25 },
    legend: hasOracle ? { top: 0, textStyle: { color: p.axis } } : undefined,
    xAxis: {
      ...axisCommon(p), type: "category", data: utcHours,
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p), type: "value", splitNumber: 4,
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (value: number) => num(value, 0) },
    },
    tooltip: { ...tooltipBase(p), valueFormatter: (value: number | null) => `${num(value, 2, true)} EUR` },
    series: [{
      name: "PnL týmu", type: "bar", barMaxWidth: 20,
      data: utcHours.map((hour) => {
        const value = byHour.get(hour)?.pnl_eur;
        return value == null ? null : { value, itemStyle: { color: value < 0 ? p.bad : p.good } };
      }),
    }, ...(hasOracle ? [{
      name: "Oracle eval", type: "line" as const, color: p.accent, symbolSize: 5,
      data: utcHours.map((hour) => byHour.get(hour)?.oracle_eval?.pnl_eur ?? null),
    }] : [])],
  };
}

function alpha(hex: string, a: number): string {
  const h = hex.replace("#", "");
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16));
  return `rgba(${r},${g},${b},${a})`;
}

/**
 * Cumulative curve (top) with an optional drawdown pane (bottom) sharing one x axis and one zoom.
 * `regimes` only feeds the tooltip.
 */
export function curveOption(opts: {
  p: Palette;
  ids: string[];
  cum: number[];
  dd?: number[];
  regimes?: string[] | null;
  label: string;
  signColored?: boolean;
}): ChartOption {
  const { p, ids, cum, dd, regimes, label, signColored } = opts;
  const withDd = !!dd;
  const xAxisIdx = withDd ? [0, 1] : [0];
  const grids = withDd
    ? [
        { left: 56, right: 20, top: 16, height: "58%" },
        { left: 56, right: 20, top: "72%", bottom: 56 },
      ]
    : [{ left: 56, right: 20, top: 16, bottom: 56 }];
  const xAxes = grids.map((_, i) => ({
    type: "category",
    gridIndex: i,
    data: ids,
    boundaryGap: false,
    ...axisCommon(p),
    axisLabel: { ...axisCommon(p).axisLabel, show: i === grids.length - 1, hideOverlap: true },
    splitLine: { show: false },
    axisPointer: { lineStyle: { color: p.axis, type: "dashed" } },
  }));
  const yAxes = grids.map((_, i) => ({
    type: "value",
    gridIndex: i,
    scale: false,
    splitNumber: i === 0 ? 4 : 2,
    ...axisCommon(p),
    axisLine: { show: false },
    axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
  }));
  const main = {
    name: label,
    type: "line",
    data: cum,
    xAxisIndex: 0,
    yAxisIndex: 0,
    showSymbol: false,
    smooth: false,
    lineStyle: { width: 2, color: signColored ? p.fg : p.accent },
    itemStyle: { color: signColored ? p.fg : p.accent },
    areaStyle: signColored
      ? undefined
      : {
          color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: alpha(p.accent, 0.18) }, { offset: 1, color: alpha(p.accent, 0) }] },
        },
    markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: p.axis, type: "solid", width: 1, opacity: 0.5 }, data: [{ yAxis: 0 }] },
  };
  const series: object[] = [main];
  if (signColored) {
    // Sign-colored fill: green above zero, red below (the line itself stays neutral).
    const band = (name: string, color: string, f: (v: number) => number) => ({
      name,
      type: "line",
      data: cum.map(f),
      xAxisIndex: 0,
      yAxisIndex: 0,
      showSymbol: false,
      silent: true,
      lineStyle: { width: 0 },
      areaStyle: { color: alpha(color, 0.22), origin: 0 },
      tooltip: { show: false },
    });
    series.push(band("_pos", p.good, (v) => Math.max(0, v)), band("_neg", p.bad, (v) => Math.min(0, v)));
  }
  if (withDd)
    series.push({
      name: "Drawdown",
      type: "line",
      data: dd,
      xAxisIndex: 1,
      yAxisIndex: 1,
      showSymbol: false,
      lineStyle: { width: 1, color: p.bad },
      itemStyle: { color: p.bad },
      areaStyle: { color: alpha(p.bad, 0.16) },
    });
  return {
    animation: false,
    grid: grids,
    xAxis: xAxes,
    yAxis: yAxes,
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number; seriesName: string; value: number; color: string }[]) => {
        const i = items[0]?.dataIndex ?? 0;
        const reg = regimes?.[i] ? ` <span style="color:${p.muted}">· ${regimes[i]}</span>` : "";
        const rows = items
          .filter((it) => !it.seriesName.startsWith("_"))
          .map((it) => `<div style="display:flex;justify-content:space-between;gap:16px"><span>${it.seriesName}</span><b style="font-variant-numeric:tabular-nums">${num(it.value, 2, true)}</b></div>`)
          .join("");
        return `<div style="font-weight:600;margin-bottom:4px">${ids[i]}${reg}</div>${rows}`;
      },
    },
    dataZoom: [
      { type: "inside", xAxisIndex: xAxisIdx },
      {
        type: "slider",
        xAxisIndex: xAxisIdx,
        height: 18,
        bottom: 10,
        borderColor: "transparent",
        backgroundColor: alpha(p.axis, 0.08),
        fillerColor: alpha(p.accent, 0.12),
        dataBackground: { lineStyle: { color: p.axis, opacity: 0.4 }, areaStyle: { color: p.axis, opacity: 0.08 } },
        selectedDataBackground: { lineStyle: { color: p.accent, opacity: 0.6 }, areaStyle: { color: p.accent, opacity: 0.12 } },
        handleStyle: { color: p.card, borderColor: p.axis },
        moveHandleStyle: { color: p.axis, opacity: 0.3 },
        textStyle: { color: p.axis, fontSize: 10 },
        labelFormatter: (_: number, v: string) => v,
      },
    ],
    series,
  };
}

/** Horizontal bars: mean value per regime, colored by sign. */
export function regimeOption(p: Palette, stats: RegimeStat[], valueLabel: string): ChartOption {
  // Axis spans zero and only the sides that have data, so all-positive bars use the full width.
  const lo = Math.min(0, ...stats.map((s) => s.mean));
  const hi = Math.max(0, ...stats.map((s) => s.mean));
  const pad = Math.max(1e-9, hi - lo) * 0.1;
  return {
    animation: false,
    grid: { left: 8, right: 64, top: 8, bottom: 8, containLabel: true },
    xAxis: { type: "value", min: lo < 0 ? lo - pad : 0, max: hi > 0 || lo === 0 ? hi + pad : 0, show: false },
    yAxis: {
      type: "category",
      data: stats.map((s) => s.regime),
      inverse: true,
      ...axisCommon(p),
      axisLine: { show: false },
      axisLabel: {
        color: p.fg,
        fontSize: 12,
        fontFamily: FONT,
        formatter: (v: string) => {
          const s = stats.find((x) => x.regime === v)!;
          return `{b|${v}}\n{m|n=${s.n} · výhra ${pct(s.winRate)}}`;
        },
        rich: { b: { color: p.fg, fontSize: 12, fontWeight: 600, lineHeight: 16 }, m: { color: p.muted, fontSize: 10, lineHeight: 14 } },
      },
    },
    tooltip: {
      ...tooltipBase(p),
      trigger: "item",
      formatter: (it: { dataIndex: number }) => {
        const s = stats[it.dataIndex];
        return `<b>${s.regime}</b><br/>${valueLabel}: <b>${num(s.mean, 2, true)}</b><br/>součet: ${num(s.total, 1, true)} · n=${s.n} · výhra ${pct(s.winRate)}`;
      },
    },
    series: [
      {
        type: "bar",
        barWidth: 18,
        data: stats.map((s) => ({
          value: s.mean,
          itemStyle: { color: s.mean >= 0 ? p.good : p.bad, borderRadius: s.mean >= 0 ? [0, 4, 4, 0] : [4, 0, 0, 4] },
          label: { position: s.mean >= 0 ? "right" : "left" },
        })),
        label: { show: true, color: p.fg, fontSize: 11, fontFamily: FONT, formatter: (it: { value: number }) => num(it.value, 2, true) },
        markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: p.axis, type: "solid", opacity: 0.6 }, data: [{ xAxis: 0 }] },
      },
    ],
  };
}

/** Cumulative PnL curve: Us vs top rivals in the selected window (+ optional full-sell benchmark). */
export function teamsCumulativeOption(
  p: Palette,
  seriesData: TeamsCumulativeSeries,
  showBenchmarks: boolean,
): ChartOption {
  const rivalColors = [p.good, "#f59e0b", "#a855f7", "#06b6d4"];
  const series: object[] = [
    {
      name: `${seriesData.us.team_name} (my)`,
      type: "line",
      data: seriesData.us.cumulative,
      showSymbol: seriesData.days.length <= 14,
      symbolSize: 5,
      lineStyle: { width: 3, color: p.accent },
      itemStyle: { color: p.accent },
      z: 5,
    },
    ...seriesData.rivals.map((rival, index) => ({
      name: `#${rival.window_rank} ${rival.team_name}`,
      type: "line",
      data: rival.cumulative,
      showSymbol: seriesData.days.length <= 14,
      symbolSize: 4,
      lineStyle: { width: 1.8, color: rivalColors[index % rivalColors.length] },
      itemStyle: { color: rivalColors[index % rivalColors.length] },
    })),
  ];
  if (showBenchmarks && seriesData.full_sell_cumulative) {
    series.push({
      name: "Plný prodej (benchmark)",
      type: "line",
      data: seriesData.full_sell_cumulative,
      showSymbol: false,
      lineStyle: { width: 1.3, type: "dashed", color: p.muted },
      itemStyle: { color: p.muted },
    });
  }
  return {
    animation: false,
    grid: { left: 72, right: 20, top: 38, bottom: 32 },
    legend: {
      type: "scroll",
      top: 4,
      left: 0,
      right: 0,
      textStyle: { color: p.muted, fontSize: 11, fontFamily: FONT },
      pageTextStyle: { color: p.muted },
      pageIconColor: p.muted,
    },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: seriesData.days,
      axisLabel: {
        ...axisCommon(p).axisLabel,
        hideOverlap: true,
        formatter: (value: string) => value.slice(5),
      },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      valueFormatter: (value: number | null) => `${num(value, 0, true)} EUR`,
    },
    series,
  };
}

/** Daily bar comparison: Our PnL vs Best team PnL on each day of the window. */
export function teamsDailyCompareOption(p: Palette, daily: TeamsDailyRow[]): ChartOption {
  const days = daily.map((d) => d.day);
  return {
    animation: false,
    grid: { left: 72, right: 20, top: 34, bottom: 30 },
    legend: {
      top: 2,
      left: 0,
      textStyle: { color: p.muted, fontSize: 11, fontFamily: FONT },
    },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: days,
      axisLabel: {
        ...axisCommon(p).axisLabel,
        hideOverlap: true,
        formatter: (value: string) => value.slice(5),
      },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number; seriesName: string; value: number }[]) => {
        const i = items[0]?.dataIndex ?? 0;
        const row = daily[i];
        if (!row) return "";
        return (
          `<div style="font-weight:600;margin-bottom:4px">${row.day} · pořadí #${row.our_day_rank}</div>` +
          `<div>My: <b>${num(row.our_pnl_eur, 0, true)} EUR</b></div>` +
          `<div>Vítěz dne (${row.best_team_name}): <b>${num(row.best_pnl_eur, 0, true)} EUR</b></div>` +
          `<div>Ztráta na 1. místo: <b>${num(row.best_gap_eur, 0, true)} EUR</b></div>` +
          `<div style="color:${p.muted};margin-top:3px">${row.best_style} · porazilo nás ${row.beating_us_count} týmů</div>`
        );
      },
    },
    series: [
      {
        name: "Naše PnL",
        type: "bar",
        barMaxWidth: 16,
        itemStyle: { color: p.accent },
        data: daily.map((d) => ({
          value: Math.round(d.our_pnl_eur),
          itemStyle: { color: d.our_pnl_eur < 0 ? p.bad : p.accent },
        })),
      },
      {
        name: "Nejlepší tým dne",
        type: "bar",
        barMaxWidth: 16,
        itemStyle: { color: alpha(p.good, 0.72) },
        data: daily.map((d) => Math.round(d.best_pnl_eur)),
      },
    ],
  };
}

/** Per-day hourly comparison: Our PnL vs Winner proxy PnL across 24 UTC hours. */
export function teamsDayHourlyOption(p: Palette, hours: TeamsDayHourRow[], proxyLabel: string): ChartOption {
  const byHour = new Map(hours.map((row) => [row.delivery_utc.slice(11, 16), row]));
  return {
    animation: false,
    grid: { left: 72, right: 16, top: 34, bottom: 26 },
    legend: {
      top: 2,
      left: 0,
      textStyle: { color: p.muted, fontSize: 11, fontFamily: FONT },
    },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: utcHours,
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      valueFormatter: (value: number | null) => `${num(value, 0, true)} EUR`,
    },
    series: [
      {
        name: "Naše PnL",
        type: "bar",
        barMaxWidth: 14,
        itemStyle: { color: p.accent },
        data: utcHours.map((h) => {
          const v = byHour.get(h)?.our_pnl_eur;
          return v == null ? null : { value: Math.round(v), itemStyle: { color: v < 0 ? p.bad : p.accent } };
        }),
      },
      {
        name: proxyLabel,
        type: "bar",
        barMaxWidth: 14,
        itemStyle: { color: alpha(p.good, 0.58) },
        data: utcHours.map((h) => {
          const v = byHour.get(h)?.winner_proxy_pnl_eur;
          return v == null ? null : Math.round(v);
        }),
      },
    ],
  };
}

function zeroMarkLine(p: Palette) {
  return {
    silent: true,
    symbol: "none",
    label: { show: false },
    lineStyle: { color: p.axis, type: "solid", width: 1, opacity: 0.55 },
    data: [{ yAxis: 0 }],
  };
}

const PROVIDER_NAMES = ["F1", "F2", "F3", "F4"] as const;

export function weatherTechOption(p: Palette, hours: WeatherHour[], tech: WeatherTech): ChartOption {
  const multiDay = new Set(hours.map((h) => h.day)).size > 1;
  const labels = hours.map((h) => h.delivery_utc.slice(0, 16).replace("T", " "));
  const providerColor = alpha(p.axis, 0.5);

  const providerSeries = PROVIDER_NAMES.map((name, idx) => ({
    name,
    type: "line",
    showSymbol: false,
    lineStyle: { width: 1, color: providerColor },
    itemStyle: { color: providerColor },
    emphasis: { lineStyle: { width: 1.5, color: p.muted } },
    z: 1,
    data: hours.map((h) => h[tech].forecasters[idx]),
  }));

  return {
    animation: false,
    grid: { left: 58, right: 16, top: 18, bottom: multiDay ? 54 : 28 },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      boundaryGap: false,
      data: labels,
      splitLine: { show: false },
      axisLabel: {
        ...axisCommon(p).axisLabel,
        hideOverlap: true,
        formatter: (label: string) => (multiDay ? label.slice(5) : label.slice(11)),
      },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      scale: tech === "load",
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const h = hours[idx];
        const cell = h[tech];
        const row = (label: string, val: string, bold = false) =>
          `<div style="display:flex;justify-content:space-between;gap:14px"><span style="color:${bold ? p.fg : p.muted}">${label}</span><span style="font-variant-numeric:tabular-nums;${bold ? "font-weight:600" : ""}">${val}</span></div>`;
        const fRows = PROVIDER_NAMES.map((name, i) => row(name, `${num(cell.forecasters[i], 0)} MW`)).join("");
        return [
          `<div style="font-weight:600;margin-bottom:4px">${labels[idx]} UTC</div>`,
          row("Realised", `${num(cell.realised, 0)} MW`, true),
          row("DA view", `${num(cell.da_view, 0)} MW`, true),
          row("Error", `${num(cell.error_mw, 0, true)} MW (${num(cell.implied_eur, 2, true)} EUR/MWh)`),
          `<div style="margin-top:4px;padding-top:4px;border-top:1px solid ${p.border}">${fRows}</div>`,
        ].join("");
      },
    },
    dataZoom: [
      { type: "inside", zoomOnMouseWheel: "ctrl", moveOnMouseWheel: false },
      ...(multiDay
        ? [{
            type: "slider",
            height: 18,
            bottom: 8,
            showDataShadow: false,
            borderColor: "transparent",
            backgroundColor: alpha(p.axis, 0.08),
            fillerColor: alpha(p.accent, 0.14),
            textStyle: { color: p.muted, fontSize: 10 },
          }]
        : []),
    ],
    series: [
      ...providerSeries,
      {
        name: "DA view",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2, color: p.accent },
        itemStyle: { color: p.accent },
        z: 3,
        data: hours.map((h) => h[tech].da_view),
      },
      {
        name: "Realised",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2.2, color: p.good },
        itemStyle: { color: p.good },
        z: 4,
        data: hours.map((h) => h[tech].realised),
      },
    ],
  };
}

export function weatherThermalOption(p: Palette, hours: WeatherHour[]): ChartOption {
  const multiDay = new Set(hours.map((h) => h.day)).size > 1;
  const labels = hours.map((h) => h.delivery_utc.slice(0, 16).replace("T", " "));

  return {
    animation: false,
    grid: { left: 58, right: 16, top: 18, bottom: multiDay ? 54 : 28 },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      boundaryGap: false,
      data: labels,
      splitLine: { show: false },
      axisLabel: {
        ...axisCommon(p).axisLabel,
        hideOverlap: true,
        formatter: (label: string) => (multiDay ? label.slice(5) : label.slice(11)),
      },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      scale: true,
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const cell = hours[idx].thermal;
        const row = (label: string, val: string, bold = false) =>
          `<div style="display:flex;justify-content:space-between;gap:14px"><span style="color:${bold ? p.fg : p.muted}">${label}</span><span style="font-variant-numeric:tabular-nums;${bold ? "font-weight:600" : ""}">${val}</span></div>`;
        return [
          `<div style="font-weight:600;margin-bottom:4px">${labels[idx]} UTC</div>`,
          row("Available", `${num(cell.available, 0)} MW`, true),
          row("Announced", `${num(cell.announced, 0)} MW`, true),
          row("Error", `${num(cell.error_mw, 0, true)} MW (${num(cell.implied_eur, 2, true)} EUR/MWh)`),
        ].join("");
      },
    },
    dataZoom: [
      { type: "inside", zoomOnMouseWheel: "ctrl", moveOnMouseWheel: false },
      ...(multiDay
        ? [{
            type: "slider",
            height: 18,
            bottom: 8,
            showDataShadow: false,
            borderColor: "transparent",
            backgroundColor: alpha(p.axis, 0.08),
            fillerColor: alpha(p.accent, 0.14),
            textStyle: { color: p.muted, fontSize: 10 },
          }]
        : []),
    ],
    series: [
      {
        name: "Announced",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2, color: p.accent },
        itemStyle: { color: p.accent },
        z: 3,
        data: hours.map((h) => h.thermal.announced),
      },
      {
        name: "Available",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2.2, color: p.good },
        itemStyle: { color: p.good },
        z: 4,
        data: hours.map((h) => h.thermal.available),
      },
    ],
  };
}

export function weatherDailyErrorOption(p: Palette, daily: WeatherDaily[], comp: WeatherComponent): ChartOption {
  return {
    animation: false,
    grid: { left: 56, right: 14, top: 14, bottom: 26 },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: daily.map((d) => d.day.slice(5)),
      splitLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const d = daily[idx];
        const mw = d.mean_error_mw[comp];
        const eur = d.implied_eur[comp];
        return [
          `<div style="font-weight:600;margin-bottom:3px">${d.day}</div>`,
          `<div>Error: <b style="font-variant-numeric:tabular-nums">${num(mw, 0, true)} MW</b></div>`,
          `<div>Implied spread: <b style="font-variant-numeric:tabular-nums">${num(eur, 2, true)} EUR/MWh</b></div>`,
          `<div style="color:${p.muted}">Realised hours: ${d.realised_hours} / 24</div>`,
        ].join("");
      },
    },
    series: [
      {
        name: comp,
        type: "bar",
        barMaxWidth: 22,
        markLine: zeroMarkLine(p),
        data: daily.map((d) => {
          const val = d.mean_error_mw[comp];
          return val == null
            ? null
            : { value: val, itemStyle: { color: val >= 0 ? p.good : p.bad, borderRadius: val >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3] } };
        }),
      },
    ],
  };
}

export function weatherRollingEurOption(p: Palette, daily: WeatherDaily[]): ChartOption {
  const days = daily.map((d) => d.day.slice(5));
  return {
    animation: false,
    grid: { left: 56, right: 18, top: 36, bottom: 28 },
    legend: {
      top: 2,
      right: 12,
      itemWidth: 14,
      itemHeight: 8,
      textStyle: { color: p.muted, fontSize: 11, fontFamily: FONT },
    },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: days,
      splitLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const d = daily[idx];
        const r = d.rolling_7d_implied_eur;
        const row = (label: string, val: number | null, bold = false) =>
          `<div style="display:flex;justify-content:space-between;gap:14px"><span style="color:${bold ? p.fg : p.muted}">${label}</span><span style="font-variant-numeric:tabular-nums;${bold ? "font-weight:600" : ""}">${num(val, 2, true)} EUR/MWh</span></div>`;
        return [
          `<div style="font-weight:600;margin-bottom:4px">${d.day}</div>`,
          row("Daily implied total", d.implied_eur.total, true),
          ...(d.mean_spread_eur_mwh != null ? [row("Realised spread", d.mean_spread_eur_mwh)] : []),
          `<div style="margin-top:4px;padding-top:4px;border-top:1px solid ${p.border}">`,
          row("7d total", r.total, true),
          row("7d wind", r.wind),
          row("7d solar", r.solar),
          row("7d load", r.load),
          row("7d thermal", r.thermal),
          `</div>`,
        ].join("");
      },
    },
    series: [
      {
        name: "Daily total",
        type: "bar",
        barMaxWidth: 16,
        z: 1,
        data: daily.map((d) => {
          const val = d.implied_eur.total;
          return val == null
            ? null
            : { value: val, itemStyle: { color: alpha(val >= 0 ? p.good : p.bad, 0.24) } };
        }),
      },
      {
        name: "Total (7d)",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2.4, color: p.fg },
        itemStyle: { color: p.fg },
        markLine: zeroMarkLine(p),
        z: 5,
        data: daily.map((d) => d.rolling_7d_implied_eur.total),
      },
      {
        name: "Wind (7d)",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 1.8, color: p.accent },
        itemStyle: { color: p.accent },
        z: 4,
        data: daily.map((d) => d.rolling_7d_implied_eur.wind),
      },
      {
        name: "Solar (7d)",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 1.5, color: p.warn },
        itemStyle: { color: p.warn },
        z: 3,
        data: daily.map((d) => d.rolling_7d_implied_eur.solar),
      },
      {
        name: "Load (7d)",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 1.5, color: p.good },
        itemStyle: { color: p.good },
        z: 3,
        data: daily.map((d) => d.rolling_7d_implied_eur.load),
      },
      {
        name: "Thermal (7d)",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 1.4, color: p.muted, type: "dashed" },
        itemStyle: { color: p.muted },
        z: 2,
        data: daily.map((d) => d.rolling_7d_implied_eur.thermal),
      },
    ],
  };
}

export function weatherPredictionTiltOption(p: Palette, prediction: WeatherPrediction): ChartOption {
  const byHour = new Map(prediction.hours.map((h) => [h.hour, h]));
  return {
    animation: false,
    grid: { left: 54, right: 14, top: 14, bottom: 26 },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      data: utcHours,
      splitLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const h = byHour.get(idx);
        if (!h) return "";
        const row = (label: string, eur: number | null, mw: number | null, bold = false) =>
          `<div style="display:flex;justify-content:space-between;gap:14px"><span style="color:${bold ? p.fg : p.muted}">${label}</span><span style="font-variant-numeric:tabular-nums;${bold ? "font-weight:600" : ""}">${num(eur, 2, true)} EUR/MWh${mw != null ? ` (${num(mw, 0, true)} MW)` : ""}</span></div>`;
        return [
          `<div style="font-weight:600;margin-bottom:4px">${prediction.day} ${utcHours[idx]} UTC (estimate)</div>`,
          row("Implied tilt", h.implied_total_eur, null, true),
          row("Wind", h.wind.implied_eur, h.wind.bias_mw),
          row("Solar", h.solar.implied_eur, h.solar.bias_mw),
          row("Load", h.load.implied_eur, h.load.bias_mw),
          row("Thermal", h.thermal.implied_eur, h.thermal.bias_mw),
        ].join("");
      },
    },
    series: [
      {
        name: "Estimated spread tilt",
        type: "bar",
        barMaxWidth: 20,
        markLine: zeroMarkLine(p),
        data: utcHours.map((_, idx) => {
          const val = byHour.get(idx)?.implied_total_eur ?? null;
          return val == null
            ? null
            : { value: val, itemStyle: { color: val >= 0 ? p.good : p.bad, borderRadius: val >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3] } };
        }),
      },
    ],
  };
}

export function weatherPredictionTechOption(
  p: Palette,
  prediction: WeatherPrediction,
  comp: WeatherComponent,
): ChartOption {
  const byHour = new Map(prediction.hours.map((h) => [h.hour, h]));
  const baseLabel = comp === "thermal" ? "Announced" : "DA view";

  const baseVal = (idx: number) => {
    const h = byHour.get(idx);
    if (!h) return null;
    return comp === "thermal" ? h.thermal.announced : h[comp].da_view;
  };
  const estVal = (idx: number) => {
    const h = byHour.get(idx);
    if (!h) return null;
    return h[comp].estimate_mw;
  };

  return {
    animation: false,
    grid: { left: 58, right: 14, top: 14, bottom: 26 },
    xAxis: {
      ...axisCommon(p),
      type: "category",
      boundaryGap: false,
      data: utcHours,
      splitLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, hideOverlap: true },
    },
    yAxis: {
      ...axisCommon(p),
      type: "value",
      scale: comp === "load" || comp === "thermal",
      splitNumber: 4,
      axisLine: { show: false },
      axisLabel: { ...axisCommon(p).axisLabel, formatter: (v: number) => num(v, 0) },
    },
    tooltip: {
      ...tooltipBase(p),
      formatter: (items: { dataIndex: number }[]) => {
        const idx = items[0]?.dataIndex;
        if (idx == null) return "";
        const h = byHour.get(idx);
        if (!h) return "";
        const cell = h[comp];
        const base = comp === "thermal" ? h.thermal.announced : h[comp].da_view;
        const row = (label: string, val: string, bold = false) =>
          `<div style="display:flex;justify-content:space-between;gap:14px"><span style="color:${bold ? p.fg : p.muted}">${label}</span><span style="font-variant-numeric:tabular-nums;${bold ? "font-weight:600" : ""}">${val}</span></div>`;
        return [
          `<div style="font-weight:600;margin-bottom:4px">${prediction.day} ${utcHours[idx]} UTC (estimate)</div>`,
          row(baseLabel, `${num(base, 0)} MW`),
          row("Bias-corrected est.", `${num(cell.estimate_mw, 0)} MW`, true),
          row("7d bias", `${num(cell.bias_mw, 0, true)} MW`),
          row("Implied tilt", `${num(cell.implied_eur, 2, true)} EUR/MWh`),
        ].join("");
      },
    },
    series: [
      {
        name: baseLabel,
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2, color: p.accent },
        itemStyle: { color: p.accent },
        data: utcHours.map((_, idx) => baseVal(idx)),
      },
      {
        name: "Bias-corrected estimate",
        type: "line",
        showSymbol: false,
        lineStyle: { width: 2.2, color: p.warn, type: "dashed" },
        itemStyle: { color: p.warn },
        data: utcHours.map((_, idx) => estVal(idx)),
      },
    ],
  };
}
