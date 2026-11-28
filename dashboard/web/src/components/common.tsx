import type { ReactNode } from "react";
import { Check, X } from "lucide-react";
import { num } from "@/lib/format";
import { cn } from "@/lib/utils";
import { gateChecklist, type Tone, type Verdict } from "@/lib/metrics";
import type { Gate, Zone } from "@/lib/types";

const TONE: Record<Tone, string> = {
  good: "bg-good/12 text-good ring-good/25",
  bad: "bg-bad/12 text-bad ring-bad/25",
  warn: "bg-warn/12 text-warn ring-warn/25",
  neutral: "bg-muted text-muted-foreground ring-border",
};

export function Pill({ tone = "neutral", children, className, title }: { tone?: Tone; children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium tracking-wide ring-1 ring-inset whitespace-nowrap", TONE[tone], className)}>
      {children}
    </span>
  );
}

export function VerdictPill({ v, withDetail = false }: { v: Verdict; withDetail?: boolean }) {
  return (
    <span className="inline-flex items-center gap-2">
      <Pill tone={v.tone} title={v.detail}>{v.label}</Pill>
      {withDetail && v.detail && <span className="text-xs text-muted-foreground tnum">{v.detail}</span>}
    </span>
  );
}

export function ZonePill({ zone }: { zone: Zone }) {
  return (
    <span className={cn("rounded-md px-1.5 py-0.5 font-mono text-[11px]", zone === "dev" ? "bg-accent-line/10 text-accent-line" : "bg-warn/12 text-warn")}>
      {zone}
    </span>
  );
}

export function Kpi({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: Tone }) {
  return (
    <div className="rounded-xl border bg-card px-4 py-3">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className={cn("mt-1 text-xl font-semibold tnum tracking-tight", tone === "good" && "text-good", tone === "bad" && "text-bad")}>{value}</div>
      {hint && <div className="mt-0.5 text-[11px] text-muted-foreground">{hint}</div>}
    </div>
  );
}

export function Panel({ title, subtitle, action, children, className }: { title: string; subtitle?: ReactNode; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cn("rounded-xl border bg-card", className)}>
      <header className="flex items-start justify-between gap-4 px-5 pt-4">
        <div>
          <h2 className="text-sm font-semibold">{title}</h2>
          {subtitle && <p className="mt-0.5 text-xs text-muted-foreground">{subtitle}</p>}
        </div>
        {action}
      </header>
      <div className="px-3 pb-3 pt-1">{children}</div>
    </section>
  );
}

export function Message({ children, tone = "neutral" }: { children: ReactNode; tone?: Tone }) {
  return <div className={cn("rounded-xl border border-dashed px-5 py-10 text-center text-sm", tone === "bad" ? "text-bad" : "text-muted-foreground")}>{children}</div>;
}

export function toneOf(x: number): Tone {
  return x > 0 ? "good" : x < 0 ? "bad" : "neutral";
}

/** The run's Promote Gate vs its baseline: four checks, then the numbers behind the verdict. */
export function GatePanel({ gate, baselineLabel, className }: { gate: Gate; baselineLabel?: string; className?: string }) {
  const items = gateChecklist(gate);
  return (
    <Panel className={className} title={gate.passed ? "Gate: prošel" : "Gate: neprošel"} subtitle={`Proti baseline ${baselineLabel ?? gate.baseline_run_id}`}>
      {items.length > 0 && (
        <ul className="space-y-1.5 px-2 pt-1">
          {items.map((c) => (
            <li key={c.key} className="flex items-center gap-2 text-sm">
              {c.ok ? <Check className="size-4 shrink-0 text-good" aria-label="splněno" /> : <X className="size-4 shrink-0 text-bad" aria-label="nesplněno" />}
              <span className={c.ok ? "" : "text-muted-foreground"}>{c.label}</span>
            </li>
          ))}
        </ul>
      )}
      <dl className="mt-3 grid grid-cols-[1fr_auto] gap-x-4 gap-y-1.5 border-t px-2 pt-3 text-xs">
        <dt className="text-muted-foreground">Síla náskoku (t) / potřeba</dt>
        <dd className={cn("text-right font-mono tnum", gate.t_stat >= gate.z_required ? "text-good" : "text-bad")}>
          {num(gate.t_stat)} / {num(gate.z_required)}
        </dd>
        <dt className="text-muted-foreground">Nejmenší zlepšení, které jde s tímto počtem period vůbec rozpoznat</dt>
        <dd className="text-right font-mono tnum">{num(gate.mde)}</dd>
        <dt className="text-muted-foreground">Náskok po korekci na počet pokusů ({gate.n_tried}×)</dt>
        <dd className={cn("text-right font-mono tnum", gate.shrink_delta > 0 ? "text-good" : "text-bad")}>{num(gate.shrink_delta, 2, true)}</dd>
      </dl>
    </Panel>
  );
}
