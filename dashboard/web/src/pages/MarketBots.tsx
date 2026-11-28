import { useState, type ChangeEvent } from "react";
import { Upload } from "lucide-react";
import { Panel } from "@/components/common";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { num } from "@/lib/format";
import { ORACLE_BOT_ID, ORACLE_BOT_NAME, TEAM_BOT_ID, parseMarketBot, type MarketBot } from "@/lib/market-bots";
import type { MarketDay, MarketSource, OracleWindowSummary } from "@/lib/types";
import { Button } from "@/components/ui/button";

const IMPORT_LIMIT = 2 * 1024 * 1024;

const COMPONENT_LABELS: Record<string, string> = {
  wind: "Vítr (imbalance)",
  solar: "Solár (imbalance)",
  load: "Spotřeba / Load",
  thermal: "Tepelné zdroje / odstávky",
  residual: "Reziduál / volatilita & tok",
};

export function MarketBots({ source, deployed, evaluated, imports, checked, onToggle, onImport }: {
  source: MarketSource;
  deployed: Pick<MarketBot, "id" | "name">[];
  evaluated: Pick<MarketBot, "id" | "name">[];
  imports: MarketBot[];
  checked: Set<string>;
  onToggle: (id: string) => void;
  onImport: (bots: MarketBot[]) => void;
}) {
  const [errors, setErrors] = useState<string[]>([]);
  const team = source === "live" ? [{ id: TEAM_BOT_ID, name: "Náš tým · živě" }] : [];
  const options = [...deployed, ...team, ...evaluated, ...imports, { id: ORACLE_BOT_ID, name: ORACLE_BOT_NAME }];

  async function loadFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files ?? []);
    event.target.value = "";
    const bots = [];
    const errors = [];
    for (const file of files) {
      try {
        if (file.size > IMPORT_LIMIT) throw new Error("Limit je 2 MB na soubor.");
        bots.push(parseMarketBot(await file.text()));
      } catch (error) {
        errors.push(`${file.name}: ${error instanceof SyntaxError ? "Neplatný JSON." : (error as Error).message}`);
      }
    }
    onImport(bots);
    setErrors(errors);
  }

  return (
    <section aria-labelledby="market-bots" className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <h2 id="market-bots" className="mr-1 text-sm font-semibold">Výsledky botů</h2>
        {options.map((bot) => (
          <label key={bot.id} className="flex cursor-pointer items-center gap-1.5 text-sm">
            <input type="checkbox" checked={checked.has(bot.id)} onChange={() => onToggle(bot.id)} />
            {bot.name}
            {bot.id.startsWith("file:") && <span className="text-xs text-muted-foreground">(import)</span>}
          </label>
        ))}
        <Button size="sm" variant="outline" asChild>
          <label className="cursor-pointer focus-within:ring-2 focus-within:ring-ring">
            <Upload /> Přidat výsledky testu
            <input aria-label="Přidat výsledky botů ve formátu JSON" className="sr-only" type="file"
              accept=".json,application/json" multiple onChange={loadFiles} />
          </label>
        </Button>
      </div>
      {deployed.length > 0 && (
        <p className="text-xs text-muted-foreground">Tlačítko Dny nasazení otevře skutečné výsledky jednotlivých verzí.</p>
      )}
      {checked.has(ORACLE_BOT_ID) && (
        <p className="text-xs text-muted-foreground">Oracle odhaduje možný zisk, kdyby bot znal konečné ceny předem.</p>
      )}
      {errors.map((error, index) => <p key={index} role="alert" className="text-xs text-bad">{error}</p>)}
    </section>
  );
}

export function BotPeriodSummary({ bots, days }: { bots: MarketBot[]; days: MarketDay[] }) {
  const dates = new Set(days.map(({ day }) => day));
  const oracle = bots.find((b) => b.id === ORACLE_BOT_ID);
  return (
    <dl className="divide-y border-b">
      {bots.map((bot) => {
        const points = [...bot.hours].filter(([hour]) => dates.has(hour.slice(0, 10)));
        const pnl = points.map(([, result]) => result.pnl_eur);
        const total = pnl.length ? pnl.reduce((sum, value) => sum + value, 0) : null;
        const wins = pnl.filter((value) => value > 0).length;
        const losses = pnl.filter((value) => value < 0).length;
        const isDeployment = bot.id.startsWith("deployed:");
        const deployedDates = isDeployment ? new Set(points.map(([hour]) => hour.slice(0, 10))) : dates;
        const cap = oracle && bot.id !== ORACLE_BOT_ID && !bot.id.startsWith("file:")
          ? [...oracle.hours].reduce((sum, [hour, res]) => deployedDates.has(hour.slice(0, 10)) ? sum + res.pnl_eur : sum, 0)
          : 0;
        return (
          <div key={bot.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2 text-sm">
            <dt className="font-medium">{bot.name}</dt>
            <dd className={pnlClass(total)}>
              {total == null ? "Za toto období chybí výsledky" :
                total === 0 ? "Výsledek 0 EUR" :
                `${total > 0 ? "Zisk" : "Ztráta"} ${num(Math.abs(total))} EUR`}
            </dd>
            {total != null && cap > 0 && (
              <dd className="text-xs font-medium text-muted-foreground">
                {num(100 * total / cap, 1)} % stropu Oracle{isDeployment ? " za dny nasazení" : ""}
              </dd>
            )}
            {total != null && <dd className="text-xs text-muted-foreground">{wins} ziskových · {losses} ztrátových · {pnl.length} hodin s výsledkem</dd>}
          </div>
        );
      })}
    </dl>
  );
}

export function OracleBreakdownPanel({ summary }: { summary?: OracleWindowSummary }) {
  if (!summary || !summary.settled_hours || !summary.oracle_pnl_eur) return null;
  const caps = summary.cap_mw_values?.length ? summary.cap_mw_values.map((v) => `${v} MW`).join(", ") : "—";
  const hasTeam = summary.team_pnl_eur != null;

  return (
    <Panel
      title="Oracle · odhad možného zisku"
      subtitle={`Limit ${caps} · ${summary.settled_hours} vypořádaných hodin · strop bez dopadu ${num(summary.frictionless_pnl_eur, 0)} EUR (daň z dopadu ${num(summary.impact_tax_eur, 0)} EUR)`}
    >
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {!!summary.components?.length && (
          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Kde leží peníze (fundamentální složky)
            </h3>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Složka</TableHead>
                  <TableHead className="text-right">Podíl na Oracle</TableHead>
                  <TableHead className="text-right">Příspěvek (EUR)</TableHead>
                  <TableHead className="text-right">Samostatný strop</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {summary.components.map((row) => (
                  <TableRow key={row.component}>
                    <TableCell className="font-medium">{COMPONENT_LABELS[row.component] ?? row.component}</TableCell>
                    <TableCell className="text-right tabular-nums">{num(row.share_pct, 1)}%</TableCell>
                    <TableCell className={`text-right tabular-nums ${pnlClass(row.contribution_eur)}`}>
                      {num(row.contribution_eur, 0, true)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{num(row.standalone_eur, 0, true)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
        {!!summary.vol_regimes?.length && (
          <div>
            <h3 className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Volatilita (kvartily |spread|)
            </h3>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Režim</TableHead>
                  <TableHead className="text-right">Ø |spread|</TableHead>
                  <TableHead className="text-right">Oracle (EUR)</TableHead>
                  {hasTeam && <TableHead className="text-right">Náš tým</TableHead>}
                  {hasTeam && <TableHead className="text-right">Capture</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {summary.vol_regimes.map((row) => (
                  <TableRow key={row.regime}>
                    <TableCell className="font-medium">{row.regime}</TableCell>
                    <TableCell className="text-right tabular-nums">{num(row.avg_abs_spread, 1)}</TableCell>
                    <TableCell className="text-right tabular-nums">{num(row.oracle_pnl_eur, 0)}</TableCell>
                    {hasTeam && (
                      <TableCell className={`text-right tabular-nums ${pnlClass(row.team_pnl_eur)}`}>
                        {num(row.team_pnl_eur, 0, true)}
                      </TableCell>
                    )}
                    {hasTeam && (
                      <TableCell className="text-right tabular-nums">
                        {row.capture_pct != null ? `${num(row.capture_pct, 1)}%` : "—"}
                      </TableCell>
                    )}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </div>
    </Panel>
  );
}

export function pnlClass(value: number | null): string {
  if (value == null || value === 0) return "text-muted-foreground";
  return value > 0 ? "text-good" : "text-bad";
}
