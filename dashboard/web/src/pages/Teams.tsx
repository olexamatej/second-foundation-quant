import { useState } from "react";
import { ArrowUpRight, ChevronLeft, ChevronRight } from "lucide-react";
import { teamsCumulativeOption, teamsDailyCompareOption, teamsDayHourlyOption } from "@/components/charts";
import { EChart } from "@/components/EChart";
import { Message, Panel } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useTeamsDay, useTeamsOverview } from "@/lib/api";
import { href } from "@/lib/app-state";
import { num } from "@/lib/format";
import type {
  SpreadComponent,
  TeamsDailyRow,
  TeamsDayDetail,
  TeamsDayHourRow,
  TeamsInsight,
  TeamsOverview,
  TeamsRegime,
  TeamsSpan,
  TeamsStandingRow,
} from "@/lib/types";
import { pnlClass } from "./MarketBots";

const SPANS: { value: TeamsSpan; label: string }[] = [
  { value: "7", label: "7 dní" },
  { value: "14", label: "14 dní" },
  { value: "30", label: "30 dní" },
  { value: "r2", label: "Round 2" },
  { value: "all", label: "Vše" },
];

const DRIVER_LABELS: Record<SpreadComponent, string> = {
  wind: "Vítr",
  solar: "Solár",
  load: "Spotřeba",
  thermal: "Termika",
  residual: "Reziduál",
};

const REGIME_LABELS: Record<TeamsRegime, string> = {
  one_sided_sell: "Prodejní den",
  one_sided_buy: "Nákupní den",
  mixed: "Smíšený den",
  unknown: "Bez dat",
};

const HOUR_STATUS: Record<TeamsDayHourRow["status"], { label: string; cls: string }> = {
  hit_full: { label: "Plný zásah", cls: "text-good" },
  hit_partial: { label: "Částečný", cls: "text-warn" },
  flat: { label: "Plochá (0 MW)", cls: "text-warn" },
  wrong_side: { label: "Opačný směr", cls: "text-bad font-medium" },
  pending: { label: "Čeká", cls: "text-muted-foreground" },
};

const eur = (v: number | null | undefined) => num(v, 0, true);
const eur2 = (v: number | null | undefined) => num(v, 2, true);

function toneBorder(tone: TeamsInsight["tone"]): string {
  if (tone === "bad") return "border-l-bad";
  if (tone === "warn") return "border-l-warn";
  if (tone === "good") return "border-l-good";
  return "border-l-accent";
}

export function TeamsPage({ day }: { day?: string }) {
  const [span, setSpan] = useState<TeamsSpan>("7");
  const [selectedEnd, setEnd] = useState<string>("");
  const [showBenchLine, setShowBenchLine] = useState(true);
  const [onlyBeatingPeriod, setOnlyBeatingPeriod] = useState(false);

  const { data: overview, error: overviewError } = useTeamsOverview(span, selectedEnd || undefined);
  const availableDays = overview?.available_days ?? [];
  const effectiveDay = day && availableDays.includes(day)
    ? day
    : overview?.window.end ?? day;
  const { data: dayDetail, error: dayError } = useTeamsDay(effectiveDay);

  const latest = availableDays.at(-1) ?? "";
  const end = (selectedEnd && availableDays.includes(selectedEnd)) ? selectedEnd : latest;
  const endIdx = availableDays.indexOf(end);

  const worstGapDay = overview?.daily
    .filter((d) => d.best_gap_eur > 1)
    .toSorted((a, b) => b.best_gap_eur - a.best_gap_eur)[0];

  function selectDay(targetDay: string) {
    window.location.hash = href.teams(targetDay);
    window.setTimeout(() => {
      document.getElementById("teams-day-detail")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 60);
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Týmy</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Co bylo jiné mezi námi a týmy, které vydělaly víc — den po dni i za období
          </p>
        </div>
        {overview && (
          <div className="text-right text-xs text-muted-foreground">
            <div>
              Náš tým: <span className="font-medium text-foreground">{overview.our_team.team_name}</span>{" "}
              (celkově #{overview.our_team.overall_rank} ·{" "}
              <span className={pnlClass(overview.our_team.overall_pnl_eur)}>
                {eur(overview.our_team.overall_pnl_eur)} EUR
              </span>)
            </div>
            <div>Aktualizace {overview.fetched_at_utc.replace("T", " ").slice(0, 19)} UTC</div>
          </div>
        )}
      </header>

      {overview?.warning && <Message>{overview.warning}</Message>}
      {overviewError && <Message tone="bad">{overviewError}</Message>}

      {overview ? (
        <>
          {/* Period & end-date controls */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-y py-2">
            <div role="group" aria-label="Rozsah období" className="flex flex-wrap gap-1">
              {SPANS.map((item) => (
                <Button
                  key={item.value}
                  size="sm"
                  variant={span === item.value ? "secondary" : "ghost"}
                  aria-pressed={span === item.value}
                  onClick={() => setSpan(item.value)}
                >
                  {item.label}
                </Button>
              ))}
              {worstGapDay && (
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => selectDay(worstGapDay.day)}
                >
                  Největší ztráta na vítěze ({worstGapDay.day.slice(5)})
                </Button>
              )}
            </div>
            <div className="flex items-center gap-1">
              <Button
                variant="outline"
                size="icon"
                aria-label="Předchozí konec období"
                disabled={endIdx <= 0}
                onClick={() => setEnd(availableDays[endIdx - 1])}
              >
                <ChevronLeft />
              </Button>
              <select
                aria-label="Konec období UTC"
                className="h-9 rounded-md border bg-card px-2 text-sm"
                value={selectedEnd && availableDays.includes(selectedEnd) ? selectedEnd : ""}
                onChange={(event) => setEnd(event.target.value)}
              >
                <option value="">Nejnovější · {latest}</option>
                {availableDays.toReversed().map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </select>
              <Button
                variant="outline"
                size="icon"
                aria-label="Další konec období"
                disabled={endIdx < 0 || endIdx >= availableDays.length - 1}
                onClick={() => setEnd(availableDays[endIdx + 1])}
              >
                <ChevronRight />
              </Button>
            </div>
          </div>

          <WindowSummarySection overview={overview} />

          {/* Charts */}
          <div className="grid gap-4 lg:grid-cols-2">
            <Panel
              title={`Kumulativní PnL (${overview.window.start} až ${overview.window.end})`}
              action={
                overview.cumulative_series.full_sell_cumulative && (
                  <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
                    <input
                      type="checkbox"
                      checked={showBenchLine}
                      onChange={(e) => setShowBenchLine(e.target.checked)}
                    />
                    Plný prodej
                  </label>
                )
              }
            >
              <EChart
                build={(palette) => teamsCumulativeOption(palette, overview.cumulative_series, showBenchLine)}
                height={250}
                deps={[overview.cumulative_series, showBenchLine]}
              />
            </Panel>
            <Panel title="Denní srovnání: My vs vítěz dne (EUR)">
              <EChart
                build={(palette) => teamsDailyCompareOption(palette, overview.daily)}
                height={250}
                deps={[overview.daily]}
              />
            </Panel>
          </div>

          {/* Per-day comparison table */}
          <DailyComparisonTable
            daily={overview.daily}
            selectedDay={effectiveDay}
            onSelectDay={selectDay}
          />

          {/* Per-day deep diff */}
          <section id="teams-day-detail" className="scroll-mt-24 space-y-4">
            {dayError && <Message tone="bad">{dayError}</Message>}
            {dayDetail ? (
              <DayDiffSection detail={dayDetail} onSelectDay={selectDay} />
            ) : !dayError ? (
              <Message>Načítám detail dne…</Message>
            ) : null}
          </section>

          {/* Period standings & strategy style */}
          <WindowStandingsTable
            teams={overview.teams}
            windowLabel={overview.window.span_label}
            onlyBeating={onlyBeatingPeriod}
            onToggleBeating={() => setOnlyBeatingPeriod((v) => !v)}
          />
        </>
      ) : !overviewError ? (
        <Message>Načítám srovnání týmů…</Message>
      ) : null}
    </div>
  );
}

function WindowSummarySection({ overview }: { overview: TeamsOverview }) {
  const { summary, window: win } = overview;
  const bench = summary.benchmarks;
  return (
    <section className="space-y-4">
      <dl className="grid grid-cols-2 gap-4 border-b pb-4 text-sm md:grid-cols-4">
        <div>
          <dt className="text-xs text-muted-foreground">Naše PnL ({win.span_label})</dt>
          <dd className={`mt-1 text-lg font-semibold tracking-tight tnum ${pnlClass(summary.our_pnl_eur)}`}>
            {eur(summary.our_pnl_eur)} EUR
          </dd>
          <dd className="text-xs text-muted-foreground">
            #{summary.our_window_rank} z {summary.total_teams} · medián {eur(summary.median_team_pnl_eur)} EUR
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Nejlepší tým v období</dt>
          <dd className="mt-1 text-lg font-semibold tracking-tight tnum">
            {summary.best_team_name}
          </dd>
          <dd className="text-xs text-muted-foreground">
            <span className={pnlClass(summary.best_team_pnl_eur)}>{eur(summary.best_team_pnl_eur)} EUR</span>
            {summary.best_gap_eur > 1 && (
              <> · <span className="text-bad">+{num(summary.best_gap_eur, 0)} EUR nad námi</span></>
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Bilance dní</dt>
          <dd className="mt-1 text-lg font-semibold tracking-tight tnum">
            {summary.days_beaten_by_any} / {win.days_count} porážek
          </dd>
          <dd className="text-xs text-muted-foreground">
            Vyhrané dny: {summary.days_we_won} · ziskové dny: {summary.days_positive_us}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Benchmarky období</dt>
          {bench ? (
            <>
              <dd className="mt-1 text-sm font-medium tnum">
                Prodej <span className={pnlClass(bench.full_sell_eur)}>{eur(bench.full_sell_eur)}</span> · Nákup{" "}
                <span className={pnlClass(bench.full_buy_eur)}>{eur(bench.full_buy_eur)}</span>
              </dd>
              <dd className="text-xs text-muted-foreground tnum">
                Oracle strop {eur(bench.oracle_eur)} EUR · bias {eur(bench.hourly_bias_eur)} EUR
              </dd>
            </>
          ) : (
            <dd className="mt-1 text-xs text-muted-foreground">Lokální live index chybí</dd>
          )}
        </div>
      </dl>

      {summary.insights.length > 0 && (
        <div className="grid gap-3 md:grid-cols-2">
          {summary.insights.map((ins, i) => (
            <div key={i} className={`rounded-md border border-l-4 bg-card/60 px-3.5 py-2.5 ${toneBorder(ins.tone)}`}>
              <div className="text-sm font-medium">{ins.title}</div>
              <p className="mt-0.5 text-xs text-muted-foreground">{ins.detail}</p>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function DailyComparisonTable({
  daily,
  selectedDay,
  onSelectDay,
}: {
  daily: TeamsDailyRow[];
  selectedDay?: string;
  onSelectDay: (day: string) => void;
}) {
  return (
    <Panel title="Den po dni: Naše PnL vs týmy, které vydělaly víc (klikni na den pro detail)">
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Den UTC</TableHead>
              <TableHead className="text-right">My (EUR)</TableHead>
              <TableHead className="text-right">Pořadí</TableHead>
              <TableHead>Vítěz dne</TableHead>
              <TableHead className="text-right">Ztráta na 1.</TableHead>
              <TableHead className="text-right">Lepších</TableHead>
              <TableHead>Režim / Styl</TableHead>
              <TableHead>Co bylo jiné</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {daily.toReversed().map((row) => {
              const isSelected = row.day === selectedDay;
              return (
                <TableRow
                  key={row.day}
                  data-state={isSelected ? "selected" : undefined}
                  className="cursor-pointer hover:bg-muted/60"
                  onClick={() => onSelectDay(row.day)}
                >
                  <TableCell className="font-mono whitespace-nowrap tnum">
                    <span className="font-medium">{row.day}</span>
                    {row.settled_hours > 0 && row.settled_hours < 24 && (
                      <span className="ml-1 text-[11px] text-muted-foreground">({row.settled_hours}h)</span>
                    )}
                  </TableCell>
                  <TableCell className={`text-right tnum whitespace-nowrap ${pnlClass(row.our_pnl_eur)}`}>
                    {eur(row.our_pnl_eur)}
                  </TableCell>
                  <TableCell className="text-right tnum whitespace-nowrap">#{row.our_day_rank}</TableCell>
                  <TableCell className="whitespace-nowrap">
                    <div className="font-medium">
                      {row.best_team_name}
                      {row.best_cluster_size > 1 && (
                        <span className="ml-1 rounded bg-muted px-1 py-0.5 text-[11px] text-muted-foreground">
                          ×{row.best_cluster_size}
                        </span>
                      )}
                    </div>
                    <div className={`text-xs tnum ${pnlClass(row.best_pnl_eur)}`}>{eur(row.best_pnl_eur)} EUR</div>
                  </TableCell>
                  <TableCell className={`text-right tnum whitespace-nowrap ${row.best_gap_eur > 1 ? "text-bad" : "text-good"}`}>
                    {row.best_gap_eur > 1 ? `−${num(row.best_gap_eur, 0)}` : "0"}
                  </TableCell>
                  <TableCell className="text-right tnum whitespace-nowrap">{row.beating_us_count}</TableCell>
                  <TableCell className="whitespace-nowrap text-xs">
                    <div>{REGIME_LABELS[row.regime]}</div>
                    <div className="text-muted-foreground">{row.best_style}</div>
                  </TableCell>
                  <TableCell className="max-w-xs text-xs text-muted-foreground">{row.diff_summary}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </div>
    </Panel>
  );
}

function DayDiffSection({
  detail,
  onSelectDay,
}: {
  detail: TeamsDayDetail;
  onSelectDay: (day: string) => void;
}) {
  const [onlyBetter, setOnlyBetter] = useState(true);
  const [onlyProblemHours, setOnlyProblemHours] = useState(false);

  const idx = detail.available_days.indexOf(detail.day);
  const prevDay = idx > 0 ? detail.available_days[idx - 1] : undefined;
  const nextDay = idx >= 0 && idx < detail.available_days.length - 1 ? detail.available_days[idx + 1] : undefined;

  const shownTeams = onlyBetter
    ? detail.teams.filter((t) => t.is_us || t.pnl_eur > detail.our_team.pnl_eur + 1)
    : detail.teams;

  const shownHours = onlyProblemHours
    ? detail.hours.filter((h) => h.status === "wrong_side" || (h.missed_vs_winner_proxy_eur ?? 0) > 50)
    : detail.hours;

  const bench = detail.benchmarks;
  const showImpliedMw = detail.regime === "one_sided_sell" || detail.regime === "one_sided_buy";

  return (
    <div className="space-y-4 rounded-xl border bg-card/40 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-lg font-semibold tracking-tight">
              Detail dne {detail.day} UTC
            </h2>
            <span className="rounded-md bg-muted px-2 py-0.5 text-xs font-medium">
              {detail.regime_label}
            </span>
            {detail.round_number != null && (
              <span className="text-xs text-muted-foreground">Kolo {detail.round_number}</span>
            )}
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            Limit {num(detail.cap_mw, 0)} MW · {detail.settled_hours}/24 vypořádaných hodin
            {detail.strategy ? ` · bot ${detail.strategy}` : ""}
            {detail.our_team.net_mwh != null && (
              <> · Naše pozice: net <b className="text-foreground">{num(detail.our_team.net_mwh, 0, true)} MWh</b> (nákup {detail.our_team.buy_hours}h / prodej {detail.our_team.sell_hours}h / ploché {detail.our_team.flat_hours}h · plnění {num(detail.our_team.fill_pct, 0)} %)</>
            )}
          </p>
        </div>
        <div className="flex items-center gap-1.5">
          <Button variant="outline" size="icon" disabled={!prevDay} aria-label="Předchozí den"
            onClick={() => prevDay && onSelectDay(prevDay)}>
            <ChevronLeft />
          </Button>
          <Button variant="outline" size="icon" disabled={!nextDay} aria-label="Další den"
            onClick={() => nextDay && onSelectDay(nextDay)}>
            <ChevronRight />
          </Button>
          <Button variant="outline" size="sm" asChild>
            <a href={href.day(detail.day)}>
              Analýza dne <ArrowUpRight className="ml-1 size-3.5" />
            </a>
          </Button>
        </div>
      </div>

      {/* Benchmarks strip */}
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-3 lg:grid-cols-6">
        <MiniMetric label={`My (#${detail.our_team.day_rank})`} value={`${eur(detail.our_team.pnl_eur)} EUR`} cls={pnlClass(detail.our_team.pnl_eur)} />
        <MiniMetric label={`Vítěz (${bench.best_team_name})`} value={`${eur(bench.best_team_pnl_eur)} EUR`} cls={pnlClass(bench.best_team_pnl_eur)} />
        <MiniMetric label="Plný prodej" value={bench.full_sell_eur != null ? `${eur(bench.full_sell_eur)} EUR` : "–"} cls={pnlClass(bench.full_sell_eur)} />
        <MiniMetric label="Plný nákup" value={bench.full_buy_eur != null ? `${eur(bench.full_buy_eur)} EUR` : "–"} cls={pnlClass(bench.full_buy_eur)} />
        <MiniMetric label="Hodinový bias" value={bench.hourly_bias_eur != null ? `${eur(bench.hourly_bias_eur)} EUR` : "–"} cls={pnlClass(bench.hourly_bias_eur)} />
        <MiniMetric label="Oracle strop" value={bench.oracle_eur != null ? `${eur(bench.oracle_eur)} EUR` : "–"} />
      </dl>

      {/* Structured diagnosis */}
      <div className="grid gap-3 md:grid-cols-2">
        {detail.diagnosis.map((item, i) => (
          <div key={i} className={`rounded-md border border-l-4 bg-background px-3.5 py-2.5 ${toneBorder(item.tone)}`}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="text-sm font-medium">{item.title}</span>
              {item.impact_eur != null && item.impact_eur > 1 && (
                <span className="shrink-0 text-xs font-semibold text-bad tnum">−{num(item.impact_eur, 0)} EUR</span>
              )}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">{item.detail}</p>
          </div>
        ))}
      </div>

      {/* Exact match clusters */}
      {detail.clusters.length > 0 && (
        <div className="rounded-md border bg-background px-3.5 py-2.5 text-xs">
          <div className="font-medium text-foreground">Shluky týmů se stejným PnL v tento den</div>
          <ul className="mt-1.5 space-y-1 text-muted-foreground">
            {detail.clusters.slice(0, 4).map((cl, i) => (
              <li key={i}>
                <span className={`font-medium tnum ${pnlClass(cl.pnl_eur)}`}>{eur(cl.pnl_eur)} EUR</span>{" "}
                ({cl.count}× · {cl.style}): <span className="text-foreground">{cl.teams.join(", ")}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* Hourly diff chart & table */}
      {detail.hours.length > 0 && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold">
              Hodinový rozdíl: My vs {detail.winner_proxy_label}
            </h3>
            <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={onlyProblemHours}
                onChange={(e) => setOnlyProblemHours(e.target.checked)}
              />
              Jen hodiny se ztrátou &gt; 50 EUR
            </label>
          </div>
          <EChart
            build={(palette) => teamsDayHourlyOption(palette, detail.hours, detail.winner_proxy_label)}
            height={210}
            deps={[detail.hours, detail.winner_proxy_label]}
          />
          <div className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>UTC</TableHead>
                  <TableHead className="text-right">Spread</TableHead>
                  <TableHead className="text-right">Naše MWh</TableHead>
                  <TableHead className="text-right">Naše PnL</TableHead>
                  <TableHead className="text-right">Vítězný vzorec</TableHead>
                  <TableHead className="text-right">Ušlý zisk</TableHead>
                  <TableHead>Stav</TableHead>
                  <TableHead>Hlavní fundament</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {shownHours.map((h) => {
                  const st = HOUR_STATUS[h.status];
                  return (
                    <TableRow key={h.delivery_utc}>
                      <TableCell className="font-mono tnum">{h.delivery_utc.slice(11, 16)}</TableCell>
                      <TableCell className={`text-right tnum ${pnlClass(h.spread_eur_mwh)}`}>{eur2(h.spread_eur_mwh)}</TableCell>
                      <TableCell className="text-right tnum">{num(h.our_net_mwh, 1, true)}</TableCell>
                      <TableCell className={`text-right tnum ${pnlClass(h.our_pnl_eur)}`}>{eur(h.our_pnl_eur)}</TableCell>
                      <TableCell className={`text-right tnum ${pnlClass(h.winner_proxy_pnl_eur)}`}>{eur(h.winner_proxy_pnl_eur)}</TableCell>
                      <TableCell className={`text-right tnum ${(h.missed_vs_winner_proxy_eur ?? 0) > 50 ? "text-bad font-medium" : "text-muted-foreground"}`}>
                        {h.missed_vs_winner_proxy_eur != null ? num(h.missed_vs_winner_proxy_eur, 0, true) : "–"}
                      </TableCell>
                      <TableCell className={`text-xs ${st.cls}`}>{st.label}</TableCell>
                      <TableCell className="text-xs text-muted-foreground">
                        {h.dominant_driver ? DRIVER_LABELS[h.dominant_driver] : "–"}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        </div>
      )}

      {/* Teams table for the selected day */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">
            Týmy v den {detail.day} ({bench.beating_us_count} nad námi)
          </h3>
          <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
            <input
              type="checkbox"
              checked={onlyBetter}
              onChange={(e) => setOnlyBetter(e.target.checked)}
            />
            Jen týmy nad námi (+ my)
          </label>
        </div>
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>#</TableHead>
                <TableHead>Tým</TableHead>
                <TableHead className="text-right">PnL dne (EUR)</TableHead>
                <TableHead className="text-right">Rozdíl vs my</TableHead>
                <TableHead className="text-right">% Oracle</TableHead>
                {showImpliedMw && <TableHead className="text-right">Impl. avg MW</TableHead>}
                <TableHead>Odhadnutý styl dne</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shownTeams.map((t) => (
                <TableRow key={t.team_id} className={t.is_us ? "bg-muted/70 font-medium" : undefined}>
                  <TableCell className="tnum">{t.day_rank}</TableCell>
                  <TableCell>
                    {t.team_name}
                    {t.is_us && <span className="ml-1.5 rounded bg-primary/15 px-1.5 py-0.5 text-[11px] text-primary">MY</span>}
                    {t.cluster_size > 1 && (
                      <span className="ml-1.5 rounded bg-muted px-1 py-0.5 text-[11px] text-muted-foreground">
                        ×{t.cluster_size}
                      </span>
                    )}
                  </TableCell>
                  <TableCell className={`text-right tnum ${pnlClass(t.pnl_eur)}`}>{eur(t.pnl_eur)}</TableCell>
                  <TableCell className={`text-right tnum ${t.is_us ? "text-muted-foreground" : t.gap_vs_us_eur > 0 ? "text-bad" : "text-good"}`}>
                    {t.is_us ? "–" : eur(t.gap_vs_us_eur)}
                  </TableCell>
                  <TableCell className="text-right tnum text-muted-foreground">
                    {t.oracle_capture_pct != null ? `${num(t.oracle_capture_pct, 0)} %` : "–"}
                  </TableCell>
                  {showImpliedMw && (
                    <TableCell className="text-right tnum text-muted-foreground">
                      {t.implied_avg_mw != null ? num(t.implied_avg_mw, 1, true) : "–"}
                    </TableCell>
                  )}
                  <TableCell className="text-xs text-muted-foreground">{t.inferred_style}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
}

function WindowStandingsTable({
  teams,
  windowLabel,
  onlyBeating,
  onToggleBeating,
}: {
  teams: TeamsStandingRow[];
  windowLabel: string;
  onlyBeating: boolean;
  onToggleBeating: () => void;
}) {
  const rows = onlyBeating ? teams.filter((t) => t.is_us || t.gap_vs_us_eur > 1) : teams;
  return (
    <Panel
      title={`Žebříček a styl týmů za období (${windowLabel})`}
      action={
        <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground">
          <input type="checkbox" checked={onlyBeating} onChange={onToggleBeating} />
          Jen týmy nad námi (+ my)
        </label>
      }
    >
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>#</TableHead>
              <TableHead>Tým</TableHead>
              <TableHead className="text-right">Období (EUR)</TableHead>
              <TableHead className="text-right">Vs my</TableHead>
              <TableHead className="text-right">Celkem (EUR)</TableHead>
              <TableHead className="text-right">Porazil nás</TableHead>
              <TableHead className="text-right">Korel. s námi</TableHead>
              <TableHead className="text-right">Sklon long/short</TableHead>
              <TableHead className="text-right">Trend / Smíšené</TableHead>
              <TableHead>Odhadnutý styl</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((t) => (
              <TableRow key={t.team_id} className={t.is_us ? "bg-muted/70 font-medium" : undefined}>
                <TableCell className="tnum">{t.window_rank}</TableCell>
                <TableCell className="whitespace-nowrap">
                  {t.team_name}
                  {t.is_us && <span className="ml-1.5 rounded bg-primary/15 px-1.5 py-0.5 text-[11px] text-primary">MY</span>}
                  <span className="ml-1.5 text-[11px] text-muted-foreground">(#{t.overall_rank})</span>
                </TableCell>
                <TableCell className={`text-right tnum whitespace-nowrap ${pnlClass(t.window_pnl_eur)}`}>
                  {eur(t.window_pnl_eur)}
                </TableCell>
                <TableCell className={`text-right tnum whitespace-nowrap ${t.is_us ? "text-muted-foreground" : t.gap_vs_us_eur > 0 ? "text-bad" : "text-good"}`}>
                  {t.is_us ? "–" : eur(t.gap_vs_us_eur)}
                </TableCell>
                <TableCell className="text-right tnum whitespace-nowrap text-muted-foreground">
                  {eur(t.overall_pnl_eur)}
                </TableCell>
                <TableCell className="text-right tnum whitespace-nowrap">
                  {t.is_us ? "–" : `${t.beat_us_days}d`}
                </TableCell>
                <TableCell className="text-right tnum whitespace-nowrap text-muted-foreground">
                  {t.corr_with_us != null ? num(t.corr_with_us, 2) : "–"}
                </TableCell>
                <TableCell className="text-right tnum whitespace-nowrap text-muted-foreground">
                  {t.corr_with_full_buy != null ? num(t.corr_with_full_buy, 2, true) : "–"}
                </TableCell>
                <TableCell className="text-right tnum whitespace-nowrap text-xs">
                  <span className={pnlClass(t.pnl_on_trend_days_eur)}>{eur(t.pnl_on_trend_days_eur)}</span>
                  <span className="text-muted-foreground"> / </span>
                  <span className={pnlClass(t.pnl_on_mixed_days_eur)}>{eur(t.pnl_on_mixed_days_eur)}</span>
                </TableCell>
                <TableCell className="text-xs text-muted-foreground">
                  <div>{t.style_tag}</div>
                  {(t.full_sell_days > 0 || t.full_buy_days > 0) && (
                    <div className="text-[11px]">
                      plný prodej {t.full_sell_days}× · nákup {t.full_buy_days}×
                    </div>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="mt-2 text-xs text-muted-foreground">
        Sklon long/short = korelace denního PnL týmu s benchmarkem „Plný nákup“ (+1 = systematicky long, −1 = systematicky short, kolem 0 = přepínání směru / selektivní strategie).
      </p>
    </Panel>
  );
}

function MiniMetric({ label, value, cls }: { label: string; value: string; cls?: string }) {
  return (
    <div className="rounded-md border bg-background px-3 py-2">
      <dt className="truncate text-[11px] text-muted-foreground">{label}</dt>
      <dd className={`mt-0.5 text-sm font-semibold tnum ${cls ?? ""}`}>{value}</dd>
    </div>
  );
}
