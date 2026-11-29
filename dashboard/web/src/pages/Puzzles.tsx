import { useEffect, useState } from "react";
import { Eye, EyeOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { href } from "@/lib/app-state";
import { cn } from "@/lib/utils";
import { PUZZLES, type Puzzle } from "@/pages/puzzles/content";

const STATUSES = [
  { key: "open", label: "Open", dot: "bg-muted-foreground/40" },
  { key: "working", label: "Working", dot: "bg-warn" },
  { key: "solved", label: "Solved", dot: "bg-accent-line" },
  { key: "submitted", label: "Submitted", dot: "bg-good" },
] as const;
type Status = (typeof STATUSES)[number]["key"];

/** useState mirrored to localStorage (per browser); falls back to plain state when storage is blocked. */
function useStored<T>(key: string, initial: T) {
  const read = (): T => {
    try {
      const raw = localStorage.getItem(key);
      return raw == null ? initial : (JSON.parse(raw) as T);
    } catch {
      return initial;
    }
  };
  const [value, setValue] = useState<T>(read);
  // The page is reused across puzzles, so re-read when the key changes.
  useEffect(() => setValue(read()), [key]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (next: T) => {
    setValue(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* storage unavailable */
    }
  };
  return [value, set] as const;
}

const storeKey = (p: Puzzle, field: string) => `puzzles:${p.id}:${field}`;

/** Hackathon whiteboard challenges: switch between them, read the board, keep notes, reveal our solution. */
export function PuzzlesPage({ id }: { id?: string }) {
  const puzzle = PUZZLES.find((p) => p.id === id) ?? PUZZLES[0];
  return (
    <div className="grid gap-6 lg:grid-cols-[14rem_1fr]">
      <nav className="flex gap-1 overflow-x-auto lg:flex-col">
        {PUZZLES.map((p) => <PuzzleLink key={p.id} p={p} active={p.id === puzzle.id} />)}
      </nav>
      <PuzzleDetail key={puzzle.id} p={puzzle} />
    </div>
  );
}

function PuzzleLink({ p, active }: { p: Puzzle; active: boolean }) {
  const [status] = useStored<Status>(storeKey(p, "status"), "open");
  const dot = STATUSES.find((s) => s.key === status)?.dot;
  return (
    <a
      href={href.puzzles(p.id)}
      className={cn(
        "flex shrink-0 items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
        active ? "bg-card font-medium shadow-sm ring-1 ring-border" : "text-muted-foreground hover:text-foreground",
      )}
    >
      <span className="font-mono text-xs tnum text-muted-foreground">{p.board}</span>
      <span className="truncate">{p.title}</span>
      <span className={cn("ml-auto size-2 shrink-0 rounded-full", dot)} />
    </a>
  );
}

function PuzzleDetail({ p }: { p: Puzzle }) {
  const [status, setStatus] = useStored<Status>(storeKey(p, "status"), "open");
  const [notes, setNotes] = useStored(storeKey(p, "notes"), "");
  const [revealed, setRevealed] = useStored(storeKey(p, "revealed"), false);
  const [zoom, setZoom] = useState(false);

  return (
    <article className="min-w-0 space-y-5">
      <header className="flex flex-wrap items-center gap-x-4 gap-y-3">
        <h1 className="text-xl font-semibold tracking-tight">
          <span className="mr-2 font-mono text-muted-foreground">{p.tag}</span>
          {p.title}
        </h1>
        <div className="ml-auto flex rounded-lg border bg-card p-0.5 text-xs">
          {STATUSES.map((s) => (
            <button
              key={s.key}
              onClick={() => setStatus(s.key)}
              className={cn(
                "flex items-center gap-1.5 rounded-md px-2.5 py-1 transition-colors",
                status === s.key ? "bg-muted font-medium" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <span className={cn("size-1.5 rounded-full", s.dot)} />
              {s.label}
            </button>
          ))}
        </div>
      </header>

      <div className="grid gap-5 md:grid-cols-[minmax(0,5fr)_minmax(0,4fr)]">
        <section className="space-y-3 rounded-xl border bg-card p-5 text-[15px] leading-relaxed">{p.statement}</section>
        <button onClick={() => setZoom(true)} className="overflow-hidden rounded-xl border bg-card" aria-label="Open board photo">
          <img src={p.photo} alt={`Board ${p.board}`} className="h-full max-h-80 w-full object-cover transition-transform hover:scale-[1.02]" />
        </button>
      </div>

      <textarea
        value={notes}
        onChange={(e) => setNotes(e.target.value)}
        placeholder="Scratchpad: ideas, attempts, dead ends…"
        className="min-h-40 w-full resize-y rounded-xl border bg-card p-4 font-mono text-sm leading-relaxed outline-none focus-visible:ring-2 focus-visible:ring-ring/40"
      />

      <section className="rounded-xl border bg-card">
        <Button variant="ghost" className="w-full justify-start rounded-xl px-5 py-6" onClick={() => setRevealed(!revealed)}>
          {revealed ? <EyeOff /> : <Eye />}
          {revealed ? "Hide solution" : "Reveal solution"}
        </Button>
        {revealed && (
          <div className="space-y-3 border-t px-5 py-4 text-[15px] leading-relaxed">
            <div className="rounded-lg bg-muted px-4 py-3 font-medium">{p.answer}</div>
            {p.solution}
          </div>
        )}
      </section>

      {zoom && (
        <div className="fixed inset-0 z-50 grid place-items-center bg-black/80 p-4" onClick={() => setZoom(false)}>
          <img src={p.photo} alt={`Board ${p.board}`} className="max-h-full max-w-full rounded-lg" />
        </div>
      )}
    </article>
  );
}
