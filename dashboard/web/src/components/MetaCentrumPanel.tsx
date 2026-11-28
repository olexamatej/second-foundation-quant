import { useMemo, useState } from "react";
import { Cpu, Play, RefreshCw, Square, Terminal, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Pill, VerdictPill } from "@/components/common";
import { cancelEvalJob, fetchEvalJobDetail, submitEvalJob, useEvalHubStatus } from "@/lib/api";
import { href } from "@/lib/app-state";
import { absTime, num, relTime } from "@/lib/format";
import { verdict } from "@/lib/metrics";
import type { EvalDatasetId, EvalJobRecord, RunRow } from "@/lib/types";

const PROBLEM_LABELS: Record<string, string> = {
  market_historical: "Historical archive",
  market_full: "Historical + Live",
  live_market: "Live replay",
  wind_tail_archive: "Wind tail archive",
  auction_sim: "Ukázková aukce",
};

export function problemLabel(problem: string): string {
  return PROBLEM_LABELS[problem] ?? problem;
}

export function MetaCentrumPanel({ runs }: { runs: RunRow[] }) {
  const { data: hub, error: hubError } = useEvalHubStatus(30);
  const [dataset, setDataset] = useState<EvalDatasetId>("full");
  const [strategy, setStrategy] = useState("sf_harness.strategies.live_bots:v2rs");
  const [customStrategy, setCustomStrategy] = useState("");
  const [baseline, setBaseline] = useState("");
  const [paramsText, setParamsText] = useState("");
  const [startDate, setStartDate] = useState("");
  const [stopDate, setStopDate] = useState("");
  const [note, setNote] = useState("");
  const [timeoutSec, setTimeoutSec] = useState("600");
  const [causalityCheck, setCausalityCheck] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitNotice, setSubmitNotice] = useState<string | null>(null);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [logJob, setLogJob] = useState<EvalJobRecord | null>(null);
  const [logLoading, setLogLoading] = useState(false);

  const selectedProblem = dataset === "full" ? "market_full" : "market_historical";

  const baselineChoices = useMemo(
    () =>
      runs
        .filter((r) => r.status === "ok" && r.zone === "dev" && r.problem === selectedProblem)
        .toSorted((a, b) => Date.parse(b.timestamp_utc) - Date.parse(a.timestamp_utc))
        .slice(0, 25),
    [runs, selectedProblem],
  );

  const activeWorkers = (hub?.workers ?? []).filter((w) => w.online);
  const totalSlots = activeWorkers.reduce((acc, w) => acc + (w.max_parallel ?? 0), 0);
  const activeJobs = activeWorkers.reduce((acc, w) => acc + (w.active_jobs ?? 0), 0);

  const onSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitError(null);
    setSubmitNotice(null);

    let parsedParams: Record<string, unknown> | undefined;
    if (paramsText.trim()) {
      try {
        const raw = JSON.parse(paramsText);
        if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
          throw new Error("Parametry musí být JSON objekt.");
        }
        parsedParams = raw as Record<string, unknown>;
      } catch (err) {
        setSubmitError(`Neplatný JSON v parametrech: ${(err as Error).message}`);
        return;
      }
    }

    const chosenStrategy = customStrategy.trim() || strategy;
    if (!chosenStrategy) {
      setSubmitError("Vyberte nebo zadejte strategii.");
      return;
    }

    const parsedTimeout = Number(timeoutSec);
    if (!Number.isFinite(parsedTimeout) || parsedTimeout < 10 || parsedTimeout > 3600) {
      setSubmitError("Timeout musí být mezi 10 a 3600 s.");
      return;
    }

    setSubmitting(true);
    try {
      const created = await submitEvalJob({
        dataset,
        strategy: chosenStrategy,
        params: parsedParams,
        baseline: baseline || undefined,
        note: note.trim() || undefined,
        start: startDate.trim() || undefined,
        stop: stopDate.trim() || undefined,
        timeout: Math.round(parsedTimeout),
        causality_check: causalityCheck,
        submitted_by: "dashboard",
      });
      setSubmitNotice(`Úloha ${created.job_id.slice(0, 8)} zařazena do fronty MetaCentra (${selectedProblem}).`);
      setNote("");
    } catch (err) {
      setSubmitError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const onCancel = async (jobId: string) => {
    setCancellingId(jobId);
    try {
      await cancelEvalJob(jobId);
    } catch (err) {
      setSubmitError((err as Error).message);
    } finally {
      setCancellingId(null);
    }
  };

  const openLogs = async (jobId: string) => {
    setLogLoading(true);
    try {
      const detail = await fetchEvalJobDetail(jobId);
      setLogJob(detail);
    } catch (err) {
      setSubmitError((err as Error).message);
    } finally {
      setLogLoading(false);
    }
  };

  const strategies = hub?.strategies ?? [
    { spec: "sf_harness.strategies.live_bots:v2rs", id: "v2rs", label: "v2rs" },
    { spec: "sf_harness.strategies.live_bots:v2rb", id: "v2rb", label: "v2rb" },
    { spec: "sf_harness.strategies.live_bots:v3", id: "v3", label: "v3" },
    { spec: "sf_harness.strategies.live_bots:v4", id: "v4", label: "v4" },
  ];

  const jobs = hub?.jobs ?? [];

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="space-y-0.5">
          <h2 className="flex items-center gap-2 text-lg font-semibold tracking-tight">
            <Cpu className="size-4 text-muted-foreground" />
            Spustit eval na MetaCentru
          </h2>
          <p className="text-xs text-muted-foreground">
            Vzdálené dev vyhodnocení nad historickým archivem nebo archivem + zachycenými živými koly.
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs">
          {hub?.online ? (
            <Pill tone="good">
              MetaCentrum online · {activeWorkers.length} worker · {activeJobs}/{totalSlots} slotů
            </Pill>
          ) : hub?.configured ? (
            <Pill tone="warn">MetaCentrum offline (úlohy se zařadí do fronty)</Pill>
          ) : (
            <Pill tone="muted">Eval Hub nepřipojen</Pill>
          )}
        </div>
      </div>

      {hubError && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          Nepodařilo se načíst stav Eval Hubu: {hubError}
        </div>
      )}
      {hub?.error && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
          {hub.error}
        </div>
      )}

      <form onSubmit={onSubmit} className="space-y-3 rounded-xl border bg-card p-4">
        <div className="grid gap-3 md:grid-cols-3">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Dataset</span>
            <select
              className="h-9 w-full rounded-md border bg-background px-2.5 text-sm"
              value={dataset}
              onChange={(e) => {
                setDataset(e.target.value === "historical" ? "historical" : "full");
                setBaseline("");
              }}
            >
              <option value="full">Historical + Live (market_full)</option>
              <option value="historical">Historical archive only (market_historical)</option>
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Strategie</span>
            <select
              className="h-9 w-full rounded-md border bg-background px-2.5 text-sm"
              value={strategy}
              onChange={(e) => setStrategy(e.target.value)}
              disabled={!!customStrategy.trim()}
            >
              {strategies.map((s) => (
                <option key={s.spec} value={s.spec}>
                  {s.label} ({s.id})
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Vlastní strategy spec (volitelné)</span>
            <input
              type="text"
              className="h-9 w-full rounded-md border bg-background px-2.5 font-mono text-xs"
              placeholder="sf_harness.strategies.moje:MyStrategy"
              value={customStrategy}
              onChange={(e) => setCustomStrategy(e.target.value)}
            />
          </label>
        </div>

        <div className="grid gap-3 md:grid-cols-4">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Baseline run_id (volitelné)</span>
            <select
              className="h-9 w-full rounded-md border bg-background px-2.5 text-xs"
              value={baseline}
              onChange={(e) => setBaseline(e.target.value)}
            >
              <option value="">Bez baseline</option>
              {baselineChoices.map((r) => (
                <option key={r.run_id} value={r.run_id}>
                  {r.strategy} · {num(r.mean_score)} ({r.run_id.slice(-6)})
                </option>
              ))}
            </select>
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Od data (volitelné)</span>
            <input
              type="text"
              className="h-9 w-full rounded-md border bg-background px-2.5 font-mono text-xs"
              placeholder="2023-07-01"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Do data exkl. (volitelné)</span>
            <input
              type="text"
              className="h-9 w-full rounded-md border bg-background px-2.5 font-mono text-xs"
              placeholder="YYYY-MM-DD"
              value={stopDate}
              onChange={(e) => setStopDate(e.target.value)}
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Timeout (s)</span>
            <input
              type="number"
              min={10}
              max={3600}
              className="h-9 w-full rounded-md border bg-background px-2.5 text-sm tnum"
              value={timeoutSec}
              onChange={(e) => setTimeoutSec(e.target.value)}
            />
          </label>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Parametry JSON (volitelné)</span>
            <input
              type="text"
              className="h-9 w-full rounded-md border bg-background px-2.5 font-mono text-xs"
              placeholder='{"flag": true}'
              value={paramsText}
              onChange={(e) => setParamsText(e.target.value)}
            />
          </label>

          <label className="space-y-1 text-xs">
            <span className="font-medium text-muted-foreground">Poznámka</span>
            <input
              type="text"
              className="h-9 w-full rounded-md border bg-background px-2.5 text-sm"
              placeholder="Hypotéza / verze"
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
          <label className="inline-flex items-center gap-2 text-xs text-muted-foreground">
            <input
              type="checkbox"
              checked={causalityCheck}
              onChange={(e) => setCausalityCheck(e.target.checked)}
            />
            Spustit causality probe
          </label>

          <Button type="submit" size="sm" disabled={submitting || !hub?.configured}>
            <Play className="size-3.5" />
            {submitting ? "Odesílám..." : "Spustit na MetaCentru"}
          </Button>
        </div>

        {submitError && (
          <div className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive">
            {submitError}
          </div>
        )}
        {submitNotice && (
          <div className="rounded-md border border-emerald-500/40 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-700 dark:text-emerald-300">
            {submitNotice}
          </div>
        )}
      </form>

      {jobs.length > 0 && (
        <div className="overflow-hidden rounded-xl border bg-card">
          <div className="flex items-center justify-between border-b px-4 py-2.5">
            <span className="text-xs font-medium text-muted-foreground">
              Fronta MetaCentra (posledních {jobs.length} eval úloh)
            </span>
            <span className="flex items-center gap-1 text-[11px] text-muted-foreground">
              <RefreshCw className="size-3" /> Auto-refresh 5 s
            </span>
          </div>
          <Table>
            <TableHeader>
              <TableRow className="hover:bg-transparent [&>th]:h-8 [&>th]:text-xs [&>th]:font-medium [&>th]:text-muted-foreground">
                <TableHead className="pl-4">Stav</TableHead>
                <TableHead>Dataset / Problém</TableHead>
                <TableHead>Strategie</TableHead>
                <TableHead>Poznámka</TableHead>
                <TableHead>Výsledek</TableHead>
                <TableHead>Zadal</TableHead>
                <TableHead className="pr-4 text-right">Akce</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {jobs.slice(0, 12).map((job) => (
                <TableRow key={job.job_id}>
                  <TableCell className="pl-4">
                    <JobStatusPill status={job.status} />
                  </TableCell>
                  <TableCell className="text-xs">
                    <span className="font-medium">{problemLabel(job.spec.problem ?? "")}</span>
                  </TableCell>
                  <TableCell className="max-w-[200px] truncate font-mono text-xs" title={job.spec.strategy}>
                    {job.spec.strategy?.split(":").at(-1) ?? job.spec.strategy}
                  </TableCell>
                  <TableCell className="max-w-[180px] truncate text-xs text-muted-foreground" title={job.spec.note}>
                    {job.spec.note || "—"}
                  </TableCell>
                  <TableCell className="text-xs">
                    {job.result?.run_id ? (
                      <a
                        href={href.run(job.result.run_id)}
                        className="font-mono text-foreground underline underline-offset-4"
                      >
                        {job.result.run_id.slice(-12)}
                      </a>
                    ) : job.error ? (
                      <span className="text-destructive" title={job.error}>
                        {job.error.slice(0, 60)}
                      </span>
                    ) : (
                      <span className="text-muted-foreground">{relTime(job.created_at)}</span>
                    )}
                  </TableCell>
                  <TableCell className="text-xs text-muted-foreground">{job.submitted_by}</TableCell>
                  <TableCell className="pr-4 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-7 px-2 text-xs"
                        disabled={logLoading}
                        onClick={() => openLogs(job.job_id)}
                      >
                        <Terminal className="size-3" /> Log
                      </Button>
                      {job.status === "queued" && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          className="h-7 px-2 text-xs text-destructive"
                          disabled={cancellingId === job.job_id}
                          onClick={() => onCancel(job.job_id)}
                        >
                          <Square className="size-3" /> Zrušit
                        </Button>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {logJob && (
        <div className="rounded-xl border bg-card p-4 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs">
              <JobStatusPill status={logJob.status} />
              <span className="font-mono font-medium">{logJob.job_id}</span>
              <span className="text-muted-foreground">
                {logJob.spec.problem} · {logJob.spec.strategy}
              </span>
            </div>
            <Button type="button" variant="ghost" size="icon" className="size-7" onClick={() => setLogJob(null)}>
              <X className="size-4" />
            </Button>
          </div>
          {logJob.error && (
            <div className="rounded bg-destructive/10 px-3 py-2 font-mono text-xs text-destructive">
              {logJob.error}
            </div>
          )}
          <pre className="max-h-72 overflow-auto rounded-lg bg-muted/60 p-3 font-mono text-[11px] leading-relaxed">
            {(logJob.stdout || "") + (logJob.stderr ? `\n--- STDERR ---\n${logJob.stderr}` : "") || "(bez výstupu)"}
          </pre>
        </div>
      )}
    </section>
  );
}

export function LatestTestsSection({ runs }: { runs: RunRow[] }) {
  const latest = useMemo(
    () =>
      runs
        .filter((r) => r.problem !== "auction_sim")
        .toSorted((a, b) => Date.parse(b.timestamp_utc) - Date.parse(a.timestamp_utc))
        .slice(0, 12),
    [runs],
  );

  if (!latest.length) return null;

  return (
    <section className="space-y-3">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold tracking-tight">Latest tests</h2>
        <span className="text-xs text-muted-foreground">
          Posledních {latest.length} dokončených i neúspěšných běhů napříč všemi datasety
        </span>
      </div>
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent [&>th]:h-9 [&>th]:text-xs [&>th]:font-medium [&>th]:text-muted-foreground">
              <TableHead className="pl-4">Čas</TableHead>
              <TableHead>Dataset / Problém</TableHead>
              <TableHead>Strategie</TableHead>
              <TableHead className="text-right">Průměr / den</TableHead>
              <TableHead className="text-right">Dní</TableHead>
              <TableHead>Verdikt</TableHead>
              <TableHead className="pr-4">Poznámka</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {latest.map((r) => {
              const v = verdict(r);
              const canOpen = r.zone === "dev" && r.status === "ok";
              return (
                <TableRow key={r.run_id}>
                  <TableCell className="pl-4 text-xs text-muted-foreground whitespace-nowrap" title={absTime(r.timestamp_utc)}>
                    {relTime(r.timestamp_utc)}
                  </TableCell>
                  <TableCell className="text-xs font-medium">{problemLabel(r.problem)}</TableCell>
                  <TableCell className="text-sm font-medium">
                    {canOpen ? (
                      <a href={href.run(r.run_id)} className="hover:underline underline-offset-4">
                        {r.strategy}
                      </a>
                    ) : (
                      r.strategy
                    )}
                  </TableCell>
                  <TableCell className="text-right text-sm font-medium tnum">
                    {r.status === "ok" ? num(r.mean_score) : "—"}
                  </TableCell>
                  <TableCell className="text-right text-xs text-muted-foreground tnum">
                    {r.n_periods ?? "—"}
                  </TableCell>
                  <TableCell>
                    <VerdictPill verdict={v} />
                  </TableCell>
                  <TableCell className="max-w-[240px] truncate pr-4 text-xs text-muted-foreground" title={r.note || r.error}>
                    {r.note || r.error || "—"}
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

function JobStatusPill({ status }: { status: EvalJobRecord["status"] }) {
  if (status === "done") return <Pill tone="good">done</Pill>;
  if (status === "running") return <Pill tone="warn">running</Pill>;
  if (status === "queued") return <Pill tone="muted">queued</Pill>;
  if (status === "cancelled") return <Pill tone="muted">cancelled</Pill>;
  return <Pill tone="bad">failed</Pill>;
}
