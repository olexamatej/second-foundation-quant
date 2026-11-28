import { FlaskConical, Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Message } from "@/components/common";
import { useRuns } from "@/lib/api";
import { ThemeContext, href, useRoute, useThemeState } from "@/lib/app-state";
import { cn } from "@/lib/utils";
import { ComparePage } from "@/pages/Compare";
import { Overview } from "@/pages/Overview";
import { RunDetailPage } from "@/pages/RunDetail";

export default function App() {
  const [theme, toggleTheme] = useThemeState();
  const route = useRoute();
  const { data: runs, error } = useRuns();

  return (
    <ThemeContext.Provider value={theme}>
      <div className="min-h-screen">
        <header className="sticky top-0 z-10 border-b bg-background/80 backdrop-blur">
          <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-6">
            <a href={href.overview()} className="flex items-center gap-2 font-semibold tracking-tight">
              <span className="grid size-7 place-items-center rounded-lg bg-primary text-primary-foreground">
                <FlaskConical className="size-4" />
              </span>
              Strategy Lab
            </a>
            <nav className="flex gap-1 text-sm">
              <NavLink to={href.overview()} active={route.page !== "compare"}>Přehled</NavLink>
              <NavLink to={href.compare()} active={route.page === "compare"}>Srovnání</NavLink>
            </nav>
            <span className="ml-auto hidden text-xs text-muted-foreground sm:block">jen čtení · dev detail, select souhrn, holdout skrytý</span>
            <Button variant="ghost" size="icon" onClick={toggleTheme} aria-label="Přepnout motiv">
              {theme === "dark" ? <Sun /> : <Moon />}
            </Button>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-6 py-8">
          {error ? (
            <Message tone="bad">API nedostupné: {error}</Message>
          ) : !runs ? (
            <Message>Načítám…</Message>
          ) : route.page === "run" ? (
            <RunDetailPage runId={route.runId} runs={runs} />
          ) : route.page === "compare" ? (
            <ComparePage a={route.a} b={route.b} runs={runs} />
          ) : (
            <Overview runs={runs} />
          )}
        </main>
      </div>
    </ThemeContext.Provider>
  );
}

function NavLink({ to, active, children }: { to: string; active: boolean; children: React.ReactNode }) {
  return (
    <a href={to} className={cn("rounded-md px-2.5 py-1.5 transition-colors", active ? "bg-muted font-medium text-foreground" : "text-muted-foreground hover:text-foreground")}>
      {children}
    </a>
  );
}
