import { useState, type ChangeEvent } from "react";
import { Upload } from "lucide-react";
import { num } from "@/lib/format";
import { TEAM_BOT_ID, parseMarketBot, type MarketBot } from "@/lib/market-bots";
import type { MarketDay, MarketSource } from "@/lib/types";
import { Button } from "@/components/ui/button";

const IMPORT_LIMIT = 2 * 1024 * 1024;

export function MarketBots({ source, imports, checked, onToggle, onImport }: {
  source: MarketSource;
  imports: MarketBot[];
  checked: Set<string>;
  onToggle: (id: string) => void;
  onImport: (bots: MarketBot[]) => void;
}) {
  const [errors, setErrors] = useState<string[]>([]);
  const options = source === "live"
    ? [{ id: TEAM_BOT_ID, name: "Náš tým · živě" }, ...imports]
    : imports;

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
        <h2 id="market-bots" className="mr-1 text-sm font-semibold">Boti</h2>
        {options.map((bot) => (
          <label key={bot.id} className="flex cursor-pointer items-center gap-1.5 text-sm">
            <input type="checkbox" checked={checked.has(bot.id)} onChange={() => onToggle(bot.id)} />
            {bot.name}
            {bot.id !== TEAM_BOT_ID && <span className="text-xs text-muted-foreground">(import)</span>}
          </label>
        ))}
        <Button size="sm" variant="outline" asChild>
          <label className="cursor-pointer focus-within:ring-2 focus-within:ring-ring">
            <Upload /> Přidat výsledky JSON
            <input aria-label="Přidat výsledky botů ve formátu JSON" className="sr-only" type="file"
              accept=".json,application/json" multiple onChange={loadFiles} />
          </label>
        </Button>
      </div>
      {errors.map((error, index) => <p key={index} role="alert" className="text-xs text-bad">{error}</p>)}
    </section>
  );
}

export function BotPeriodSummary({ bots, days }: { bots: MarketBot[]; days: MarketDay[] }) {
  const dates = new Set(days.map(({ day }) => day));
  return (
    <dl className="divide-y border-b">
      {bots.map((bot) => {
        const pnl = [...bot.hours].flatMap(([hour, result]) => dates.has(hour.slice(0, 10)) ? [result.pnl_eur] : []);
        const total = pnl.length ? pnl.reduce((sum, value) => sum + value, 0) : null;
        const wins = pnl.filter((value) => value > 0).length;
        const losses = pnl.filter((value) => value < 0).length;
        return (
          <div key={bot.id} className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-2 text-sm">
            <dt className="font-medium">{bot.name}</dt>
            <dd className={pnlClass(total)}>{total == null ? "Bez zveřejněného PnL v tomto období" : `${num(total, 2, true)} EUR`}</dd>
            {total != null && <dd className="text-xs text-muted-foreground">{wins} ziskových · {losses} ztrátových · {pnl.length} hodin s PnL</dd>}
          </div>
        );
      })}
    </dl>
  );
}

export function pnlClass(value: number | null): string {
  if (value == null || value === 0) return "text-muted-foreground";
  return value > 0 ? "text-good" : "text-bad";
}
