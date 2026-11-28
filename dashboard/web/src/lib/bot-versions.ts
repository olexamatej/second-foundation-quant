import { teamBot, type MarketBot } from "./market-bots";
import type { MarketDay } from "./types";

export function deployedBotVersions(liveStrategies: Record<string, string>) {
  return [...new Set(Object.values(liveStrategies))].map((version) => ({
    version,
    id: `deployed:${version}`,
    name: `${version} · živě`,
  }));
}

export function deployedBot(days: MarketDay[], version: string, liveStrategies: Record<string, string>): MarketBot {
  const own = teamBot(days.filter(({ day }) => liveStrategies[day] === version));
  return { ...own, id: `deployed:${version}`, name: `${version} · živě` };
}
