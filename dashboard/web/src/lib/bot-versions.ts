import { hourKey, type MarketBot } from "./market-bots";
import type { BotHour, MarketDay } from "./types";

export function deployedBotVersions(liveStrategies: Record<string, string>) {
  return [...new Set(Object.values(liveStrategies))].map((version) => ({
    version,
    id: `deployed:${version}`,
    name: `${version} · živě`,
  }));
}

export function deployedBot(days: MarketDay[], version: string): MarketBot {
  const hours = new Map<string, BotHour>();
  for (const { rows } of days) {
    for (const row of rows) {
      if (row.team_result?.strategy === version) hours.set(hourKey(row.delivery_utc), row.team_result);
    }
  }
  return { id: `deployed:${version}`, name: `${version} · živě`, hours };
}
