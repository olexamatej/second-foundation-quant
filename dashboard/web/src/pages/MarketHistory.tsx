import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Message, Panel } from "@/components/common";
import { EChart } from "@/components/EChart";
import { marketOption, marketSeries } from "@/components/charts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useMarketDay, useMarketDays } from "@/lib/api";
import { num } from "@/lib/format";

export function MarketHistory() {
  const { data, error } = useMarketDays();
  const [selected, setSelected] = useState<string>();
  const days = data?.days ?? [];
  const latest = data?.live_days?.at(-1) ?? days.at(-1);
  const pinned = selected && days.includes(selected) ? selected : undefined;
  const day = pinned ?? latest;
  const index = day ? days.indexOf(day) : -1;

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Trh</h1>
          <p className="mt-1 text-sm text-muted-foreground">Hodinové výsledky aukce a vypořádání</p>
        </div>
        {day && (
          <div className="flex items-center gap-1">
            <Button variant="outline" size="icon" aria-label="Předchozí den" disabled={index <= 0} onClick={() => setSelected(days[index - 1])}>
              <ChevronLeft />
            </Button>
            <select
              aria-label="Den dodávky UTC"
              className="h-9 rounded-md border bg-card px-2 text-sm"
              value={day}
              onChange={(event) => setSelected(event.target.value)}
            >
              {days.map((date) => <option key={date} value={date}>{date} UTC</option>)}
            </select>
            <Button variant="outline" size="icon" aria-label="Další den" disabled={index === days.length - 1} onClick={() => setSelected(days[index + 1])}>
              <ChevronRight />
            </Button>
            <Button variant="outline" aria-pressed={!pinned} onClick={() => setSelected(undefined)}>
              Sledovat nejnovější den
            </Button>
          </div>
        )}
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {day ? (
        <DeliveryDay key={day} day={day} />
      ) : data ? (
        <Message>Čekám na data trhu.</Message>
      ) : !error && (
        <Message>Načítám data trhu…</Message>
      )}
    </div>
  );
}

function DeliveryDay({ day }: { day: string }) {
  const { data, error } = useMarketDay(day);
  if (!data) return error ? <Message tone="bad">{error}</Message> : <Message>Načítám den dodávky…</Message>;

  return (
    <>
      {error && <Message tone="bad">{error}</Message>}
      <Panel title="Ceny a objem" subtitle={data.source === "live" ? "Živá data · Čas dodávky v UTC" : "Archiv · Čas dodávky v UTC"}>
        <div className="flex flex-wrap gap-x-4 gap-y-1 px-2 pt-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-accent-line" />Denní aukce</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-good" />Vypořádání</span>
        </div>
        <EChart build={(p) => marketOption(p, data.rows)} height={398} deps={[data]} />
      </Panel>
      <Panel title="Hodinové hodnoty" subtitle="Pomlčka označuje chybějící hodnotu.">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Dodávka (UTC)</TableHead>
              {marketSeries.map(({ key, label, unit }) => <TableHead key={key} className="text-right">{label} ({unit})</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((row) => (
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
