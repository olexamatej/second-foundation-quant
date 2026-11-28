import { useState, type ReactNode } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Message, Panel } from "@/components/common";
import { EChart } from "@/components/EChart";
import { marketOption, marketSeries, spreadProfileOption } from "@/components/charts";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useMarketDays, useMarketRange } from "@/lib/api";
import { href } from "@/lib/app-state";
import { deployedBot, deployedBotVersions } from "@/lib/bot-versions";
import { num } from "@/lib/format";
import { ORACLE_BOT_ID, TEAM_BOT_ID, dailyBotPnl, evalBotFromRange, evalBotId, hourKey, oracleBot, teamBot, type MarketBot } from "@/lib/market-bots";
import type { MarketDay, MarketHour, MarketSource } from "@/lib/types";
import { LiveReplays } from "./LiveReplays";
import { BotPeriodSummary, MarketBots, OracleBreakdownPanel, pnlClass } from "./MarketBots";

const sourceLabels = { live: "Živá data", archive: "Archiv bez týmů" };
const spans = [
  { days: 1, label: "1 den" },
  { days: 7, label: "7 dní" },
  { days: 14, label: "14 dní" },
  { days: 30, label: "30 dní" },
  { days: "all", label: "Celá historie" },
] as const;
type Span = (typeof spans)[number]["days"];
// Replays are capped server-side, so longer windows only show stored results.
const MAX_REPLAY_DAYS = 30;
const DAY_MS = 86_400_000;

export function MarketHistory() {
  const { data, error } = useMarketDays();
  const [selectedSource, setSource] = useState<MarketSource>();
  const [imports, setImports] = useState<MarketBot[]>([]);
  const [checked, setChecked] = useState(new Set([TEAM_BOT_ID]));
  const live = data?.live_days ?? [];
  const archive = data?.archive_days ?? [];
  const source = selectedSource ?? (live.length ? "live" : "archive");
  const availableDays = source === "live" ? live : archive;
  const liveStrategies = source === "live" ? data?.live_strategies ?? {} : {};
  const deployments = deployedBotVersions(liveStrategies);
  const evalBots = (data?.eval_bots ?? []).map(({ id, name }) => ({ id: evalBotId(id), name }));
  const selectedVersions = deployments.filter(({ id }) => checked.has(id)).map(({ version }) => version);
  const selectedEvalIds = (data?.eval_bots ?? []).filter(({ id }) => checked.has(evalBotId(id))).map(({ id }) => id);
  const deploymentEnd = Object.keys(liveStrategies).sort().at(-1);
  const selected = imports.filter(({ id }) => checked.has(id));
  function toggleBot(id: string) {
    setChecked((previous) => {
      const next = new Set(previous);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }
  function importBots(bots: MarketBot[]) {
    setImports((previous) => [...new Map([...previous, ...bots].map((bot) => [bot.id, bot])).values()]);
    setChecked((previous) => new Set([...previous, ...bots.map(({ id }) => id)]));
  }
  function selectDeployments() {
    setChecked((previous) => {
      const next = new Set(previous);
      next.delete(TEAM_BOT_ID);
      for (const { id } of deployments) next.add(id);
      return next;
    });
  }

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Trh</h1>
          <p className="mt-1 text-sm text-muted-foreground">Ceny a výsledky botů podle času dodávky v UTC</p>
        </div>
        {data && (
          <div role="group" aria-label="Zdroj dat" className="flex gap-1">
            {(["live", "archive"] as const).map((value) => (
              <Button key={value} variant={source === value ? "secondary" : "ghost"}
                aria-pressed={source === value} disabled={!(value === "live" ? live.length : archive.length)}
                onClick={() => setSource(value)}>
                {sourceLabels[value]}
              </Button>
            ))}
          </div>
        )}
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {availableDays.length ? (
        <MarketPeriod key={source} source={source} availableDays={availableDays}
          latestSettled={source === "live" ? data?.latest_settled : undefined}
          bots={selected} showTeam={source === "live" && checked.has(TEAM_BOT_ID)}
          showOracle={checked.has(ORACLE_BOT_ID)}
          deploymentEnd={deploymentEnd} onDeployments={selectDeployments}
          onReplayShow={importBots}
          selectedVersions={selectedVersions}
          selectedEvalIds={selectedEvalIds}
          botControls={<MarketBots source={source} deployed={deployments} evaluated={evalBots} imports={imports}
            checked={checked} onToggle={toggleBot} onImport={importBots} />} />
      ) : data ? (
        <Message>Čekám na data trhu.</Message>
      ) : !error && (
        <Message>Načítám data trhu…</Message>
      )}
    </div>
  );
}

function MarketPeriod({
  source, availableDays, latestSettled, bots, showTeam, showOracle, botControls, selectedVersions, selectedEvalIds, deploymentEnd, onDeployments, onReplayShow,
}: {
  source: MarketSource; availableDays: string[]; latestSettled?: string | null; bots: MarketBot[]; showTeam: boolean; showOracle: boolean; botControls: ReactNode;
  selectedVersions: string[]; selectedEvalIds: string[]; deploymentEnd?: string; onDeployments: () => void;
  onReplayShow: (bots: MarketBot[]) => void;
}) {
  const [span, setSpan] = useState<Span>(source === "live" ? 1 : 7);
  const [selectedEnd, setEnd] = useState("");
  const latest = latestSettled ?? availableDays.at(-1)!;
  const pinnedEnd = availableDays.includes(selectedEnd) ? selectedEnd : "";
  const end = pinnedEnd || latest;
  const index = availableDays.indexOf(end);
  // "all" covers every calendar day from the first available one up to the selected end.
  const days = span === "all" ? (Date.parse(end) - Date.parse(availableDays[0])) / DAY_MS + 1 : span;
  const followLive = () => {
    setEnd("");
    setSpan(1);
  };

  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 border-y py-2">
        <div role="group" aria-label="Rozsah" className="flex flex-wrap gap-1">
          {spans.map(({ days, label }) => (
            <Button key={days} size="sm" variant={span === days ? "secondary" : "ghost"}
              aria-pressed={span === days} onClick={() => setSpan(days)}>{label}</Button>
          ))}
          {deploymentEnd && (
            <Button size="sm" variant="outline" onClick={() => {
              setEnd(deploymentEnd);
              setSpan(14);
              onDeployments();
            }}>Dny nasazení</Button>
          )}
        </div>
        <div className="flex items-center gap-1">
          {source === "live" && (
            <Button size="sm" variant={pinnedEnd ? "outline" : "secondary"} onClick={followLive}>
              {pinnedEnd ? "Zpět na živý den" : "Sledovat živý den"}
            </Button>
          )}
          <Button variant="outline" size="icon" aria-label="Předchozí datum" disabled={index <= 0} onClick={() => setEnd(availableDays[index - 1])}>
            <ChevronLeft />
          </Button>
          <select aria-label={span === 1 ? "Den dodávky UTC" : "Konec období UTC"}
            className="h-9 rounded-md border bg-card px-2 text-sm" value={pinnedEnd}
            onChange={(event) => setEnd(event.target.value)}>
            <option value="">{source === "live" ? "Poslední vypořádaný" : "Nejnovější"} · {latest}</option>
            {availableDays.toReversed().map((day) => <option key={day} value={day}>{day}</option>)}
          </select>
          <Button variant="outline" size="icon" aria-label="Další datum" disabled={index === availableDays.length - 1} onClick={() => setEnd(availableDays[index + 1])}>
            <ChevronRight />
          </Button>
        </div>
      </div>
      {botControls}
      <MarketWindow source={source} end={end} span={days} bots={bots}
        onReplayShow={onReplayShow} onFollowLive={followLive} latest={latest}
        showTeam={showTeam} showOracle={showOracle} selectedVersions={selectedVersions} selectedEvalIds={selectedEvalIds} />
    </>
  );
}

function MarketWindow({ source, end, span, bots, showTeam, showOracle, selectedVersions, selectedEvalIds, onReplayShow, onFollowLive, latest }: {
  source: MarketSource; end: string; span: number; bots: MarketBot[]; showTeam: boolean; showOracle: boolean;
  selectedVersions: string[]; selectedEvalIds: string[];
  onReplayShow: (bots: MarketBot[]) => void; onFollowLive: () => void; latest: string;
}) {
  // While a moved window (a newly settled day, another span) loads, the previous one stays on screen, dimmed.
  const { data, error, stale } = useMarketRange(source, end, span);
  // An opened day belongs to the window it was opened in; moving the window closes it.
  const windowKey = `${span}/${end}`;
  const [detail, setDetail] = useState<{ window: string; day: string }>();
  if (!data) return error ? <Message tone="bad">{error}</Message> : <Message>Načítám data období…</Message>;
  const frame = `space-y-5 transition-opacity ${stale ? "opacity-60" : ""}`;

  const evalSet = new Set(selectedEvalIds);
  const evaluated = (data.eval_bots ?? [])
    .filter(({ id }) => evalSet.has(id))
    .map(evalBotFromRange);
  const builtins = [
    ...selectedVersions.map((version) => deployedBot(data.days, version)),
    ...(showTeam ? [teamBot(data.days)] : []),
    ...evaluated,
    ...(showOracle ? [oracleBot(data.days)] : []),
  ];
  const activeBots = [...builtins, ...bots];
  const selected = detail?.window === windowKey ? data.days.find(({ day }) => day === detail.day) : undefined;
  // Read the shape from the data, not the props, so a stale window renders as what it is.
  const singleDay = data.days.length === 1;
  if (selected || singleDay) {
    const day = selected ?? data.days[0];
    return (
      <div className={frame} aria-busy={stale}>
        {error && <Message tone="bad">{error}</Message>}
        {selected && <Button variant="outline" onClick={() => setDetail(undefined)}><ChevronLeft /> Zpět na období</Button>}
        {source === "live" && day.rows.length > 0 && (
          <a href={href.day(day.day)} className="inline-flex text-sm font-medium text-accent-line hover:underline">
            Otevřít analýzu dne {day.day}
          </a>
        )}
        {source === "live" && day.day !== latest && (
          <Button size="sm" variant="ghost" onClick={() => {
            setDetail(undefined);
            onFollowLive();
          }}>Poslední vypořádaný den · {latest}</Button>
        )}
        {source === "live" && <LiveReplays key={day.day} end={day.day} span={1} onShow={onReplayShow} />}
        {!!activeBots.length && <BotPeriodSummary bots={activeBots} days={[day]} />}
        {showOracle && singleDay && <OracleBreakdownPanel summary={data.oracle_summary} />}
        <DeliveryDay day={day} source={source} bots={activeBots} />
      </div>
    );
  }

  const rows = data.days.flatMap((day) => day.rows);
  if (!rows.length && !activeBots.length) return <Message>Pro toto období nejsou dostupná žádná data.</Message>;
  const spread = values(rows, "spread_eur_mwh");
  const profile = Array.from({ length: 24 }, (_, hour) => {
    const observed = values(rows.filter((row) => Number(row.delivery_utc.slice(11, 13)) === hour), "spread_eur_mwh");
    return { mean: average(observed), count: observed.length };
  });
  const first = data.days[0].day;
  const last = data.days.at(-1)!.day;
  return (
    <div className={frame} aria-busy={stale}>
      {error && <Message tone="bad">{error}</Message>}
      {source === "live" && span <= MAX_REPLAY_DAYS && <LiveReplays end={end} span={span} onShow={onReplayShow} />}
      <div className="grid grid-cols-2 gap-x-5 gap-y-3 sm:grid-cols-4">
        <MarketMetric label="Období UTC" value={`${first} – ${last}`} />
        <MarketMetric label="Hodiny s oběma cenami" value={`${spread.length} / ${data.days.length * 24}`} />
        <MarketMetric label="Průměrný rozdíl cen (EUR/MWh)" value={num(average(spread), 2, true)} />
        <MarketMetric label="Průměrná velikost rozdílu (EUR/MWh)" value={num(average(spread.map(Math.abs)))} />
      </div>
      {!!activeBots.length && <BotPeriodSummary bots={activeBots} days={data.days} />}
      <Timeline days={data.days} bots={activeBots} subtitle="Hodinové hodnoty · Posuvník přibližuje všechny grafy současně." />
      <Panel title="Rozdíl cen podle hodiny dodávky" subtitle="Cena vypořádání minus cena aukce, zprůměrovaná pro danou hodinu napříč vybranými dny.">
        <EChart build={(p) => spreadProfileOption(p, profile)} height={220} deps={[data]} />
      </Panel>
      <DailySummary days={data.days} bots={activeBots} onOpen={(day) => {
        setDetail({ window: windowKey, day });
        document.getElementById("market-timeline")?.scrollIntoView({ block: "start" });
      }} />
      {showOracle && <OracleBreakdownPanel summary={data.oracle_summary} />}
    </div>
  );
}

function MarketMetric({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 text-sm font-semibold tnum">{value}</div>
    </div>
  );
}

function Timeline({ days, subtitle, bots }: { days: MarketDay[]; subtitle: string; bots: MarketBot[] }) {
  return (
    <div id="market-timeline" className="scroll-mt-28">
      <Panel title="Ceny, objem a výsledky" subtitle={subtitle}>
        <div className="flex flex-wrap gap-x-4 gap-y-1 px-2 pt-2 text-xs text-muted-foreground">
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-accent-line" />Denní aukce</span>
          <span className="flex items-center gap-1.5"><span className="h-0.5 w-3 bg-good" />Vypořádání</span>
        </div>
        <EChart key={JSON.stringify(bots.map(({ id }) => id))} build={(p) => marketOption(p, days, bots)}
          height={(days.length > 1 ? 430 : 398) + (bots.length ? 115 : 0)} deps={[days, bots]} preserveZoom />
      </Panel>
    </div>
  );
}

function values(rows: MarketHour[], key: typeof marketSeries[number]["key"]): number[] {
  return rows.flatMap((row) => row[key] ?? []);
}

function average(values: number[]): number | null {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : null;
}

function DailySummary({ days, bots, onOpen }: { days: MarketDay[]; bots: MarketBot[]; onOpen: (day: string) => void }) {
  return (
    <Panel title="Denní přehled" subtitle="Ceny a jejich rozdíly v EUR/MWh, objem v MW. Výsledky botů jsou součtem dostupných hodin. Kliknutím na datum otevřete hodinový detail.">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Dodávka (UTC)</TableHead>
            <TableHead className="text-right">Hodiny s oběma cenami</TableHead>
            <TableHead className="text-right">Prům. aukce</TableHead>
            <TableHead className="text-right">Prům. vypořádání</TableHead>
            <TableHead className="text-right">Prům. rozdíl cen</TableHead>
            <TableHead className="text-right">Min / max rozdíl</TableHead>
            <TableHead className="text-right">Prům. objem</TableHead>
            <BotHeaders bots={bots} />
          </TableRow>
        </TableHeader>
        <TableBody>
          {days.toReversed().map(({ day, rows }) => {
            const spread = values(rows, "spread_eur_mwh");
            const botPnl = bots.map((bot) => dailyBotPnl(bot, day));
            return (
              <TableRow key={day}>
                <TableCell className="font-mono tnum">
                  {rows.length || botPnl.some((value) => value !== null) ? (
                    <Button className="h-auto px-0 font-mono" variant="link" onClick={() => onOpen(day)}>{day}</Button>
                  ) : day}
                </TableCell>
                <TableCell className="text-right font-mono tnum">{spread.length} / 24</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "day_ahead_price_eur_mwh")))}</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "realised_price_eur_mwh")))}</TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(spread), 2, true)}</TableCell>
                <TableCell className="text-right font-mono tnum">
                  {spread.length ? `${num(Math.min(...spread), 2, true)} / ${num(Math.max(...spread), 2, true)}` : "–"}
                </TableCell>
                <TableCell className="text-right font-mono tnum">{num(average(values(rows, "day_ahead_volume_mw")), 0)}</TableCell>
                {bots.map((bot, index) => <BotCell key={bot.id} pnl={botPnl[index]} />)}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </Panel>
  );
}

function DeliveryDay({ day, source, bots }: { day: MarketDay; source: MarketSource; bots: MarketBot[] }) {
  if (!day.rows.length && bots.every((bot) => dailyBotPnl(bot, day.day) === null)) {
    return <Message>Pro tento den nejsou dostupná žádná data.</Message>;
  }
  const market = new Map(day.rows.map((row) => [hourKey(row.delivery_utc), row]));

  return (
    <>
      <Timeline days={[day]} bots={bots} subtitle={`${day.day} UTC · ${sourceLabels[source]}`} />
      <Panel title="Hodinové hodnoty" subtitle="Pomlčka označuje chybějící hodnotu.">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Dodávka (UTC)</TableHead>
              {marketSeries.map(({ key, label, unit }) => <TableHead key={key} className="text-right">{label} ({unit})</TableHead>)}
              <BotHeaders bots={bots} />
            </TableRow>
          </TableHeader>
          <TableBody>
            {Array.from({ length: 24 }, (_, index) => {
              const hour = `${String(index).padStart(2, "0")}:00`;
              const time = `${day.day} ${hour}`;
              const row = market.get(time);
              return (
                <TableRow key={time}>
                  <TableCell className="font-mono tnum">{hour}</TableCell>
                  {marketSeries.map(({ key }) => <TableCell key={key} className="text-right font-mono tnum">{num(row?.[key])}</TableCell>)}
                  {bots.map((bot) => {
                    const result = bot.hours.get(time);
                    return <BotCell key={bot.id} pnl={result?.pnl_eur ?? null} energy={result?.net_energy_mwh} />;
                  })}
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Panel>
    </>
  );
}

function BotHeaders({ bots }: { bots: MarketBot[] }) {
  return bots.map((bot) => <TableHead key={bot.id} className="text-right">{bot.name} · výsledek (EUR)</TableHead>);
}

function BotCell({ pnl, energy }: { pnl: number | null; energy?: number | null }) {
  return (
    <TableCell className="text-right font-mono tnum">
      <span className={pnlClass(pnl)}>{num(pnl, 2, true)}</span>
      {energy != null && <span className="block text-xs text-muted-foreground">{num(energy, 1, true)} MWh</span>}
    </TableCell>
  );
}
