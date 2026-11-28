import { useEffect, useRef, useState } from "react";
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
  paired_live?: { days: string[]; live_eur: number; replay_eur: number } | null;
  hours: (BotHour & { delivery_utc: string })[];
};

type RunnerMode = "auto" | "remote" | "local";

type ReplayStatus = {
  job: string;
  end: string;
  scored_days?: string[];
  state: "running" | "done" | "failed";
  bots: string[];
  results: ReplayResult[];
  failures: Record<string, string>;
  error?: string;
  remote?: boolean;
};

type ReplaySettings = {
  bots: string[];
  selected: string[];
  auto: boolean;
  runner?: RunnerMode;
  remote_configured?: boolean;
  remote_online?: boolean;
  remote_cpus?: number;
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
  if (bot === "active") return "Aktivní · strategy.py";
  return TEST_BOT_LABELS[bot] ?? bot;
}

export function LiveReplays({ end, span, onShow }: {
  end: string;
  span: number;
  onShow: (bots: MarketBot[]) => void;
}) {
  const [status, setStatus] = useState<ReplayStatus>();
  const [pinnedJob, setPinnedJob] = useState<string>();
  const [error, setError] = useState<string>();
  const [pending, setPending] = useState(false);
  const [settings, setSettings] = useState<ReplaySettings>();
  const [saving, setSaving] = useState(false);
  const [sort, setSort] = useState<"newest" | "pnl">("newest");
  const manual = useRef<AbortController>(null);
  const windowUrl = `api/market/replay/window_${end}_${span}`;

  useEffect(() => {
    const abort = new AbortController();
    let first = true;
    async function loadSettings() {
      try {
        const data = await readJson<ReplaySettings>(await fetch("api/market/replay/settings", { signal: abort.signal }));
        if (abort.signal.aborted) return;
        setSettings((prev) => first || !prev ? data : {
          ...prev,
          remote_configured: data.remote_configured,
          remote_online: data.remote_online,
          remote_cpus: data.remote_cpus,
        });
        first = false;
      } catch (error) {
        if (first && !abort.signal.aborted) setError((error as Error).message);
      }
    }
    loadSettings();
    const timer = window.setInterval(loadSettings, 5000);
    return () => {
      abort.abort();
      window.clearInterval(timer);
      manual.current?.abort();
    };
  }, []);

  async function readWindow(signal?: AbortSignal) {
    const response = await fetch(windowUrl, { signal });
    return response.status === 404 ? undefined : await readJson<ReplayStatus>(response);
  }

  async function configure(auto: boolean, selected: string[], runner: RunnerMode = settings?.runner ?? "auto") {
    setSaving(true);
    setError(undefined);
    try {
      setSettings(await readJson<ReplaySettings>(await fetch("api/market/replay/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ auto, selected, runner }),
      })));
    } catch (error) {
      setError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function run() {
    const abort = new AbortController();
    manual.current = abort;
    setPending(true);
    setError(undefined);
    try {
      while (!abort.signal.aborted) {
        const result = await readJson<{ job: string }>(await fetch("api/market/replay", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ end, days: span, runner: settings?.runner ?? "auto" }),
          signal: abort.signal,
        }));
        const scoped = await readWindow(abort.signal);
        if (scoped?.job === result.job) {
          setPinnedJob(result.job);
          setStatus(scoped);
          return;
        }
        // A different window is still running. Keep its result out of this view.
        await new Promise((resolve) => window.setTimeout(resolve, 2500));
      }
    } catch (error) {
      if (!abort.signal.aborted) setError((error as Error).message);
    } finally {
      if (!abort.signal.aborted) setPending(false);
    }
  }

  useEffect(() => {
    const abort = new AbortController();
    let timer: number | undefined;
    async function refresh() {
      try {
        const response = await fetch(windowUrl, { signal: abort.signal });
        let data = response.status === 404 ? undefined : await readJson<ReplayStatus>(response);
        if (data) {
          if (!abort.signal.aborted) {
            if (pinnedJob && data.job !== pinnedJob && status?.state !== "running") setPinnedJob(undefined);
            setStatus(data);
          }
        } else if (pinnedJob) {
          // Keep showing the user's running/recent job if live auto-advance moved to a brand-new day.
          const pinnedResp = await fetch(`api/market/replay/${pinnedJob}`, { signal: abort.signal });
          data = pinnedResp.status === 404 ? undefined : await readJson<ReplayStatus>(pinnedResp);
          if (!abort.signal.aborted) setStatus(data);
        } else if (!abort.signal.aborted) {
          setStatus(undefined);
        }
      } catch (error) {
        if (!abort.signal.aborted) setError((error as Error).message);
      } finally {
        if (!abort.signal.aborted) timer = window.setTimeout(refresh, 2500);
      }
    }
    refresh();
    return () => {
      abort.abort();
      window.clearTimeout(timer);
    };
  }, [windowUrl, pinnedJob]);

  const running = pending || status?.state === "running";
  const results = [...(status?.results ?? [])].sort((a, b) =>
    sort === "pnl" ? b.total - a.total : b.run_id.slice(0, 16).localeCompare(a.run_id.slice(0, 16)));
  const scored = status?.scored_days ?? [...new Set(results[0]?.hours.map((h) => h.delivery_utc.slice(0, 10)))];
  const replayEnd = scored.at(-1) ?? status?.end ?? end;
  const runner: RunnerMode = settings?.runner ?? "auto";
  const remoteOnline = Boolean(settings?.remote_online);
  const remoteCpus = settings?.remote_cpus ?? 0;
  return (
    <Panel title="Test botů na živých datech"
      subtitle="Simulace používá zaznamenané vstupy a ceny; samostatné živé feedy nejsou součástí replaye."
      action={<div className="flex flex-wrap items-center gap-2">
        {settings && (
          <label className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
            <span className="sr-only">Kde spustit výpočet</span>
            <select
              aria-label="Kde spustit výpočet"
              value={runner}
              disabled={saving || running}
              onChange={(event) => configure(settings.auto, settings.selected, event.target.value as RunnerMode)}
              className="h-8 rounded-md border bg-background px-2 text-xs text-foreground focus:outline-none focus:ring-1 focus:ring-ring"
            >
              <option value="auto">
                {remoteOnline ? `Automaticky (MetaCentrum · ${remoteCpus} CPU)` : "Automaticky (VM · worker offline)"}
              </option>
              <option value="remote">
                {remoteOnline ? `Vzdálený worker (MetaCentrum · ${remoteCpus} CPU)` : "Vzdálený worker (MetaCentrum · offline)"}
              </option>
              <option value="local">Lokálně na VM (8 CPU)</option>
            </select>
          </label>
        )}
        <Button size="sm" onClick={run} disabled={running || saving || !settings?.selected.length}>
          <RotateCw className={running ? "animate-spin" : ""} /> Přepočítat
        </Button>
      </div>}>
      {settings && (
        <fieldset className="space-y-2 px-2 py-3" disabled={saving}>
          <legend className="sr-only">Verze a automatický výpočet</legend>
          <p className="text-xs text-muted-foreground">Výběr botů a workeru platí pro ruční přepočet.</p>
          <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm">
            {settings.bots.map((bot) => {
              const checked = settings.selected.includes(bot);
              return (
                <label key={bot} className="inline-flex items-center gap-1.5">
                  <input type="checkbox" checked={checked} disabled={bot === "oracle"}
                    onChange={() => configure(settings.auto, checked
                      ? settings.selected.filter((value) => value !== bot)
                      : [...settings.selected, bot], runner)} />
                  {botLabel(bot)}
                </label>
              );
            })}
          </div>
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={settings.auto} onChange={() => configure(!settings.auto, settings.selected, runner)} />
            Po vypořádání automaticky otestovat všechny boty na VM
          </label>
        </fieldset>
      )}
      {running && <p role="status" className="px-2 py-2 text-sm text-muted-foreground">
        {status?.remote ? "Běží na vzdáleném workeru (MetaCentrum) · " : ""}
        {status?.bots.length ? `Hotovo ${results.length + Object.keys(status.failures).length} / ${status.bots.length}` : "Připravuji výpočet…"}
      </p>}
      {!running && !status && (
        <p className="px-2 py-2 text-sm text-muted-foreground">Pro vybrané období zatím není uložený výsledek.</p>
      )}
      {(error || status?.error) && <p role="alert" className="px-2 py-2 text-sm text-bad">{error || status?.error}</p>}
      {scored.length > 0 && (
        <p className="px-2 py-2 text-sm text-muted-foreground">
          Vyhodnocené dny UTC · {scored.length === 1 ? scored[0] : `${scored[0]} až ${replayEnd}`}
        </p>
      )}
      {results.length > 0 && (
        <label className="inline-flex items-center gap-2 px-2 py-2 text-sm">
          Řazení
          <select className="h-8 rounded-md border bg-background px-2" value={sort}
            onChange={(event) => setSort(event.target.value === "pnl" ? "pnl" : "newest")}>
            <option value="newest">Od nejnovějšího</option>
            <option value="pnl">Od nejvyššího PnL</option>
          </select>
        </label>
      )}
      {results.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Bot</TableHead>
              <TableHead>Test</TableHead>
              <TableHead className="text-right">Vypořádané dny</TableHead>
              <TableHead className="text-right">Simulace (EUR)</TableHead>
              <TableHead className="text-right">Skutečně (EUR)</TableHead>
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
                  {result.paired_live ? (
                    <>
                      <div className="font-mono">{num(result.paired_live.live_eur, 2, true)}</div>
                      <div className="text-xs text-muted-foreground" title={result.paired_live.days.join(", ")}>
                        Simulace za stejné dny · {num(result.paired_live.replay_eur, 2, true)} · {result.paired_live.days.length}/{result.days} dní
                      </div>
                    </>
                  ) : <span className="text-muted-foreground" title="Bez potvrzeného nasazení v těchto kolech">–</span>}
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
