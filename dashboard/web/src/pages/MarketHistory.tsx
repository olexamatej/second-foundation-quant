import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Message, Panel } from "@/components/common";
import { EChart } from "@/components/EChart";
import { marketOption, marketSeries, spreadProfileOption } from "@/components/charts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useMarketDays, useMarketRange } from "@/lib/api";
import { num } from "@/lib/format";
import type { MarketDay, MarketHour, MarketSource } from "@/lib/types";

const sourceLabels = { live: "Živá data", archive: "Archiv bez týmů" };
const spans = [{ days: 1, label: "1 den" }, { days: 7, label: "7 dní" }, { days: 14, label: "14 dní" }, { days: 30, label: "30 dní" }];

export function MarketHistory() {
  const { data, error } = useMarketDays();
  const [selectedSource, setSource] = useState<MarketSource>();
  const live = data?.live_days ?? [];
  const archive = data?.archive_days ?? [];
  const source = selectedSource ?? (live.length ? "live" : "archive");
  const availableDays = source === "live" ? live : archive;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Trh</h1>
          <p className="mt-1 text-sm text-muted-foreground">Ceny, spread a objem podle času dodávky v UTC</p>
        </div>
        {data && (
          <div role="group" aria-label="Zdroj dat" className="flex gap-1">
            {(["live", "archive"] as const).map((value) => (
              <Button key={value} variant={source === value ? "secondary" : "ghost"}
                aria-pressed={source === value} disabled={!(value === "live" ? live.length : archive.length)}
                onClick={() => setSource(value)}>
                {sourceLabels[value]}
              </Button>
            ))}
          </div>
        )}
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {availableDays.length ? (
        <MarketPeriod key={source} source={source} availableDays={availableDays} />
      ) : data ? (
        <Message>Čekám na data trhu.</Message>
      ) : !error && (
        <Message>Načítám data trhu…</Message>
      )}
    </div>
  );
}

function MarketPeriod({ source, availableDays }: { source: MarketSource; availableDays: string[] }) {
  const [span, setSpan] = useState(7);
  const [selectedEnd, setEnd] = useState("");
  const latest = availableDays.at(-1)!;
  const pinnedEnd = availableDays.includes(selectedEnd) ? selectedEnd : "";
  const end = pinnedEnd || latest;
  const index = availableDays.indexOf(end);

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-y py-2">
        <div role="group" aria-label="Rozsah" className="flex flex-wrap gap-1">
          {spans.map(({ days, label }) => (
            <Button key={days} size="sm" variant={span === days ? "secondary" : "ghost"}
              aria-pressed={span === days} onClick={() => setSpan(days)}>{label}</Button>
          ))}
        </div>
        <div className="flex items-center gap-1">
          <Button variant="outline" size="icon" aria-label="Předchozí datum" disabled={index <= 0} onClick={() => setEnd(availableDays[index - 1])}>
            <ChevronLeft />
          </Button>
          <select aria-label={span === 1 ? "Den dodávky UTC" : "Konec období UTC"}
            className="h-9 rounded-md border bg-card px-2 text-sm" value={pinnedEnd}
            onChange={(event) => setEnd(event.target.value)}>
            <option value="">Nejnovější · {latest}</option>
            {availableDays.toReversed().map((day) => <option key={day} value={day}>{day}</option>)}
          </select>
          <Button variant="outline" size="icon" aria-label="Další datum" disabled={index === availableDays.length - 1} onClick={() => setEnd(availableDays[index + 1])}>
            <ChevronRight />
          </Button>
        </div>
      </div>
      <MarketWindow key={`${span}/${end}`} source={source} end={end} span={span} />
    </>
  );
}

function MarketWindow({ source, end, span }: { source: MarketSource; end: string; span: number }) {
  const { data, error } = useMarketRange(source, end, span);
  const [detail, setDetail] = useState<string>();
  if (!data) return error ? <Message tone="bad">{error}</Message> : <Message>Načítám data období…</Message>;

  const selected = data.days.find(({ day }) => day === detail);
  if (selected || span === 1) {
    const day = selected ?? data.days[0];
    return (
      <>
        {error && <Message tone="bad">{error}</Message>}
        {selected && <Button variant="outline" onClick={() => setDetail(undefined)}><ChevronLeft /> Zpět na období</Button>}
        <DeliveryDay day={day} source={source} />
      </>
    );
  }

  const rows = data.days.flatMap((day) => day.rows);
  if (!rows.length) return <Message>Pro toto období nejsou dostupná žádná data.</Message>;
  const spread = values(rows, "spread_eur_mwh");
  const profile = Array.from({ length: 24 }, (_, hour) => {
    const observed = values(rows.filter((row) => Number(row.delivery_utc.slice(11, 13)) === hour), "spread_eur_mwh");
    return { mean: average(observed), count: observed.length };
  });
  const first = data.days[0].day;
  return (
    <>
      {error && <Message tone="bad">{error}</Message>}
      <div className="grid grid-cols-2 gap-x-5 gap-y-3 sm:grid-cols-4">
        <MarketMetric label="Období UTC" value={`${first} – ${end}`} />
        <MarketMetric label="Hodiny se spreadem" value={`${spread.length} / ${span * 24}`} />
        <MarketMetric label="Průměrný spread (EUR/MWh)" value={num(average(spread), 2, true)} />
        <MarketMetric label="Průměrný |spread| (EUR/MWh)" value={num(average(spread.map(Math.abs)))} />
      </div>
      <Timeline days={data.days} subtitle="Hodinové hodnoty · Posuvník přibližuje všechny tři grafy současně." />
      <Panel title="Spread podle hodiny dodávky" subtitle="Průměr vypořádání − denní aukce pro každou hodinu UTC napříč obdobím. Chybějící hodnoty se do průměru nepočítají.">
        <EChart build={(p) => spreadProfileOption(p, profile)} height={220} deps={[data]} />
      </Panel>
      <DailySummary days={data.days} onOpen={(day) => {
        setDetail(day);
        document.getElementById("market-timeline")?.scrollIntoView({ block: "start" });
      }} />
    </>
  );
}

function MarketMetric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-sm font-semibold tnum">{value}</div>
    </div>
  );
}

function Timeline({ days, subtitle }: { days: MarketDay[]; subtitle: string }) {
  return (
    <div id="market-timeline" className="scroll-mt-28">
      <Panel title="Ceny, spread a objem" subtitle={subtitle}>
        <div className="flex flex-wrap gap-x-4 gap-y-1 px-2 pt-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-accent-line" />Denní aukce</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-good" />Vypořádání</span>
        </div>
        <EChart key={days.length} build={(p) => marketOption(p, days)} height={days.length > 1 ? 430 : 398} deps={[days]} preserveZoom />
      </Panel>
    </div>
  );
}

function values(rows: MarketHour[], key: typeof marketSeries[number]["key"]): number[] {
  return rows.flatMap((row) => row[key] ?? []);
}

function average(values: number[]): number | null {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

function DailySummary({ days, onOpen }: { days: MarketDay[]; onOpen: (day: string) => void }) {
  return (
    <Panel title="Denní přehled" subtitle="Ceny a spready v EUR/MWh, objem v MW. Kliknutím na datum otevřete hodinový detail.">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Dodávka (UTC)</TableHead>
            <TableHead className="text-right">Hodiny se spreadem</TableHead>
            <TableHead className="text-right">Prům. aukce</TableHead>
            <TableHead className="text-right">Prům. vypořádání</TableHead>
            <TableHead className="text-right">Prům. spread</TableHead>
            <TableHead className="text-right">Min / max spread</TableHead>
            <TableHead className="text-right">Prům. objem</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {days.toReversed().map(({ day, rows }) => {
            const spread = values(rows, "spread_eur_mwh");
            return (
              <TableRow key={day}>
                <TableCell className="font-mono tnum">
                  {rows.length ? (
                    <Button className="h-auto px-0 font-mono" variant="link" onClick={() => onOpen(day)}>{day}</Button>
                  ) : day}
                </TableCell>
                <TableCell className="text-right font-mono tnum">{spread.length} / 24</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "day_ahead_price_eur_mwh")))}</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "realised_price_eur_mwh")))}</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(spread), 2, true)}</TableCell>
                <TableCell className="text-right font-mono tnum">
                  {spread.length ? `${num(Math.min(...spread), 2, true)} / ${num(Math.max(...spread), 2, true)}` : "–"}
                </TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "day_ahead_volume_mw")), 0)}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Panel>
  );
}

function DeliveryDay({ day, source }: { day: MarketDay; source: MarketSource }) {
  if (!day.rows.length) return <Message>Pro tento den nejsou dostupná žádná data.</Message>;

  return (
    <>
      <Timeline days={[day]} subtitle={`${day.day} UTC · ${sourceLabels[source]}`} />
      <Panel title="Hodinové hodnoty" subtitle="Pomlčka označuje chybějící hodnotu.">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Dodávka (UTC)</TableHead>
              {marketSeries.map(({ key, label, unit }) => <TableHead key={key} className="text-right">{label} ({unit})</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {day.rows.map((row) => (
              <TableRow key={row.delivery_utc}>
                <TableCell className="font-mono tnum">{row.delivery_utc.slice(11, 16)}</TableCell>
                {marketSeries.map(({ key }) => <TableCell key={key} className="text-right font-mono tnum">{num(row[key])}</TableCell>)}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Panel>
    </>
  );
}
