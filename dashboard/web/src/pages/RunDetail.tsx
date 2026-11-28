import { ArrowLeft, GitCompareArrows } from "lucide-react";
import { Button } from "@/components/ui/button";
import { EChart } from "@/components/EChart";
import { curveOption, regimeOption } from "@/components/charts";
import { GatePanel, Kpi, Message, Panel, Pill, VerdictPill, ZonePill, toneOf } from "@/components/common";
import { useRunDetail } from "@/lib/api";
import { href } from "@/lib/app-state";
import { absTime, num, paramsText, pct } from "@/lib/format";
import { byRegime, extraMetricRows, isCeiling, orient, runCurve, verdict, worstPeriods } from "@/lib/metrics";
import type { RunRow } from "@/lib/types";

export function RunDetailPage({ runId, runs }: { runId: string; runs: RunRow[] }) {
  const { data: d, error } = useRunDetail(runId);
  if (error) return <Message tone="bad">{error}</Message>;
  if (!d) return <Message>Načítám…</Message>;

  const s = d.summary;
  const hib = s.higher_is_better ?? true;
  const curve = runCurve(d);
  const regimes = d.regimes ? byRegime(orient(d.period_scores, hib), d.regimes) : null;
  const worst = worstPeriods(d);
  const v = verdict(s);
  const baseline = s.gate ? runs.find((r) => r.run_id === s.gate!.baseline_run_id && r.zone === "dev") : undefined;
  const baselineRow = s.gate ? runs.find((r) => r.run_id === s.gate!.baseline_run_id) : undefined;
  const extra = extraMetricRows(s.extra_metrics);
  const orientNote = hib ? "" : " (orientováno: vyšší = lepší)";

  return (
    <div className="space-y-5">
      <a href={href.overview()} className="inline-flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
        <ArrowLeft className="size-3.5" /> Testy strategií
      </a>

      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight">{s.strategy}</h1>
            <ZonePill zone={s.zone} />
            {isCeiling(s) && <Pill>strop</Pill>}
            <VerdictPill v={v} />
          </div>
          <p className="mt-1 font-mono text-xs text-muted-foreground">
            {s.run_id} · {absTime(s.timestamp_utc)}
            {paramsText(s.params) && <> · {paramsText(s.params)}</>}
          </p>
          {s.note && <p className="mt-1 text-sm text-muted-foreground">{s.note}</p>}
        </div>
        {baseline && (
          <Button variant="outline" size="sm" asChild>
            <a href={href.compare(baseline.run_id, s.run_id)}>
              <GitCompareArrows /> Porovnat s výchozím testem ({baseline.strategy})
            </a>
          </Button>
        )}
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Kpi label={`Průměr / perioda · ${s.metric_name}`} value={num(s.mean_score, 2, true)} hint={`medián ${num(s.median_score, 2, true)}`} tone={toneOf(hib ? s.mean_score! : -s.mean_score!)} />
        <Kpi label={`Součet za ${s.n_periods} period${orientNote}`} value={num(curve.total, 1, true)} hint={`kladných period ${Math.round(curve.winRate * 100)} %`} tone={toneOf(curve.total)} />
        <Kpi label="Max drawdown" value={num(curve.maxDrawdown, 1)} hint="pokles od maxima kumulace" tone={curve.maxDrawdown < 0 ? "bad" : undefined} />
        <Kpi label="CVaR 10 %" value={num(s.cvar_10, 2, true)} hint="průměr 10 % nejhorších period" />
      </div>

      {(s.gate || extra.length > 0) && (
        <div className="grid gap-5 lg:grid-cols-2">
          {s.gate && <GatePanel gate={s.gate} baselineLabel={baselineRow?.strategy} />}
          {extra.length > 0 && (
            <Panel title="Další metriky" subtitle="Souhrn za celý běh, jak ho vrací problém">
              <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 px-2 pt-1 text-sm">
                {extra.map((m) => (
                  <div key={m.key} className="contents">
                    <dt className="text-muted-foreground" title={m.key}>{m.label}</dt>
                    <dd className="text-right font-mono tnum">{m.percent ? pct(m.value) : num(m.value, 2)}</dd>
                  </div>
                ))}
              </dl>
            </Panel>
          )}
        </div>
      )}

      <Panel
        title="Kumulativní skóre"
        subtitle={`Součet ${s.metric_name} po periodách${orientNote}; dole drawdown. Kolečkem nebo posuvníkem přibližuj.`}
      >
        <EChart height={380} deps={[d]} build={(p) => curveOption({ p, ids: d.period_ids, cum: curve.cum, dd: curve.dd, regimes: d.regimes, label: "Kumulace" })} />
      </Panel>

      <div className="grid gap-5 lg:grid-cols-2">
        <Panel title="Podle režimů" subtitle={`Průměr ${s.metric_name} na periodu v každém režimu`}>
          {regimes ? (
            <EChart height={Math.max(200, regimes.length * 56)} deps={[d]} build={(p) => regimeOption(p, regimes, "průměr / perioda")} />
          ) : (
            <p className="px-2 py-6 text-sm text-muted-foreground">Adaptér nevrací režimy.</p>
          )}
        </Panel>

        <Panel title="5 nejhorších period" subtitle="Kde strategie prodělala nejvíc">
          <ul className="divide-y">
            {worst.map((w, i) => (
              <li key={w.index} className="flex items-center gap-3 px-2 py-2.5">
                <span className="w-4 text-xs text-muted-foreground tnum">{i + 1}</span>
                <span className="font-mono text-sm">{w.periodId}</span>
                {w.regime && <Pill>{w.regime}</Pill>}
                <span className={`ml-auto font-mono text-sm tnum ${toneOf(hib ? w.score : -w.score) === "bad" ? "text-bad" : ""}`}>{num(w.score, 2, true)}</span>
              </li>
            ))}
          </ul>
        </Panel>
      </div>
    </div>
  );
}
