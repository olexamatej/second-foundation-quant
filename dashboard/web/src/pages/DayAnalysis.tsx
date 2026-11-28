import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { dayPnlOption } from "@/components/charts";
import { EChart } from "@/components/EChart";
import { Message } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useDayAnalysis, useMarketDays } from "@/lib/api";
import { href } from "@/lib/app-state";
import { num } from "@/lib/format";
import type { AnalysisHour, LiveDayAnalysis, SpreadComponent } from "@/lib/types";
import { pnlClass } from "./MarketBots";

const components: Record<SpreadComponent, string> = {
  wind: "Vítr", solar: "Solár", load: "Spotřeba", thermal: "Termika", residual: "Nevysvětlená část",
};

const hour = (row: AnalysisHour) => row.delivery_utc.slice(11, 16);
const sum = (rows: AnalysisHour[]) => rows.reduce((total, row) => total + (row.pnl_eur ?? 0), 0);
const eur = (value: number | null) => num(value, 2, true);

function position(energy: number | null) {
  if (energy == null) return "–";
  if (energy === 0) return "Nulová";
  return energy > 0 ? "Nákup" : "Prodej";
}

function spreadBreakdown(row: AnalysisHour) {
  return (Object.keys(components) as SpreadComponent[]).flatMap((key) => {
    const value = row.spread_components_eur_mwh?.[key];
    if (value == null) return [];
    const pnl = row.net_energy_mwh == null ? null : row.net_energy_mwh * value;
    return [{ key, label: components[key], value, pnl }];
  }).sort((a, b) => Math.abs(b.value) - Math.abs(a.value));
}

export function DayAnalysisPage({ day }: { day?: string }) {
  const { data: dates } = useMarketDays();
  const { data, error } = useDayAnalysis(day);
  const liveDays = dates?.live_days ?? [];
  const index = liveDays.indexOf(data?.day ?? day ?? "");
  const previous = liveDays[index - 1];
  const next = index >= 0 ? liveDays[index + 1] : undefined;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Analýza dne</h1>
          <p className="mt-1 text-sm text-muted-foreground">Živé výsledky týmu podle hodiny dodávky v UTC</p>
        </div>
        <div className="flex items-center gap-1">
          <DayArrow day={previous} direction="previous" />
          <select className="h-9 max-w-full rounded-md border bg-card px-2 text-sm" aria-label="Den dodávky UTC"
            value={day && liveDays.includes(day) ? day : ""}
            onChange={(event) => { window.location.hash = href.day(event.target.value || undefined); }}>
            <option value="">Nejnovější s vypořádáním{!day && data ? ` · ${data.day}` : ""}</option>
            {liveDays.toReversed().map((date) => <option key={date} value={date}>{date}</option>)}
          </select>
          <DayArrow day={next} direction="next" />
        </div>
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {data ? <DayReport key={data.day} data={data} /> : !error && <Message>Načítám analýzu…</Message>}
      {dates && (
        <details className="border-y py-3 text-sm">
          <summary className="cursor-pointer font-medium">Pokrytí dat</summary>
          <dl className="mt-3 grid gap-4 text-muted-foreground sm:grid-cols-2">
            <div>
              <dt className="font-medium text-foreground">Archiv bez týmů</dt>
              <dd>{dateCoverage(dates.archive_days)} · hodinové ceny a forecasty, detailní feedy v archivu</dd>
            </div>
            <div>
              <dt className="font-medium text-foreground">Živý index</dt>
              <dd>{dateCoverage(liveDays)} · briefy, hodinové ceny, fundamenty a výsledky týmu</dd>
              <dd className="mt-1">Detailní revize forecastů, aukční křivky a jednotlivé příkazy jsou v samostatných feedech API.</dd>
            </div>
          </dl>
        </details>
      )}
    </div>
  );
}

function dateCoverage(days: string[]) {
  return days.length ? `${days[0]} až ${days.at(-1)} (${days.length} dní)` : "Bez dat";
}

function DayArrow({ day, direction }: { day?: string; direction: "previous" | "next" }) {
  const label = direction === "previous" ? "Předchozí datum" : "Další datum";
  const Icon = direction === "previous" ? ChevronLeft : ChevronRight;
  return day ? (
    <Button asChild variant="outline" size="icon" aria-label={label}><a href={href.day(day)}><Icon /></a></Button>
  ) : (
    <Button variant="outline" size="icon" aria-label={label} disabled><Icon /></Button>
  );
}

function DayReport({ data }: { data: LiveDayAnalysis }) {
  const [selectedHour, setSelectedHour] = useState<string>();
  const results = data.rows.filter((row): row is AnalysisHour & { pnl_eur: number } => row.pnl_eur != null);
  const gains = results.filter((row) => row.pnl_eur > 0).sort((a, b) => b.pnl_eur - a.pnl_eur);
  const losses = results.filter((row) => row.pnl_eur < 0).sort((a, b) => a.pnl_eur - b.pnl_eur);
  const buy = results.filter((row) => (row.net_energy_mwh ?? 0) > 0);
  const sell = results.filter((row) => (row.net_energy_mwh ?? 0) < 0);
  const strongest = (gains[0]?.pnl_eur ?? 0) >= Math.abs(losses[0]?.pnl_eur ?? 0) ? gains[0] : losses[0];
  const selected = data.rows.find((row) => row.delivery_utc === selectedHour) ?? strongest ?? results[0] ?? data.rows[0];
  const released = data.rows.filter((row) => row.realised_available).length;
  const priced = data.rows.filter((row) => row.day_ahead_price_eur_mwh != null).length;
  const flat = results.filter((row) => row.net_energy_mwh === 0).length;
  const mismatches = results.filter((row) => {
    if (row.pnl_from_spread_eur == null) return false;
    return Math.abs(row.pnl_eur - row.pnl_from_spread_eur) >= 1;
  }).length;
  const limits = data.order_constraints;
  const oracleRun = data.oracle_eval_run_id;

  return (
    <div className="space-y-6">
      <section className="border-y py-4" aria-label="Souhrn dne">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold tracking-tight">{data.day} UTC</h2>
          <div className="text-xs text-muted-foreground">
            {data.strategy ? `Nasazený bot ${data.strategy}` : "Verze bota nepotvrzena"} · {data.complete ? "Uzavřený den" : "Průběžná data"}
          </div>
        </div>
        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm md:grid-cols-4">
          <DayMetric label="Zveřejněné PnL" value={results.length ? `${eur(sum(results))} EUR` : "–"}
            className={pnlClass(results.length ? sum(results) : null)} />
          <DayMetric label="Ziskové a ztrátové hodiny" value={results.length ? `${gains.length} / ${losses.length}` : "–"} />
          <DayMetric label="Hodiny s cenou aukce / vypořádané" value={`${priced} / ${released}`} />
          <DayMetric label="Hodiny s týmovým PnL" value={`${results.length} / 24`} />
        </dl>
        <p className="mt-3 text-xs text-muted-foreground">
          Aktualizace indexu {data.first_seen_utc.replace("T", " ").slice(0, 19)} UTC
          {limits && ` · Limity nákup / prodej ${num(limits.max_buy_mw_per_product, 0)} / ${num(limits.max_sell_mw_per_product, 0)} MW`}
        </p>
      </section>

      <section className="space-y-3" aria-label="Hodinové PnL">
        <h2 className="text-sm font-semibold">Hodinové PnL (EUR)</h2>
        {(results.length > 0 || oracleRun) && <EChart build={(palette) => dayPnlOption(palette, data.rows)} height={210} deps={[data]} />}
        {oracleRun ? (
          <p className="text-xs text-muted-foreground">
            Oracle eval zná vypořádací cenu a používá zaznamenanou cenu aukce bez vlastního dopadu na trh.
            {" "}<span className="font-mono">{oracleRun}</span>
          </p>
        ) : <p className="text-xs text-muted-foreground">Pro tuto verzi dne zatím není uložený Oracle eval.</p>}
        {results.length ? (<>
          <div className="flex flex-wrap gap-x-5 gap-y-1 border-b pb-2 text-xs">
            {([["Nákupní hodiny", buy], ["Prodejní hodiny", sell]] as const).map(([label, rows]) => (
              <p key={label} className="text-muted-foreground">
                {label} · {rows.length} · <span className={pnlClass(sum(rows))}>{eur(sum(rows))} EUR</span>
              </p>
            ))}
          </div>
          <div className="grid gap-5 sm:grid-cols-2">
            <HourList title="Největší zisky" rows={gains} selected={selected} onSelect={setSelectedHour} />
            <HourList title="Největší ztráty" rows={losses} selected={selected} onSelect={setSelectedHour} />
          </div>
          {(flat > 0 || mismatches > 0 || released > results.length) && (
            <ul className="space-y-1 border-l-2 border-border pl-3 text-xs text-muted-foreground">
              {flat > 0 && <li>Hodiny s nulovou čistou pozicí ve zveřejněných výsledcích · {flat}</li>}
              {released > results.length && <li>Vypořádané hodiny bez zveřejněného PnL týmu · {released - results.length}</li>}
              {mismatches > 0 && <li>Hodiny, kdy se zveřejněné PnL liší od součinu pozice a spreadu o 1 EUR či víc · {mismatches}</li>}
            </ul>
          )}
        </>) : (
          <Message>{released ? "Trh má vypořádané hodiny. Týmové PnL zatím chybí." : "Čekáme na vypořádání tohoto dne."}</Message>
        )}
      </section>
      {selected && <HourDetail row={selected} />}
      {!!data.rows.length && (
        <section className="space-y-2">
          <h2 className="text-sm font-semibold">Všechny hodiny</h2>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>UTC</TableHead>
                <TableHead className="text-right">Aukce (EUR/MWh)</TableHead>
                <TableHead className="text-right">Vypořádání (EUR/MWh)</TableHead>
                <TableHead className="text-right">Spread (EUR/MWh)</TableHead>
                <TableHead className="text-right">Pozice (MWh)</TableHead>
                <TableHead className="text-right">PnL týmu (EUR)</TableHead>
                <TableHead className="text-right">Oracle eval (EUR)</TableHead>
                <TableHead className="text-right">Oracle − tým (EUR)</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.rows.map((row) => (
                <TableRow key={row.delivery_utc} data-state={row === selected ? "selected" : undefined}>
                  <TableCell>
                    <button type="button" className="font-mono tnum hover:underline" aria-pressed={row === selected}
                      onClick={() => {
                        setSelectedHour(row.delivery_utc);
                        document.getElementById("analysis-hour")?.scrollIntoView({ block: "start" });
                      }}>{hour(row)}</button>
                  </TableCell>
                  <TableCell className="text-right tnum">{num(row.day_ahead_price_eur_mwh)}</TableCell>
                  <TableCell className="text-right tnum">{num(row.realised_price_eur_mwh)}</TableCell>
                  <TableCell className="text-right tnum">{num(row.spread_eur_mwh, 2, true)}</TableCell>
                  <TableCell className="text-right tnum">{num(row.net_energy_mwh, 2, true)}</TableCell>
                  <TableCell className={`text-right tnum ${pnlClass(row.pnl_eur)}`}>{eur(row.pnl_eur)}</TableCell>
                  <TableCell className="text-right tnum">{eur(row.oracle_eval?.pnl_eur ?? null)}</TableCell>
                  <TableCell className="text-right tnum">{eur(row.oracle_eval_gap_eur)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>
      )}
    </div>
  );
}

function DayMetric({ label, value, className }: { label: string; value: string; className?: string }) {
  return (
    <div>
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className={`mt-1 text-lg font-semibold tracking-tight tnum ${className ?? ""}`}>{value}</dd>
    </div>
  );
}

function HourList({ title, rows, selected, onSelect }: {
  title: string; rows: AnalysisHour[]; selected: AnalysisHour | undefined; onSelect: (timestamp: string) => void;
}) {
  return (
    <div>
      <h3 className="text-sm font-medium">{title}</h3>
      {rows.length ? (
        <ul className="mt-1 divide-y border-y">
          {rows.slice(0, 3).map((row) => {
            const driver = spreadBreakdown(row).find(({ pnl }) => (pnl ?? 0) * (row.pnl_eur ?? 0) > 0);
            return (
              <li key={row.delivery_utc}>
                <button type="button" onClick={() => onSelect(row.delivery_utc)} aria-pressed={row === selected}
                  className="flex w-full items-center gap-3 px-2 py-2 text-left text-sm transition-colors hover:bg-muted/70 aria-pressed:bg-muted">
                  <span className="font-mono tnum">{hour(row)}</span>
                  <span className="text-xs text-muted-foreground">
                    {position(row.net_energy_mwh)}{driver && ` · ${driver.label}`}
                  </span>
                  <span className={`ml-auto shrink-0 tnum ${pnlClass(row.pnl_eur)}`}>{eur(row.pnl_eur)} EUR</span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : (
        <p className="mt-2 text-xs text-muted-foreground">Žádné zveřejněné hodiny.</p>
      )}
    </div>
  );
}

function HourDetail({ row }: { row: AnalysisHour }) {
  const breakdown = spreadBreakdown(row);
  const physical = breakdown.filter(({ key }) => key !== "residual").reduce((total, entry) => total + entry.value, 0);
  const residualReversal = row.spread_eur_mwh != null && physical * row.spread_eur_mwh < 0;
  const energy = row.net_energy_mwh;
  const spread = row.spread_eur_mwh;

  return (
    <section id="analysis-hour" className="scroll-mt-28 space-y-3 border-y py-4" aria-label="Detail vybrané hodiny">
      <h2 className="text-sm font-semibold">Co se stalo v {hour(row)} UTC</h2>
      {energy != null && spread != null ? (
        <p className="text-sm">
          {position(energy)} · <span className="tnum">{num(energy, 2, true)} MWh</span> ×
          <span className="tnum"> {num(spread, 2, true)} EUR/MWh</span> =
          <span className={`font-medium tnum ${pnlClass(row.pnl_from_spread_eur)}`}> {eur(row.pnl_from_spread_eur)} EUR</span>
          {row.pnl_eur != null && <> · Zveřejněné PnL <span className={`font-medium tnum ${pnlClass(row.pnl_eur)}`}>{eur(row.pnl_eur)} EUR</span></>}
        </p>
      ) : (
        <p className="text-sm text-muted-foreground">{spread == null ? "Spread této hodiny zatím není dostupný." : "Čistá pozice týmu v této hodině chybí."}</p>
      )}
      {row.oracle_eval && (
        <p className="text-sm">
          Oracle eval · {position(row.oracle_eval.net_energy_mwh)} · {num(row.oracle_eval.net_energy_mwh, 2, true)} MWh · {eur(row.oracle_eval.pnl_eur)} EUR
          {row.oracle_eval_gap_eur != null && <> · Oracle − tým {eur(row.oracle_eval_gap_eur)} EUR</>}
        </p>
      )}
      {breakdown.length ? (
        <>
          {residualReversal && <p className="text-sm text-warn">Skutečný spread má opačné znaménko než odhad z fundamentů.</p>}
          <Table>
            <TableHeader><TableRow>
              <TableHead>Složka rozkladu</TableHead>
              <TableHead className="text-right">Spread (EUR/MWh)</TableHead>
              <TableHead className="text-right">Příspěvek při naší pozici (EUR)</TableHead>
            </TableRow></TableHeader>
            <TableBody>
              {breakdown.map(({ key, label, value, pnl }) => (
                <TableRow key={key}>
                  <TableCell>{label}</TableCell>
                  <TableCell className="text-right tnum">{num(value, 2, true)}</TableCell>
                  <TableCell className={`text-right tnum ${pnlClass(pnl)}`}>{eur(pnl)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="text-xs text-muted-foreground">
            Odhad používá odchylky skutečnosti od výhledu při uzávěrce. Nevysvětlená část může obsahovat vliv týmů i chybu modelu.
          </p>
        </>
      ) : spread != null && <p className="text-xs text-muted-foreground">K rozkladu chybí výhled nebo skutečné fundamenty.</p>}
    </section>
  );
}
