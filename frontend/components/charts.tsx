"use client";
/**
 * Chart building blocks. Colours: validated categorical palette, assigned in fixed order;
 * sequential data uses one blue ramp; good/bad uses blue vs red. Text never uses series colours.
 */
import {
  Area, Bar, BarChart, CartesianGrid, Cell, ComposedChart, Legend, Line, LineChart, ReferenceLine,
  ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";

export const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300", "#6250d6", "#e34948"];
export const NEG = "#e34948";
const GRID = "#e4e3df";
const INK2 = "#52514e";
const RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"];

const axis = { stroke: INK2, fontSize: 11, tickLine: false, axisLine: { stroke: GRID } };
const tooltipStyle = { fontSize: 12, borderRadius: 8, border: `1px solid ${GRID}` };

type Fmt = (v: number) => string;
export type SeriesDef = { key: string; name: string; color?: string; dashed?: boolean };

export function TrendChart({ data, x, series, yFormat = String, height = 280, refX, refLabel }: {
  data: Record<string, unknown>[]; x: string; series: SeriesDef[]; yFormat?: Fmt; height?: number; refX?: string; refLabel?: string;
}) {
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey={x} {...axis} minTickGap={24} />
        <YAxis {...axis} tickFormatter={yFormat} width={70} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => yFormat(v)} />
        {series.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
        {refX && <ReferenceLine x={refX} stroke={NEG} strokeDasharray="4 4" label={{ value: refLabel, fill: NEG, fontSize: 11, position: "insideTopRight" }} />}
        {series.map((s, i) => (
          <Line key={s.key} type="monotone" dataKey={s.key} name={s.name} stroke={s.color ?? SERIES[i]} strokeWidth={2}
                strokeDasharray={s.dashed ? "6 4" : undefined} dot={false} activeDot={{ r: 4 }} connectNulls={false} isAnimationActive={false} />
        ))}
      </LineChart>
    </ResponsiveContainer>
  );
}

/** Actual line + forecast line + shaded uncertainty band. */
export function ForecastChart({ data, x, yFormat = String, height = 320 }: {
  data: { [k: string]: unknown; actual?: number | null; forecast?: number | null; lower?: number | null; upper?: number | null }[];
  x: string; yFormat?: Fmt; height?: number;
}) {
  const withBand = data.map((d) => ({ ...d, band: d.lower != null && d.upper != null ? [d.lower, d.upper] : null }));
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={withBand} margin={{ top: 8, right: 16, left: 8, bottom: 0 }}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey={x} {...axis} minTickGap={32} />
        <YAxis {...axis} tickFormatter={yFormat} width={70} />
        <Tooltip contentStyle={tooltipStyle}
                 formatter={(v: number | number[], n: string) => (Array.isArray(v) ? `${yFormat(v[0])} – ${yFormat(v[1])}` : yFormat(v))} />
        <Legend wrapperStyle={{ fontSize: 12 }} />
        <Area dataKey="band" name="90% range" fill={SERIES[1]} fillOpacity={0.15} stroke="none" connectNulls={false} isAnimationActive={false} />
        <Line dataKey="actual" name="Actual" stroke={SERIES[0]} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
        <Line dataKey="forecast" name="Forecast" stroke={SERIES[1]} strokeWidth={2} strokeDasharray="6 4" dot={false} connectNulls={false} isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  );
}

/** Vertical bars; optional colour per bar (e.g. blue = growth, red = decline). */
export function Bars({ data, x, y, name, yFormat = String, height = 260, colorFn, series }: {
  data: Record<string, unknown>[]; x: string; y?: string; name?: string; yFormat?: Fmt; height?: number;
  colorFn?: (d: Record<string, unknown>) => string; series?: SeriesDef[];
}) {
  const defs = series ?? [{ key: y!, name: name ?? y! }];
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 8, right: 16, left: 8, bottom: 0 }} barGap={2}>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey={x} {...axis} interval={0} angle={data.length > 8 ? -35 : 0} textAnchor={data.length > 8 ? "end" : "middle"}
               height={data.length > 8 ? 70 : 30} />
        <YAxis {...axis} tickFormatter={yFormat} width={60} />
        <Tooltip contentStyle={tooltipStyle} formatter={(v: number) => yFormat(v)} cursor={{ fill: "#f0efec" }} />
        {defs.length > 1 && <Legend wrapperStyle={{ fontSize: 12 }} />}
        {defs.map((s, i) => (
          <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color ?? SERIES[i]} radius={[4, 4, 0, 0]} maxBarSize={36} isAnimationActive={false}>
            {/* per-bar colours (e.g. growth vs decline) only for single-series charts */}
            {colorFn && defs.length === 1 && data.map((d, j) => <Cell key={j} fill={colorFn(d)} />)}
          </Bar>
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

/** Horizontal labelled bars in plain HTML — readable with long category names, values labelled directly. */
export function HBars({ items, format = String, color = SERIES[0], max }: {
  items: { label: string; value: number; note?: string; color?: string }[]; format?: Fmt; color?: string; max?: number;
}) {
  const m = max ?? Math.max(...items.map((i) => Math.abs(i.value)), 1);
  return (
    <div className="space-y-2">
      {items.map((it) => (
        <div key={it.label} className="grid grid-cols-[minmax(90px,30%)_minmax(0,1fr)] items-center gap-3 text-sm" title={`${it.label}: ${format(it.value)}`}>
          <div className="truncate text-ink-2">{it.label}</div>
          <div className="flex min-w-0 items-center gap-2">
            <div className="h-3 shrink-0 rounded-r" style={{ width: `${Math.max(0.5, (Math.abs(it.value) / m) * 55)}%`, background: it.color ?? color }} />
            <span className="whitespace-nowrap tabular-nums text-ink">{format(it.value)}</span>
            {it.note && <span className="hidden truncate whitespace-nowrap text-xs text-ink-3 sm:inline">{it.note}</span>}
          </div>
        </div>
      ))}
    </div>
  );
}

/** Heatmap grid (rows x columns) with a single-hue blue ramp. */
export function Heatmap({ rows, cols, value, format = String, showValues = false }: {
  rows: string[]; cols: (string | number)[]; value: (r: string, c: string | number) => number | null; format?: Fmt; showValues?: boolean;
}) {
  const vals = rows.flatMap((r) => cols.map((c) => value(r, c))).filter((v): v is number => v != null);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const color = (v: number) => RAMP[Math.min(RAMP.length - 1, Math.floor(((v - lo) / (hi - lo || 1)) * RAMP.length))];
  return (
    <div className="overflow-x-auto">
      <table className="border-separate" style={{ borderSpacing: 2 }}>
        <thead>
          <tr>
            <th />
            {cols.map((c) => <th key={c} className="px-1 text-center text-[10px] font-normal text-ink-3">{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r}>
              <td className="whitespace-nowrap pr-2 text-right text-xs text-ink-2">{r}</td>
              {cols.map((c) => {
                const v = value(r, c);
                const dark = v != null && (v - lo) / (hi - lo || 1) > 0.55;
                return (
                  <td key={c} title={v == null ? "" : `${r} · ${c}: ${format(v)}`}
                      className={`h-6 min-w-[28px] rounded-sm text-center text-[10px] tabular-nums ${dark ? "text-white" : "text-ink"}`}
                      style={{ background: v == null ? "transparent" : color(v) }}>
                    {showValues && v != null ? format(v) : ""}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-2 flex items-center gap-2 text-[11px] text-ink-3">
        <span>{format(lo)}</span>
        <div className="flex">{RAMP.map((c) => <div key={c} className="h-2 w-6" style={{ background: c }} />)}</div>
        <span>{format(hi)}</span>
      </div>
    </div>
  );
}

/** 100% stacked horizontal bar per row (e.g. sentiment by star rating). */
export function StackedRows({ rows, parts }: {
  rows: { label: string; values: Record<string, number> }[]; parts: { key: string; label: string; color: string }[];
}) {
  return (
    <div className="space-y-2">
      {rows.map((r) => {
        const total = parts.reduce((s, p) => s + (r.values[p.key] ?? 0), 0) || 1;
        return (
          <div key={r.label} className="grid grid-cols-[48px_1fr] items-center gap-3 text-sm">
            <div className="text-ink-2">{r.label}</div>
            <div className="flex h-6 overflow-hidden rounded">
              {parts.map((p) => {
                const share = ((r.values[p.key] ?? 0) / total) * 100;
                return share > 0 ? (
                  <div key={p.key} title={`${p.label}: ${share.toFixed(1)}%`} style={{ width: `${share}%`, background: p.color }}
                       className="flex items-center justify-center border-r-2 border-white text-[11px] text-white last:border-0">
                    {share >= 8 ? `${share.toFixed(0)}%` : ""}
                  </div>
                ) : null;
              })}
            </div>
          </div>
        );
      })}
      <div className="flex gap-4 pt-1 text-xs text-ink-2">
        {parts.map((p) => <span key={p.key} className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: p.color }} />{p.label}</span>)}
      </div>
    </div>
  );
}
