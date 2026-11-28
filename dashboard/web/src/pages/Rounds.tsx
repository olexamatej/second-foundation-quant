import { useEffect, useState, type ReactNode } from "react";
import { Message, Panel, Pill } from "@/components/common";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { href } from "@/lib/app-state";
import { useRoundDetail, useRoundFeed } from "@/lib/api";
import { num } from "@/lib/format";
import type { RoundDetail } from "@/lib/types";

const BOOK_SOURCE = {
  index: "Kniha objednávek z burzy",
  receipt: "Potvrzení burzy v logu bota",
  results: "Výsledky týmu z burzy",
};

function utc(value?: string | null) {
  return value ? `${value.slice(0, 10)} ${value.slice(11, 19)} UTC` : "–";
}

export function RoundsPage({ roundId }: { roundId: string | null }) {
  const { data, error } = useRoundFeed();
  const current = data?.current?.round;
  const rounds = data?.rounds ?? [];
  const selected = roundId ?? current?.id ?? rounds[0]?.id;
  const currentIsSelected = selected != null && current?.id === selected;
  const listed = rounds.some((round) => round.id === selected);

  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Kola</h1>
          {data?.current && (
            <p className="mt-1 text-sm text-muted-foreground">Stav burzy ověřen {utc(data.current.observed_utc)}</p>
          )}
        </div>
        {selected && (
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Kolo"
              className="h-9 rounded-md border bg-card px-2 text-sm"
              value={selected}
              onChange={(event) => { window.location.hash = href.rounds(event.target.value); }}
            >
              {!listed && <option value={selected}>{selected}</option>}
              {rounds.map((round) => (
                <option key={round.id} value={round.id}>
                  {round.day ?? "Den dodávky čeká"} · {round.id.slice(0, 8)}
                  {round.id === current?.id ? " · aktuální" : ""}{round.voided ? " · zrušeno" : ""}
                </option>
              ))}
            </select>
            <Button asChild variant={roundId ? "outline" : "secondary"}>
              <a href={href.rounds()} aria-current={roundId === null ? "true" : undefined}>Sledovat aktuální kolo</a>
            </Button>
          </div>
        )}
      </header>
      {error && <Message tone="bad">{error}</Message>}
      {selected ? <Round key={selected} id={selected} current={currentIsSelected} /> : data
        ? <Message>Čekám na první kolo z indexeru nebo logu bota.</Message>
        : !error && <Message>Načítám kola…</Message>}
    </div>
  );
}

function Round({ id, current }: { id: string; current: boolean }) {
  const { data, error } = useRoundDetail(id);
  if (!data) return error ? <Message tone="bad">{error}</Message> : <Message>Načítám kolo…</Message>;
  const { book, status, results, bot } = data;

  return (
    <>
      {error && <Message tone="bad">{error}</Message>}
      <Panel
        title={data.day ? `Den dodávky ${data.day}` : "Detail kola"}
        subtitle={<span className="break-all font-mono">{data.id}</span>}
        action={<RoundState data={data} current={current} />}
      >
        <div className="grid gap-x-6 gap-y-3 px-2 pb-1 pt-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
          <Fact label="Uzávěrka objednávek">{utc(status?.submission_deadline)}</Fact>
          <Fact label="Přijato burzou">{utc(book?.accepted_at)}</Fact>
          <Fact label={results && !results.complete ? "Zveřejněné PnL (EUR)" : "PnL kola (EUR)"}>{num(results?.pnl_eur, 2, true)}</Fact>
          <Fact label="Zobchodováno (MWh)">{num(results?.traded_mwh)}</Fact>
        </div>
        {data.superseded && <p className="px-2 pt-3 text-sm text-muted-foreground">Čekám na výsledky po revizi historie burzy.</p>}
        {bot && (
          <div className="mt-3 border-t px-2 pt-3 text-xs text-muted-foreground">
            Poslední běh bota {utc(bot.utc)}{bot.decide_s != null && ` · výpočet ${num(bot.decide_s)} s`}
            {bot.feeds && ` · předpovědi / odstávky ${bot.feeds}`}
            {bot.error && <p className="mt-1 break-words text-warn">{bot.error}</p>}
          </div>
        )}
      </Panel>
      <OrderBook book={book} />
      <HourlyResults release={data.release} />
      {data.brief && (
        <Panel title="Podklady před uzávěrkou" subtitle={`Zachyceno ${utc(data.brief_seen_utc)}`}>
          <RawDetails label="Otevřít zadání kola" payload={data.brief} />
        </Panel>
      )}
    </>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="mt-1 font-mono tnum">{children}</div>
    </div>
  );
}

function RoundState({ data, current }: { data: RoundDetail; current: boolean }) {
  const [now, setNow] = useState(Date.now);
  const deadline = data.status?.submission_deadline;
  const open = current && data.status?.state === "open" && !!deadline;
  useEffect(() => {
    if (!open) return;
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [open]);
  const remaining = deadline ? Math.ceil((Date.parse(deadline) - now) / 1000) : 0;
  if (data.voided) return <Pill tone="bad">Zrušeno</Pill>;
  if (open && remaining > 0) return <Pill tone="good">Otevřeno · {remaining} s</Pill>;
  if (data.release?.complete || data.results?.complete) return <Pill tone="good">Vypořádáno</Pill>;
  if (data.release || data.results) return <Pill tone="warn">Průběžné výsledky</Pill>;
  if ((deadline && remaining <= 0) || data.status?.closed_at || data.status?.state === "closed") return <Pill>Uzavřeno</Pill>;
  return null;
}

function OrderBook({ book }: { book: RoundDetail["book"] }) {
  const orders = book?.orders;
  const source = book && `${BOOK_SOURCE[book.source]}${book.observed_utc ? ` · ověřeno ${utc(book.observed_utc)}` : ""}`;
  return (
    <Panel title="Naše objednávky" subtitle={source} action={book && <Pill>Revize {book.revision}</Pill>}>
      {book?.strategy_fingerprint && <p className="px-2 pt-2 text-xs text-muted-foreground">Otisk strategie <code>{book.strategy_fingerprint}</code></p>}
      {orders?.length ? (
        <Table>
          <TableHeader>
            <TableRow>
              {["Dodávka (UTC)", "Směr", "Limit (EUR/MWh)", "Objem (MW)", "Plnění (MW)", "Aukce (EUR/MWh)", "Vypořádání (EUR/MWh)", "PnL (EUR)"].map((label) => <TableHead key={label}>{label}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {orders.map((order, index) => (
              <TableRow key={index} className="font-mono tnum">
                <TableCell>{order.delivery_utc.slice(11, 16)}</TableCell>
                <TableCell className={order.side === "buy" ? "text-good" : "text-warn"}>{order.side === "buy" ? "Nákup" : "Prodej"}</TableCell>
                {[order.price_eur_mwh, order.volume_mw, order.filled, order.da, order.realised, order.pnl].map((value, cell) => (
                  <TableCell key={cell} className="text-right">{num(value, 2, cell === 5)}</TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      ) : (
        <p className="px-2 py-3 text-sm text-muted-foreground">
          {!book ? "Čekám na knihu objednávek." : orders == null ? "Položky této revize zatím nejsou k dispozici."
            : book.revision === 0 ? "Zatím bez přijatých objednávek." : "Přijatá kniha je prázdná."}
        </p>
      )}
    </Panel>
  );
}

function HourlyResults({ release }: { release: RoundDetail["release"] }) {
  if (!release) return null;
  const market = new Map(release.market.map((row) => [row.delivery_start, row]));
  const own = new Map(release.own_results.map((row) => [row.delivery_start, row]));
  const hours = [...new Set([...market.keys(), ...own.keys()])].sort();
  return (
    <Panel title="Hodinové výsledky" subtitle={`Zachyceno ${utc(release.seen_utc)}`}>
      {hours.length > 0 && (
        <Table>
          <TableHeader>
            <TableRow>
              {["Dodávka (UTC)", "Aukce (EUR/MWh)", "Vypořádání (EUR/MWh)", "Objem trhu (MW)", "Naše pozice (MWh)", "Naše PnL (EUR)"].map((label) => <TableHead key={label}>{label}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {hours.map((hour) => {
              const price = market.get(hour);
              const team = own.get(hour);
              return (
                <TableRow key={hour} className="font-mono tnum">
                  <TableCell>{hour.slice(11, 16)}</TableCell>
                  <TableCell className="text-right">{num(price?.day_ahead_price_eur_mwh)}</TableCell>
                  <TableCell className="text-right">{num(price?.realised_available ? price.settlement_price_eur_mwh : null)}</TableCell>
                  <TableCell className="text-right">{num(price?.day_ahead_volume_mw)}</TableCell>
                  <TableCell className="text-right">{num(team?.net_energy_mwh, 2, true)}</TableCell>
                  <TableCell className="text-right">{num(team?.pnl_available ? team.pnl_eur : null, 2, true)}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}
      {!!release.outlook?.length && <RawDetails label="Výhled" payload={release.outlook} />}
      {!!release.realised_fundamentals?.length && <RawDetails label="Skutečné fundamenty" payload={release.realised_fundamentals} />}
    </Panel>
  );
}

function RawDetails({ label, payload }: { label: string; payload: unknown }) {
  return (
    <details className="mx-2 mt-2 rounded-md border p-2 text-sm">
      <summary className="cursor-pointer">{label}</summary>
      <pre className="mt-2 max-h-80 overflow-auto rounded bg-muted p-3 text-xs">{JSON.stringify(payload, null, 2)}</pre>
    </details>
  );
}
