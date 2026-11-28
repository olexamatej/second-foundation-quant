import { useEffect, useState } from "react";
import { RotateCw } from "lucide-react";
import { Panel } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { num } from "@/lib/format";
import { hourKey, type MarketBot } from "@/lib/market-bots";
import type { BotHour } from "@/lib/types";

type ReplayResult = {
  bot: string;
  run_id: string;
  cached?: boolean;
  days: number;
  total: number;
  hours: (BotHour & { delivery_utc: string })[];
};

type ReplayStatus = {
  start?: string;
  end: string;
  state: "running" | "done" | "failed";
  bots: string[];
  results: ReplayResult[];
  failures: Record<string, string>;
  error?: string;
};

type ReplaySettings = {
  bots: string[];
  selected: string[];
  auto: boolean;
  latest?: string;
};

async function readJson<T>(response: Response): Promise<T> {
  const payload = await response.json();
  if (!response.ok) throw new Error(payload.error || "Výpočet je nedostupný.");
  return payload as T;
}

const TEST_BOT_LABELS: Record<string, string> = {
  v3: "T3",
  v4: "T4",
};

function botLabel(bot: string): string {
  if (bot === "oracle") return "Oracle";
  return TEST_BOT_LABELS[bot] ?? bot;
}

export function LiveReplays({ end, span, onShow }: {
  end: string;
  span: number;
  onShow: (bots: MarketBot[]) => void;
}) {
  const [job, setJob] = useState<string>();
  const [status, setStatus] = useState<ReplayStatus>();
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);
  const [settings, setSettings] = useState<ReplaySettings>();
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    const abort = new AbortController();
    let first = true;
    async function refreshSettings() {
      try {
        const data = await readJson<ReplaySettings>(await fetch("api/market/replay/settings", { signal: abort.signal }));
        if (abort.signal.aborted) return;
        if (first) setSettings(data);
        if (data.latest) setJob(data.latest);
        first = false;
      } catch (error) {
        if (first && !abort.signal.aborted) setError((error as Error).message);
      }
    }
    refreshSettings();
    const timer = window.setInterval(refreshSettings, 5000);
    return () => {
      abort.abort();
      window.clearInterval(timer);
    };
  }, []);

  async function configure(auto: boolean, selected: string[]) {
    setSaving(true);
    setError(undefined);
    try {
      setSettings(await readJson<ReplaySettings>(await fetch("api/market/replay/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ auto, selected }),
      })));
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function run() {
    setPending(true);
    setError(undefined);
    try {
      const result = await readJson<{ job: string }>(await fetch("api/market/replay", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ end, days: span }),
      }));
      setStatus(undefined);
      setJob(result.job);
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setPending(false);
    }
  }

  useEffect(() => {
    if (!job) return;
    const abort = new AbortController();
    let timer: number | undefined;
    async function refresh() {
      try {
        const data = await readJson<ReplayStatus>(await fetch(`api/market/replay/${job}`, { signal: abort.signal }));
        if (abort.signal.aborted) return;
        setStatus(data);
        setError(undefined);
        if (data.state === "running") timer = window.setTimeout(refresh, 1800);
      } catch (error) {
        if (abort.signal.aborted) return;
        setError((error as Error).message);
        timer = window.setTimeout(refresh, 3500);
      }
    }
    refresh();
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, [job]);

  const running = pending || (job != null && status?.state === "running") || (job != null && !status);
  const results = [...(status?.results ?? [])].sort((a, b) => b.total - a.total);
  return (
    <Panel title="Test botů na živých datech"
      subtitle="Vybrané verze obchodují ve stejných vypořádaných dnech za zaznamenané ceny. Výsledky jsou ze simulace."
      action={<Button size="sm" onClick={run} disabled={running || saving || !settings?.selected.length}>
        <RotateCw className={running ? "animate-spin" : ""} /> Přepočítat
      </Button>}>
      {settings && (
        <fieldset className="space-y-2 px-2 py-3" disabled={saving}>
          <legend className="sr-only">Verze a automatický výpočet</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
            {settings.bots.map((bot) => {
              const checked = settings.selected.includes(bot);
              return (
                <label key={bot} className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={checked} disabled={bot === "oracle"}
                    onChange={() => configure(settings.auto, checked
                      ? settings.selected.filter((value) => value !== bot)
                      : [...settings.selected, bot])} />
                  {botLabel(bot)}
                </label>
              );
            })}
          </div>
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={settings.auto} onChange={() => configure(!settings.auto, settings.selected)} />
            Přepočítat automaticky po vypořádání každého dalšího dne
          </label>
        </fieldset>
      )}
      {running && <p role="status" className="px-2 py-2 text-sm text-muted-foreground">
        {status?.bots.length ? `Hotovo ${results.length + Object.keys(status.failures).length} / ${status.bots.length}` : "Připravuji výpočet…"}
      </p>}
      {(error || status?.error) && <p role="alert" className="px-2 py-2 text-sm text-bad">{error || status?.error}</p>}
      {status?.start && (
        <p className="px-2 py-2 text-sm text-muted-foreground">Výpočet pro {status.start} až {status.end} UTC.</p>
      )}
      {results.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Bot</TableHead>
              <TableHead>Test</TableHead>
              <TableHead className="text-right">Vypořádané dny</TableHead>
              <TableHead className="text-right">Výsledek (EUR)</TableHead>
              <TableHead><span className="sr-only">Graf</span></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {results.map((result) => (
              <TableRow key={result.run_id}>
                <TableCell className="font-medium">{result.bot === "oracle" ? "Oracle · teoretické maximum" : botLabel(result.bot)}</TableCell>
                <TableCell className="text-xs text-muted-foreground">
                  <span className="font-mono">{result.run_id}</span>
                  {result.cached && <span className="block">Uložený výsledek</span>}
                </TableCell>
                <TableCell className="text-right">{result.days}</TableCell>
                <TableCell className={`text-right font-mono ${result.total < 0 ? "text-bad" : result.total > 0 ? "text-good" : ""}`}>
                  {num(result.total, 2, true)}
                </TableCell>
                <TableCell className="text-right">
                  <Button size="sm" variant="ghost" onClick={() => onShow([{
                    id: `replay:${result.bot}`, name: `${botLabel(result.bot)} · test`,
                    hours: new Map(result.hours.map((row) => [hourKey(row.delivery_utc), row])),
                  }])}>Přidat do grafu</Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      {Object.entries(status?.failures ?? {}).map(([bot, message]) => (
        <p key={bot} className="px-2 py-1 text-sm text-bad">{bot} · {message}</p>
      ))}
    </Panel>
  );
}
