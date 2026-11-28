import { ArrowRight } from "lucide-react";
import { EChart } from "@/components/EChart";
import { curveOption, regimeOption } from "@/components/charts";
import { GatePanel, Kpi, Message, Panel, VerdictPill, toneOf } from "@/components/common";
import { useRunDetail } from "@/lib/api";
import { href } from "@/lib/app-state";
import { num, paramsText, pct } from "@/lib/format";
import { byRegime, cumulative, mean, pairedGain, pairingError, verdict } from "@/lib/metrics";
import type { RunDetail, RunRow } from "@/lib/types";

/** Default pair: the newest dev run gated against another dev run. */
function defaultPair(devRuns: RunRow[]): [string | null, string | null] {
  const ids = new Set(devRuns.map((r) => r.run_id));
  const gated = [...devRuns].reverse().find((r) => r.gate && ids.has(r.gate.baseline_run_id));
  return gated ? [gated.gate!.baseline_run_id, gated.run_id] : [devRuns[0]?.run_id ?? null, devRuns[1]?.run_id ?? null];
}

export function ComparePage({ a, b, runs }: { a: string | null; b: string | null; runs: RunRow[] }) {
  const devRuns = runs.filter((r) => r.zone === "dev" && r.status === "ok").sort((x, y) => x.timestamp_utc.localeCompare(y.timestamp_utc));
  const [da, db] = defaultPair(devRuns);
  const aId = a ?? da;
  const bId = b ?? db;
  const A = useRunDetail(aId);
  const B = useRunDetail(bId);
  const go = (na: string | null, nb: string | null) => (window.location.hash = href.compare(na, nb));

  if (devRuns.length < 2) return <Message>Ke srovnání jsou potřeba aspoň dva dev běhy.</Message>;

  return (
    <div className="space-y-5">
      <div>
        <a href={href.overview()} className="text-xs text-muted-foreground underline">Zpět na testy strategií</a>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight">Porovnání testů</h1>
        <p className="mt-1 text-sm text-muted-foreground">Kladný rozdíl znamená, že porovnávaný test dopadl lépe. Záporný rozdíl znamená, že dopadl hůře.</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <RunSelect label="Výchozí test" value={aId} runs={devRuns} onChange={(v) => go(v, bId)} />
        <ArrowRight className="size-4 text-muted-foreground" />
        <RunSelect label="Porovnávaný test" value={bId} runs={devRuns} onChange={(v) => go(aId, v)} />
      </div>

      {A.error || B.error ? (
        <Message tone="bad">{A.error ?? B.error}</Message>
      ) : !A.data || !B.data ? (
        <Message>Načítám…</Message>
      ) : (
        <CompareBody a={A.data} b={B.data} />
      )}
    </div>
  );
}

function CompareBody({ a, b }: { a: RunDetail; b: RunDetail }) {
  const err = pairingError(a, b);
  if (err) return <Message tone="bad">{err}</Message>;
  const gain = pairedGain(a, b);
  const cum = cumulative(gain);
  const avg = mean(gain);
  const winRate = gain.filter((g) => g > 0).length / gain.length;
  const regimes = a.regimes ? byRegime(gain, a.regimes) : null;
  const gated = b.summary.gate?.baseline_run_id === a.summary.run_id;
  const metric = a.summary.metric_name;

  return (
    <>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label={`Náskok za periodu · ${metric}`} value={num(avg, 2, true)} tone={toneOf(avg)} />
        <Kpi label={`Náskok celkem · ${gain.length} period`} value={num(cum.at(-1) ?? 0, 1, true)} tone={toneOf(cum.at(-1) ?? 0)} />
        <Kpi label="Kandidát vyhrál" value={pct(winRate)} hint="v kolika periodách byl kandidát lepší" />
        <div className="rounded-xl border bg-card px-4 py-3">
          <div className="text-xs text-muted-foreground">Podmínky přijetí</div>
          {gated ? (
            <div className="mt-1.5 space-y-1">
              <VerdictPill v={verdict(b.summary)} />
              <div className="text-[11px] text-muted-foreground tnum">{verdict(b.summary).detail}</div>
            </div>
          ) : (
            <div className="mt-1.5 text-xs text-muted-foreground">Pro tuto dvojici jsou k dispozici jen výsledky.</div>
          )}
        </div>
      </div>

      {gated && <GatePanel gate={b.summary.gate!} baselineLabel={a.summary.strategy} className="lg:max-w-2xl" />}

      <Panel title="Náskok kandidáta v čase" subtitle="Roste = kandidát průběžně přidává; propad = periody, kde ztrácí.">
        <EChart height={340} deps={[a, b]} build={(p) => curveOption({ p, ids: a.period_ids, cum, regimes: a.regimes, label: "Náskok celkem", signColored: true })} />
      </Panel>

      <Panel title="Náskok podle režimů" subtitle="Průměrný náskok kandidáta za periodu; výhra = v kolika periodách byl lepší">
        {regimes ? (
          <EChart height={Math.max(200, regimes.length * 56)} deps={[a, b]} build={(p) => regimeOption(p, regimes, "náskok za periodu")} />
        ) : (
          <p className="px-2 py-6 text-sm text-muted-foreground">Adaptér nevrací režimy.</p>
        )}
      </Panel>
    </>
  );
}

function RunSelect({ label, value, runs, onChange }: { label: string; value: string | null; runs: RunRow[]; onChange: (v: string) => void }) {
  return (
    <label className="flex items-center gap-2 rounded-lg border bg-card py-1 pl-3 pr-1 text-sm">
      <span className="text-xs text-muted-foreground">{label}</span>
      <select
        value={value ?? ""}
        onChange={(e) => onChange(e.target.value)}
        className="max-w-[340px] cursor-pointer rounded-md bg-transparent px-1.5 py-1 font-medium outline-none focus-visible:ring-2 focus-visible:ring-ring/50"
      >
        {runs.map((r) => (
          <option key={r.run_id} value={r.run_id}>
            {r.strategy} {paramsText(r.params)} · {num(r.mean_score, 2, true)} · {r.run_id.split("_").at(-1)}
          </option>
        ))}
      </select>
    </label>
  );
}
