import type { BotHour, EvalBotRange, MarketDay } from "./types";

export interface MarketBot {
  id: string;
  name: string;
  hours: Map<string, BotHour>;
}

export const TEAM_BOT_ID = "team";
export const ORACLE_BOT_ID = "oracle";
export const ORACLE_BOT_NAME = "Oracle · teoretické maximum";

export function hourKey(timestamp: string): string {
  return timestamp.slice(0, 16).replace("T", " ");
}

export function teamBot(days: MarketDay[]): MarketBot {
  const hours = new Map<string, BotHour>();
  for (const { rows } of days) {
    for (const row of rows) {
      if (row.team_result) hours.set(hourKey(row.delivery_utc), row.team_result);
    }
  }
  return { id: TEAM_BOT_ID, name: "Náš tým · živě", hours };
}

export function evalBotId(id: string): string {
  return `eval:${id}`;
}

export function evalBotFromRange(item: EvalBotRange): MarketBot {
  const hours = new Map<string, BotHour>();
  for (const row of item.hours) {
    if (typeof row?.delivery_utc === "string" && Number.isFinite(row?.pnl_eur)) {
      hours.set(hourKey(row.delivery_utc), {
        pnl_eur: row.pnl_eur,
        net_energy_mwh: row.net_energy_mwh ?? null,
      });
    }
  }
  return { id: evalBotId(item.id), name: item.name, hours };
}

export function oracleBot(days: MarketDay[]): MarketBot {
  const hours = new Map<string, BotHour>();
  for (const { rows } of days) {
    for (const row of rows) {
      if (row.oracle_result) hours.set(hourKey(row.delivery_utc), row.oracle_result);
    }
  }
  return { id: ORACLE_BOT_ID, name: ORACLE_BOT_NAME, hours };
}

export function parseMarketBot(content: string): MarketBot {
  const raw = JSON.parse(content);
  const name = typeof raw?.name === "string" ? raw.name.trim() : "";
  if (!name || name.length > 80 || !Array.isArray(raw?.hours) || raw.hours.length === 0) {
    throw new Error("Soubor musí obsahovat název name a neprázdný seznam hours.");
  }
  const hours = new Map<string, BotHour>();
  for (const row of raw.hours) {
    const utc = row?.delivery_utc;
    const pnl = row?.pnl_eur;
    const energy = row?.net_energy_mwh;
    if (typeof utc !== "string" || !/^\d{4}-\d{2}-\d{2}T\d{2}:00:00(?:\.0{1,6})?(?:Z|\+00:00)$/.test(utc)
      || !Number.isFinite(pnl) || (energy != null && !Number.isFinite(energy))) {
      throw new Error("Každá hodina musí mít delivery_utc v UTC a číselné pnl_eur.");
    }
    const canonical = new Date(utc).toISOString();
    const key = hourKey(utc);
    if (key !== hourKey(canonical) || hours.has(key)) {
      throw new Error(`Neplatná nebo duplicitní hodina: ${utc}`);
    }
    hours.set(key, { pnl_eur: pnl, net_energy_mwh: energy });
  }
  return { id: `file:${name}`, name, hours };
}

export function dailyBotPnl(bot: MarketBot, day: string): number | null {
  let total: number | null = null;
  for (let hour = 0; hour < 24; hour++) {
    const result = bot.hours.get(`${day} ${String(hour).padStart(2, "0")}:00`);
    if (result) total = (total ?? 0) + result.pnl_eur;
  }
  return total;
}
