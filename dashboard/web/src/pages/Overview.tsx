import { useState, type ReactNode } from "react";
import { ChevronRight, GitCompareArrows, Lock, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Message, Pill, VerdictPill, ZonePill } from "@/components/common";
import { LatestTestsSection, MetaCentrumPanel, problemLabel } from "@/components/MetaCentrumPanel";
import { href } from "@/lib/app-state";
import { absTime, num, paramsText, pct, relTime } from "@/lib/format";
import { captureOf, championId, comparePair, isCeiling, leaderboard, verdict, type ProblemGroup } from "@/lib/metrics";
import type { RunRow } from "@/lib/types";
import { cn } from "@/lib/utils";

const SELECT_BUDGET = 10; // sf_harness.evaluator.SELECT_BUDGET

export function Overview({ runs }: { runs: RunRow[] }) {
  const [picked, setPicked] = useState<string[]>([]);
  const [focus, setFocus] = useState(false);
  const [showDemo, setShowDemo] = useState(false);
  const [sort, setSort] = useState<"newest" | "score">("newest");
  const hasDemo = runs.some((r) => r.problem === "auction_sim");
  const visible = showDemo ? runs : runs.filter((r) => r.problem !== "auction_sim");
  const champ = championId(visible);
  const shown = focus ? visible.filter((r) => r.status === "ok" && !isCeiling(r)) : visible;
  const hidden = visible.length - shown.length;
  const pickedRows = picked.map((id) => shown.find((r) => r.run_id === id)).filter((r): r is RunRow => !!r);
  const groups = leaderboard(shown);

  // Up to two dev runs of the same problem; a third pick drops the oldest pick.
  const toggle = (r: RunRow) =>
    setPicked((cur) => {
      if (cur.includes(r.run_id)) return cur.filter((id) => id !== r.run_id);
      const same = cur.filter((id) => runs.find((x) => x.run_id === id)?.problem === r.problem);
      return [...same, r.run_id].slice(-2);
    });

  const toolbar = (
    <button
      onClick={() => setFocus((f) => !f)}
      className="rounded-md px-2 py-0.5 text-xs text-muted-foreground ring-1 ring-border transition-colors hover:bg-muted hover:text-foreground"
    >
      {focus ? `Zobrazit vše (${hidden} skryto)` : "Jen dokončené testy strategií"}
    </button>
  );

  return (
    <div className="space-y-8 pb-20">
      <header className="space-y-2">
        <h1 className="text-2xl font-semibold tracking-tight">Testy strategií</h1>
        <p className="text-sm text-muted-foreground">Výsledky z testovacího prostředí. Živé výsledky botů najdete na kartě Trh.</p>
        {hasDemo && (
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="checkbox" checked={showDemo} onChange={(event) => setShowDemo(event.target.checked)} />
            Zobrazit ukázkové testy
          </label>
        )}
        {groups.length > 0 && (
          <label className="flex items-center gap-2 text-sm">
            Řazení
            <select className="h-8 rounded-md border bg-background px-2" value={sort}
              onChange={(event) => setSort(event.target.value === "score" ? "score" : "newest")}>
              <option value="newest">Od nejnovějšího</option>
              <option value="score">Podle skóre</option>
            </select>
          </label>
        )}
      </header>
      <MetaCentrumPanel runs={visible} />
      <LatestTestsSection runs={visible} />
      {groups.map((g, i) => (
        <ProblemTable key={g.problem} group={g} newest={sort === "newest"} champ={champ} picked={picked} onPick={toggle} toolbar={i === 0 ? toolbar : undefined} />
      ))}
      {!visible.length && (
        <Message>
          Zatím tu nejsou uložené testy našich strategií.{" "}
          <a href={href.market()} className="font-medium text-foreground underline underline-offset-4">Otevřít výsledky botů</a>
        </Message>
      )}
      {!!visible.length && !groups.length && <div className="flex justify-end">{toolbar}</div>}
      {pickedRows.length > 0 && <CompareBar rows={pickedRows} onClear={() => setPicked([])} />}
    </div>
  );
}

function CompareBar({ rows, onClear }: { rows: RunRow[]; onClear: () => void }) {
  const pair = rows.length === 2 ? comparePair(rows[0], rows[1]) : null;
  const label = (r: RunRow) => `${r.strategy} ${paramsText(r.params) || r.run_id.split("_").at(-1)}`;
  return (
    <div className="fixed inset-x-0 bottom-5 z-20 flex justify-center px-4">
      <div className="flex max-w-full items-center gap-3 rounded-xl border bg-popover py-2 pl-4 pr-2 text-sm shadow-lg">
        {pair ? (
          <span className="truncate">
            <span className="text-muted-foreground">Výchozí test</span> <b className="font-medium">{label(pair[0])}</b>
            <span className="mx-2 text-muted-foreground">→</span>
            <span className="text-muted-foreground">Porovnávaný test</span> <b className="font-medium">{label(pair[1])}</b>
          </span>
        ) : (
          <span className="text-muted-foreground">Vyber ještě jeden test stejného problému</span>
        )}
        <Button size="sm" disabled={!pair} asChild={!!pair}>
          {pair ? (
            <a href={href.compare(pair[0].run_id, pair[1].run_id)}>
              <GitCompareArrows /> Porovnat
            </a>
          ) : (
            <span>
              <GitCompareArrows /> Porovnat
            </span>
          )}
        </Button>
        <Button variant="ghost" size="icon" className="size-8" onClick={onClear} aria-label="Zrušit výběr">
          <X />
        </Button>
      </div>
    </div>
  );
}

function ProblemTable({ group, newest, champ, picked, onPick, toolbar }: { group: ProblemGroup; newest: boolean; champ: string | null; picked: string[]; onPick: (r: RunRow) => void; toolbar?: ReactNode }) {
  const rows = newest ? group.rows.toSorted((a, b) => Date.parse(b.timestamp_utc) - Date.parse(a.timestamp_utc)) : group.rows;
  const scored = group.rows.filter((r) => r.status === "ok" && r.mean_score != null);
  const scale = Math.max(1e-9, ...scored.map((r) => Math.abs(r.mean_score!)));
  const selectUsed = group.rows.filter((r) => r.zone === "select" && r.status === "ok" && !r.reference).length;
  const showCapture = group.rows.some((r) => captureOf(r) != null); // extra_metrics are problem-specific
  return (
    <section>
      <div className="mb-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <h2 className="text-lg font-semibold tracking-tight">{problemLabel(group.problem)}</h2>
        <span className="text-sm text-muted-foreground">
          {group.metric} {group.higherIsBetter ? "↑ vyšší je lepší" : "↓ nižší je lepší"}
        </span>
        <div className="ml-auto flex items-baseline gap-3">
          {toolbar}
          <span className="text-xs text-muted-foreground tnum">
            Ověření {selectUsed}/{SELECT_BUDGET}
          </span>
        </div>
      </div>
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent [&>th]:h-9 [&>th]:text-xs [&>th]:font-medium [&>th]:text-muted-foreground">
              <TableHead className="w-8 pl-4" />
              <TableHead className="w-8">#</TableHead>
              <TableHead>Strategie</TableHead>
              <TableHead>Druh testu</TableHead>
              <TableHead className="w-[260px]">Průměrné skóre / perioda</TableHead>
              <TableHead className="text-right">Průměr nejhorších 10 %</TableHead>
              {showCapture && (
                <TableHead className="text-right" title="Kolik z nejvyššího možného zisku (oracle) strategie získala">
                  Podíl z maxima
                </TableHead>
              )}
              <TableHead>Verdikt</TableHead>
              <TableHead>Poznámka</TableHead>
              <TableHead className="pr-4 text-right">Čas</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <Row key={r.run_id} r={r} rank={ranked(group.rows, r)} scale={scale} hib={group.higherIsBetter} champ={r.run_id === champ} picked={picked.includes(r.run_id)} onPick={onPick} showCapture={showCapture} />
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  );
}

/** Rank within the zone among competing runs; ceiling and failed runs get none. */
function ranked(rows: RunRow[], r: RunRow): number | null {
  if (r.status !== "ok" || isCeiling(r)) return null;
  return rows.filter((x) => x.zone === r.zone && x.status === "ok" && !isCeiling(x)).indexOf(r) + 1;
}

function Row({ r, rank, scale, hib, champ, picked, onPick, showCapture }: { r: RunRow; rank: number | null; scale: number; hib: boolean; champ: boolean; picked: boolean; onPick: (r: RunRow) => void; showCapture: boolean }) {
  const capture = captureOf(r);
  const clickable = r.zone === "dev" && r.status === "ok";
  const ceiling = isCeiling(r);
  const v = verdict(r);
  const open = () => clickable && (window.location.hash = href.run(r.run_id));
  return (
    <TableRow onClick={open} className={cn("group [&>td]:py-2.5", clickable ? "cursor-pointer" : "cursor-default", ceiling && "text-muted-foreground", picked && "bg-muted/60")}>
      <TableCell className="pl-4" onClick={(e) => e.stopPropagation()}>
        {clickable && (
          <input
            type="checkbox"
            checked={picked}
            onChange={() => onPick(r)}
            aria-label={`Vybrat ${r.strategy} ke srovnání`}
            title="Vybrat ke srovnání"
            className="size-3.5 cursor-pointer accent-[var(--accent-line)] opacity-40 transition-opacity checked:opacity-100 group-hover:opacity-100"
          />
        )}
      </TableCell>
      <TableCell className="text-xs text-muted-foreground tnum">{champ ? <span className="text-warn" title="champion">★</span> : (rank ?? "")}</TableCell>
      <TableCell>
        <div className="flex items-center gap-2">
          <span className="font-medium text-foreground">{r.strategy}</span>
          {ceiling && <Pill>strop</Pill>}
        </div>
        <div className="max-w-[260px] truncate font-mono text-[11px] text-muted-foreground" title={r.run_id}>
          {paramsText(r.params) || r.run_id.split("_").at(-1)}
        </div>
      </TableCell>
      <TableCell>
        <ZonePill zone={r.zone} />
      </TableCell>
      <TableCell>{r.status === "ok" ? <ScoreBar value={r.mean_score!} scale={scale} hib={hib} /> : <span className="text-xs text-muted-foreground">–</span>}</TableCell>
      <TableCell className="text-right font-mono text-xs tnum">{num(r.cvar_10)}</TableCell>
      {showCapture && <TableCell className="text-right font-mono text-xs tnum">{capture == null ? "–" : pct(capture)}</TableCell>}
      <TableCell>
        <VerdictPill v={v} withDetail={!!r.gate} />
      </TableCell>
      <TableCell className="max-w-[200px] truncate text-xs text-muted-foreground" title={r.note || r.error}>
        {r.note || (r.status !== "ok" ? r.error : "")}
      </TableCell>
      <TableCell className="pr-4 text-right text-xs text-muted-foreground whitespace-nowrap" title={absTime(r.timestamp_utc)}>
        <span className="inline-flex items-center gap-1">
          {relTime(r.timestamp_utc)}
          {clickable ? (
            <ChevronRight className="size-3.5 opacity-0 transition group-hover:opacity-100" />
          ) : r.zone === "select" ? (
            <Lock className="size-3 opacity-60" aria-label="select: jen souhrn" />
          ) : (
            <span className="inline-block size-3.5" />
          )}
        </span>
      </TableCell>
    </TableRow>
  );
}

/** Diverging bar around zero: how far each run is from doing nothing, at a glance. */
function ScoreBar({ value, scale, hib }: { value: number; scale: number; hib: boolean }) {
  const better = hib ? value > 0 : value < 0;
  const w = (Math.abs(value) / scale) * 50;
  return (
    <div className="flex items-center gap-3">
      <div className="relative h-1.5 flex-1 rounded-full bg-muted">
        <div className="absolute inset-y-[-3px] left-1/2 w-px bg-border" />
        <div
          className={cn("absolute inset-y-0 rounded-full", value === 0 ? "" : better ? "bg-good" : "bg-bad")}
          style={value >= 0 ? { left: "50%", width: `${w}%` } : { right: "50%", width: `${w}%` }}
        />
      </div>
      <span className={cn("w-16 text-right font-mono text-xs tnum", value !== 0 && (better ? "text-good" : "text-bad"))}>{num(value, 2, true)}</span>
    </div>
  );
}
