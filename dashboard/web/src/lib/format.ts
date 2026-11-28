const nf = new Map<number, Intl.NumberFormat>();

export function num(x: number | null | undefined, digits = 2, signed = false): string {
  if (x == null || !Number.isFinite(x)) return "–";
  if (!nf.has(digits)) nf.set(digits, new Intl.NumberFormat("cs-CZ", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  const s = nf.get(digits)!.format(Math.abs(x));
  if (x < 0) return `−${s}`;
  return signed && x > 0 ? `+${s}` : s;
}

export function pct(x: number): string {
  return Number.isFinite(x) ? `${num(x * 100, 0)} %` : "–";
}

export function relTime(iso: string, now = Date.now()): string {
  const t = Date.parse(iso);
  if (!Number.isFinite(t)) return iso;
  const m = Math.round((now - t) / 60000);
  if (m < 1) return "právě teď";
  if (m < 60) return `před ${m} min`;
  const h = Math.round(m / 60);
  if (h < 24) return `před ${h} h`;
  return new Date(t).toLocaleDateString("cs-CZ", { day: "numeric", month: "numeric" });
}

export function absTime(iso: string): string {
  const t = Date.parse(iso);
  return Number.isFinite(t) ? new Date(t).toLocaleString("cs-CZ") : iso;
}

export function paramsText(params: Record<string, unknown> | undefined): string {
  const entries = Object.entries(params ?? {});
  return entries.length ? entries.map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(" ") : "";
}
