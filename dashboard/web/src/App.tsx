import { FlaskConical, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Message } from "@/components/common";
import { useRuns } from "@/lib/api";
import { ThemeContext, href, useRoute, useThemeState, type Route } from "@/lib/app-state";
import { cn } from "@/lib/utils";
import { ComparePage } from "@/pages/Compare";
import { DayAnalysisPage } from "@/pages/DayAnalysis";
import { MarketHistory } from "@/pages/MarketHistory";
import { OraclePartsPage } from "@/pages/OracleParts";
import { OwnPnlPage } from "@/pages/OwnPnl";
import { PuzzlesPage } from "@/pages/Puzzles";
import { Overview } from "@/pages/Overview";
import { RunDetailPage } from "@/pages/RunDetail";
import { TeamsPage } from "@/pages/Teams";
import { WeatherPage } from "@/pages/Weather";

export default function App() {
  const [theme, toggleTheme] = useThemeState();
  const route = useRoute();

  return (
    <ThemeContext.Provider value={theme}>
      <div className="min-h-screen">
        <header className="sticky top-0 z-10 border-b bg-background/80 backdrop-blur">
          <div className="mx-auto flex min-h-14 max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2 sm:px-6">
            <a href={href.market()} className="flex items-center gap-2 font-semibold tracking-tight">
              <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground">
                <FlaskConical className="size-4" />
              </span>
              Strategy Lab
            </a>
            <nav className="flex max-w-full gap-1 overflow-x-auto text-sm whitespace-nowrap">
              <NavLink to={href.pnl()} active={route.page === "pnl"}>Naše PnL</NavLink>
              <NavLink to={href.market()} active={route.page === "market"}>Trh</NavLink>
              <NavLink to={href.day()} active={route.page === "day"}>Analýza dne</NavLink>
              <NavLink to={href.teams()} active={route.page === "teams"}>Týmy</NavLink>
              <NavLink to={href.oracle()} active={route.page === "oracle"}>Oracle</NavLink>
              <NavLink to={href.weather()} active={route.page === "weather"}>Weather</NavLink>
              <NavLink to={href.overview()} active={route.page === "overview" || route.page === "run" || route.page === "compare"}>Testy strategií</NavLink>
              <NavLink to={href.puzzles()} active={route.page === "puzzles"}>Puzzles</NavLink>
            </nav>
            <Button className="ml-auto" variant="ghost" size="icon" onClick={toggleTheme} aria-label="Přepnout motiv">
              {theme === "dark" ? <Sun /> : <Moon />}
            </Button>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">
          {route.page === "market" ? <MarketHistory /> : route.page === "day" ?
            <DayAnalysisPage key={route.day ?? ""} day={route.day} /> : route.page === "teams" ?
            <TeamsPage day={route.day} /> : route.page === "oracle" ?
            <OraclePartsPage /> : route.page === "weather" ?
            <WeatherPage /> : route.page === "pnl" ?
            <OwnPnlPage /> : route.page === "puzzles" ?
            <PuzzlesPage id={route.id} /> : <RunsPage route={route} />}
        </main>
      </div>
    </ThemeContext.Provider>
  );
}

function RunsPage({ route }: { route: Route }) {
  const { data: runs, error } = useRuns();
  if (error) return <Message tone="bad">API nedostupné: {error}</Message>;
  if (!runs) return <Message>Načítám…</Message>;
  if (route.page === "run") return <RunDetailPage runId={route.runId} runs={runs} />;
  if (route.page === "compare") return <ComparePage a={route.a} b={route.b} runs={runs} />;
  return <Overview runs={runs} />;
}

function NavLink({ to, active, children }: { to: string; active: boolean; children: React.ReactNode }) {
  return (
    <a href={to} aria-current={active ? "page" : undefined} className={cn("rounded-md px-2.5 py-1.5 transition-colors", active ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground")}>
      {children}
    </a>
  );
}
