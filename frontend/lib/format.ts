const n0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const n1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const n2 = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

/** R$ amounts. compact: R$1.20M / R$350K */
export function brl(v: unknown, compact = false): string {
  if (!isNum(v)) return "—";
  if (compact) {
    if (Math.abs(v) >= 1e6) return `R$${n2.format(v / 1e6)}M`;
    if (Math.abs(v) >= 1e3) return `R$${n0.format(v / 1e3)}K`;
  }
  return `R$${Math.abs(v) < 100 ? n2.format(v) : n0.format(v)}`;
}
export const num = (v: unknown, digits = 0) =>
  !isNum(v) ? "—" : digits === 1 ? n1.format(v) : digits === 2 ? n2.format(v) : n0.format(v);
export const pct = (v: unknown, digits = 1) => (!isNum(v) ? "—" : `${v.toFixed(digits)}%`);
/** 0.123 -> 12.3% */
export const ratio = (v: unknown, digits = 1) => (!isNum(v) ? "—" : `${(v * 100).toFixed(digits)}%`);
export const date = (v: unknown) => (typeof v === "string" ? v.slice(0, 10) : "—");
export const label = (s: unknown) => (typeof s === "string" ? s.replace(/_/g, " ") : "—");
export const shortKey = (k: string) => `${k.slice(0, 8)}…`;
