import { createContext, useContext, useEffect, useLayoutEffect, useState } from "react";

// ---- theme: light / dark, remembered per browser, system default
export type Theme = "light" | "dark";

function initialTheme(): Theme {
  try {
    const saved = localStorage.getItem("strategy-lab-theme");
    if (saved === "light" || saved === "dark") return saved;
  } catch {
    /* storage unavailable */
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function useThemeState(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  // Layout effect: the class must be set before charts (passive effects) read CSS tokens.
  useLayoutEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("strategy-lab-theme", theme);
    } catch {
      /* storage unavailable */
    }
  }, [theme]);
  return [theme, () => setTheme((t) => (t === "dark" ? "light" : "dark"))];
}

export const ThemeContext = createContext<Theme>("light");
export const useTheme = () => useContext(ThemeContext);

// ---- hash routing: #/market  ·  #/day/<date>  ·  #/teams/<date>  ·  #/oracle  ·  #/weather  ·  #/pnl  ·  #/puzzles/<id>  ·  #/  ·  #/run/<id>  ·  #/compare/<baseline>/<candidate>
export type Route =
  | { page: "market" }
  | { page: "day"; day?: string }
  | { page: "teams"; day?: string }
  | { page: "oracle" }
  | { page: "weather" }
  | { page: "pnl" }
  | { page: "puzzles"; id?: string }
  | { page: "overview" }
  | { page: "run"; runId: string }
  | { page: "compare"; a: string | null; b: string | null };

export function parseRoute(hash: string, pathname = ""): Route {
  const parts = hash.replace(/^#\/?/, "").split("/").filter(Boolean).map(decodeURIComponent);
  if (parts[0] === "market") return { page: "market" };
  if (parts[0] === "day") return { page: "day", day: parts[1] };
  if (parts[0] === "teams") return { page: "teams", day: parts[1] };
  if (parts[0] === "oracle") return { page: "oracle" };
  if (parts[0] === "weather") return { page: "weather" };
  if (parts[0] === "pnl") return { page: "pnl" };
  if (parts[0] === "puzzles") return { page: "puzzles", id: parts[1] };
  if (parts[0] === "run" && parts[1]) return { page: "run", runId: parts[1] };
  if (parts[0] === "compare") return { page: "compare", a: parts[1] ?? null, b: parts[2] ?? null };
  if (!hash) {
    const pathParts = pathname.split("/").filter(Boolean).map(decodeURIComponent);
    const teamsIdx = pathParts.lastIndexOf("teams");
    if (teamsIdx >= 0) return { page: "teams", day: pathParts[teamsIdx + 1] };
    if (pathParts.lastIndexOf("oracle") >= 0) return { page: "oracle" };
    return { page: "market" };
  }
  return { page: "overview" };
}

export const href = {
  market: () => "#/market",
  day: (date?: string) => date ? `#/day/${encodeURIComponent(date)}` : "#/day",
  teams: (date?: string) => date ? `#/teams/${encodeURIComponent(date)}` : "#/teams",
  oracle: () => "#/oracle",
  weather: () => "#/weather",
  pnl: () => "#/pnl",
  puzzles: (id?: string) => id ? `#/puzzles/${encodeURIComponent(id)}` : "#/puzzles",
  overview: () => "#/",
  run: (id: string) => `#/run/${encodeURIComponent(id)}`,
  compare: (a?: string | null, b?: string | null) =>
    `#/compare/${[a, b].filter(Boolean).map((x) => encodeURIComponent(x!)).join("/")}`,
};

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash, window.location.pathname));
  useEffect(() => {
    const on = () => {
      setRoute(parseRoute(window.location.hash, window.location.pathname));
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return route;
}
