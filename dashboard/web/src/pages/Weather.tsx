import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  weatherDailyErrorOption,
  weatherPredictionTechOption,
  weatherPredictionTiltOption,
  weatherRollingEurOption,
  weatherTechOption,
  weatherThermalOption,
} from "@/components/charts";
import { Message, Panel, Pill } from "@/components/common";
import { EChart } from "@/components/EChart";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useMarketDays, useWeather } from "@/lib/api";
import { num } from "@/lib/format";
import type {
  MarketSource,
  WeatherComponent,
  WeatherDaily,
  WeatherForecasterKey,
  WeatherPrediction,
  WeatherResponse,
  WeatherTech,
} from "@/lib/types";
import { cn } from "@/lib/utils";

const SOURCE_LABELS: Record<MarketSource, string> = {
  live: "Live",
  archive: "Archive",
};

const SPANS = [
  { days: 1, label: "1d" },
  { days: 7, label: "7d" },
  { days: 14, label: "14d" },
  { days: 30, label: "30d" },
  { days: 60, label: "60d" },
] as const;

const TECHS: { key: WeatherTech; label: string }[] = [
  { key: "wind", label: "Wind" },
  { key: "solar", label: "Solar" },
  { key: "load", label: "Load" },
];

const COMPONENTS: { key: WeatherComponent; label: string }[] = [
  { key: "wind", label: "Wind" },
  { key: "solar", label: "Solar" },
  { key: "load", label: "Load" },
  { key: "thermal", label: "Thermal" },
];

const FORECASTER_KEYS: { key: WeatherForecasterKey; label: string }[] = [
  { key: "forecaster_1", label: "F1" },
  { key: "forecaster_2", label: "F2" },
  { key: "forecaster_3", label: "F3" },
  { key: "forecaster_4", label: "F4" },
];

function meanOf(values: (number | null)[]): number | null {
  const valid = values.filter((v): v is number => v != null && Number.isFinite(v));
  return valid.length ? valid.reduce((a, b) => a + b, 0) / valid.length : null;
}

function signedTone(value: number | null): string {
  if (value == null || value === 0) return "";
  return value > 0 ? "text-good" : "text-bad";
}

export function WeatherPage() {
  const { data: daysData, error } = useMarketDays();
  const [selectedSource, setSource] = useState<MarketSource>();
  const live = daysData?.live_days ?? [];
  const archive = daysData?.archive_days ?? [];
  const source: MarketSource = selectedSource ?? (live.length ? "live" : "archive");
  const availableDays = source === "live" ? live : archive;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Weather</h1>
          <p className="mt-1 text-sm text-muted-foreground">Forecast error and implied spread impact (UTC)</p>
        </div>
        {daysData && (
          <div role="group" aria-label="Data source" className="flex gap-1">
            {(["live", "archive"] as const).map((value) => (
              <Button
                key={value}
                variant={source === value ? "secondary" : "ghost"}
                aria-pressed={source === value}
                disabled={!(value === "live" ? live.length : archive.length)}
                onClick={() => setSource(value)}
              >
                {SOURCE_LABELS[value]}
              </Button>
            ))}
          </div>
        )}
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {availableDays.length ? (
        <WeatherPeriod key={source} source={source} availableDays={availableDays} />
      ) : daysData ? (
        <Message>No weather data available.</Message>
      ) : (
        !error && <Message>Loading weather data…</Message>
      )}
    </div>
  );
}

function WeatherPeriod({ source, availableDays }: { source: MarketSource; availableDays: string[] }) {
  const [span, setSpan] = useState<number>(14);
  const [selectedEnd, setEnd] = useState("");
  const latest = availableDays.at(-1)!;
  const pinnedEnd = availableDays.includes(selectedEnd) ? selectedEnd : "";
  const end = pinnedEnd || latest;
  const index = availableDays.indexOf(end);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-y py-2">
        <div role="group" aria-label="Range" className="flex flex-wrap gap-1">
          {SPANS.map(({ days, label }) => (
            <Button
              key={days}
              size="sm"
              variant={span === days ? "secondary" : "ghost"}
              aria-pressed={span === days}
              onClick={() => setSpan(days)}
            >
              {label}
            </Button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <Button
            variant="outline"
            size="icon"
            aria-label="Previous day"
            disabled={index <= 0}
            onClick={() => setEnd(availableDays[index - 1])}
          >
            <ChevronLeft />
          </Button>
          <select
            aria-label={span === 1 ? "Delivery day UTC" : "Range end UTC"}
            className="h-9 rounded-md border bg-card px-2 text-sm"
            value={pinnedEnd}
            onChange={(event) => setEnd(event.target.value)}
          >
            <option value="">Latest · {latest}</option>
            {availableDays.toReversed().map((day) => (
              <option key={day} value={day}>{day}</option>
            ))}
          </select>
          <Button
            variant="outline"
            size="icon"
            aria-label="Next day"
            disabled={index === availableDays.length - 1}
            onClick={() => setEnd(availableDays[index + 1])}
          >
            <ChevronRight />
          </Button>
        </div>
      </div>
      <WeatherWindow key={`${source}/${span}/${end}`} source={source} end={end} span={span} />
    </>
  );
}

function WeatherWindow({ source, end, span }: { source: MarketSource; end: string; span: number }) {
  const { data, error } = useWeather(source, end, span);
  if (!data) return error ? <Message tone="bad">{error}</Message> : <Message>Loading weather window…</Message>;

  const realisedHours = data.daily.reduce((sum, d) => sum + d.realised_hours, 0);
  const windMeanMw = meanOf(data.daily.map((d) => d.mean_error_mw.wind));
  const windMeanEur = meanOf(data.daily.map((d) => d.implied_eur.wind));
  const totalMeanEur = meanOf(data.daily.map((d) => d.implied_eur.total));
  const settledMeanSpread = meanOf(data.daily.map((d) => d.mean_spread_eur_mwh));

  return (
    <div className="space-y-5">
      {error && <Message tone="bad">{error}</Message>}
      <div className="grid grid-cols-2 gap-x-5 gap-y-3 sm:grid-cols-4">
        <Metric label="Window (UTC)" value={data.start === data.end ? data.end : `${data.start} – ${data.end}`} />
        <Metric label="Realised hours" value={`${realisedHours} / ${data.days_requested * 24}`} />
        <Metric
          label="Mean wind error"
          value={`${num(windMeanMw, 0, true)} MW`}
          sub={`${num(windMeanEur, 2, true)} EUR/MWh`}
          toneClass={signedTone(windMeanEur)}
        />
        <Metric
          label="Mean implied spread"
          value={`${num(totalMeanEur, 2, true)} EUR/MWh`}
          sub={settledMeanSpread != null ? `Realised ${num(settledMeanSpread, 2, true)}` : undefined}
          toneClass={signedTone(totalMeanEur)}
        />
      </div>

      {data.prediction && <PredictionPanel prediction={data.prediction} />}

      {data.daily.length > 0 && (
        <Panel
          title="Rolling 7-day implied spread"
          subtitle="Daily total bars and 7-day rolling mean by component (EUR/MWh)"
        >
          <EChart build={(p) => weatherRollingEurOption(p, data.daily)} height={260} deps={[data]} />
        </Panel>
      )}

      <DailyErrorsGrid daily={data.daily} />

      <HourlyTechGrid data={data} />

      <ProviderMaePanel data={data} />
    </div>
  );
}

function Metric({
  label,
  value,
  sub,
  toneClass,
}: {
  label: string;
  value: string;
  sub?: string;
  toneClass?: string;
}) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={cn("mt-1 text-sm font-semibold tnum", toneClass)}>{value}</div>
      {sub && <div className="text-xs text-muted-foreground tnum">{sub}</div>}
    </div>
  );
}

type PredictionView = "tilt" | WeatherComponent;

function PredictionPanel({ prediction }: { prediction: WeatherPrediction }) {
  const [view, setView] = useState<PredictionView>("tilt");
  const basisFirst = prediction.basis_days[0];
  const basisLast = prediction.basis_days.at(-1);
  const basisLabel = basisFirst && basisLast ? `${basisFirst} – ${basisLast}` : "–";
  const { summary } = prediction;

  return (
    <Panel
      title={`Upcoming round · ${prediction.day}`}
      subtitle={`Bias-corrected estimate from trailing ${prediction.basis_days.length}-day hourly errors (${basisLabel}), thermal from ${prediction.thermal_basis_days} days`}
      action={<Pill tone="warn">Estimate</Pill>}
    >
      <div className="space-y-4 px-2 pt-2">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Component</TableHead>
              <TableHead className="text-right">DA view (MW)</TableHead>
              <TableHead className="text-right">7d bias (MW)</TableHead>
              <TableHead className="text-right">Estimate (MW)</TableHead>
              <TableHead className="text-right">Implied tilt (EUR/MWh)</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {COMPONENTS.map(({ key, label }) => {
              const tilt = summary.mean_implied_eur[key];
              return (
                <TableRow key={key}>
                  <TableCell className="font-medium">{label}</TableCell>
                  <TableCell className="text-right font-mono tnum">{num(summary.mean_da_view_mw[key], 0)}</TableCell>
                  <TableCell className="text-right font-mono tnum">{num(summary.mean_bias_mw[key], 0, true)}</TableCell>
                  <TableCell className="text-right font-mono tnum">{num(summary.mean_estimate_mw[key], 0)}</TableCell>
                  <TableCell className={cn("text-right font-mono tnum", signedTone(tilt))}>
                    {num(tilt, 2, true)}
                  </TableCell>
                </TableRow>
              );
            })}
            <TableRow className="border-t-2 font-semibold">
              <TableCell>Total implied tilt</TableCell>
              <TableCell className="text-right text-muted-foreground">–</TableCell>
              <TableCell className="text-right text-muted-foreground">–</TableCell>
              <TableCell className="text-right text-muted-foreground">–</TableCell>
              <TableCell className={cn("text-right font-mono tnum", signedTone(summary.mean_implied_eur.total))}>
                {num(summary.mean_implied_eur.total, 2, true)}
              </TableCell>
            </TableRow>
          </TableBody>
        </Table>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div role="group" aria-label="Estimate chart" className="flex flex-wrap gap-1">
              {(
                [
                  ["tilt", "Implied tilt (EUR/MWh)"],
                  ["wind", "Wind"],
                  ["solar", "Solar"],
                  ["load", "Load"],
                  ["thermal", "Thermal"],
                ] as const
              ).map(([key, label]) => (
                <Button
                  key={key}
                  size="sm"
                  variant={view === key ? "secondary" : "ghost"}
                  aria-pressed={view === key}
                  onClick={() => setView(key)}
                >
                  {label}
                </Button>
              ))}
            </div>
            {view !== "tilt" && (
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-3 bg-accent-line" />
                  {view === "thermal" ? "Announced" : "DA view"}
                </span>
                <span className="flex items-center gap-1.5">
                  <span className="h-0.5 w-3 border-t-2 border-dashed border-warn" />
                  Estimate
                </span>
              </div>
            )}
          </div>
          <EChart
            build={(p) =>
              view === "tilt"
                ? weatherPredictionTiltOption(p, prediction)
                : weatherPredictionTechOption(p, prediction, view)
            }
            height={210}
            deps={[prediction, view]}
          />
        </div>
      </div>
    </Panel>
  );
}

function DailyErrorsGrid({ daily }: { daily: WeatherDaily[] }) {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {COMPONENTS.map(({ key, label }) => {
        const avgMw = meanOf(daily.map((d) => d.mean_error_mw[key]));
        const avgEur = meanOf(daily.map((d) => d.implied_eur[key]));
        return (
          <Panel
            key={key}
            title={`${label} daily error`}
            subtitle={key === "thermal" ? "Available minus announced (MW)" : "Realised minus DA view (MW)"}
            action={
              <span className={cn("font-mono text-xs tnum", signedTone(avgEur))}>
                {num(avgMw, 0, true)} MW · {num(avgEur, 2, true)} EUR
              </span>
            }
          >
            <EChart build={(p) => weatherDailyErrorOption(p, daily, key)} height={185} deps={[daily, key]} />
          </Panel>
        );
      })}
    </div>
  );
}

function HourlyTechGrid({ data }: { data: WeatherResponse }) {
  if (!data.hours.length) {
    return <Message>No hourly outlook or realised records in this window.</Message>;
  }
  const legend = (
    <div className="flex flex-wrap gap-x-4 gap-y-1 px-2 pt-1 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5"><span className="h-px w-3 bg-muted-foreground/50" />F1–F4</span>
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-accent-line" />DA view</span>
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-good" />Realised</span>
    </div>
  );
  const thermalLegend = (
    <div className="flex flex-wrap gap-x-4 gap-y-1 px-2 pt-1 text-xs text-muted-foreground">
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-accent-line" />Announced</span>
      <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-good" />Available</span>
    </div>
  );

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      {TECHS.map(({ key, label }) => (
        <Panel key={key} title={`${label} hourly (MW)`}>
          {legend}
          <EChart build={(p) => weatherTechOption(p, data.hours, key)} height={240} deps={[data.hours, key]} preserveZoom />
        </Panel>
      ))}
      <Panel title="Thermal hourly (MW)">
        {thermalLegend}
        <EChart build={(p) => weatherThermalOption(p, data.hours)} height={240} deps={[data.hours]} preserveZoom />
      </Panel>
    </div>
  );
}

function ProviderMaePanel({ data }: { data: WeatherResponse }) {
  return (
    <Panel title="Provider MAE (MW)" subtitle="Mean absolute error against realised generation and load">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Technology</TableHead>
            {FORECASTER_KEYS.map(({ key, label }) => (
              <TableHead key={key} className="text-right">{label}</TableHead>
            ))}
            <TableHead className="text-right">DA view</TableHead>
            <TableHead className="text-right">Hours</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {TECHS.map(({ key, label }) => {
            const row = data.provider_mae[key];
            const candidates = [...FORECASTER_KEYS.map(({ key: fk }) => row[fk]), row.da_view].filter(
              (v): v is number => v != null,
            );
            const best = candidates.length ? Math.min(...candidates) : null;
            return (
              <TableRow key={key}>
                <TableCell className="font-medium">{label}</TableCell>
                {FORECASTER_KEYS.map(({ key: fk }) => {
                  const v = row[fk];
                  return (
                    <TableCell
                      key={fk}
                      className={cn("text-right font-mono tnum", best != null && v === best && "font-semibold text-good")}
                    >
                      {num(v, 1)}
                    </TableCell>
                  );
                })}
                <TableCell
                  className={cn("text-right font-mono tnum", best != null && row.da_view === best && "font-semibold text-good")}
                >
                  {num(row.da_view, 1)}
                </TableCell>
                <TableCell className="text-right font-mono tnum text-muted-foreground">{row.hours}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Panel>
  );
}
