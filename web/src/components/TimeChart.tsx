import { useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  type TooltipProps,
} from "recharts";
import { fmtCompact, fmtDateTime, fmtDay, fmtInt } from "../data";
import { useLang } from "../i18n";

export type Point = { x: number; y: number | null };

/**
 * One series over time: 2px line, a 10% wash, a ringed end dot with its value, a crosshair
 * tooltip, and a table view. One series, so no legend: the section title names it.
 */
/** One tick per local midnight, thinned to at most ~7 labels. */
function dayTicks(points: Point[]): number[] {
  if (!points.length) return [];
  const first = new Date(points[0].x * 1000);
  const end = points[points.length - 1].x;
  const d = new Date(first.getFullYear(), first.getMonth(), first.getDate());
  const ticks: number[] = [];
  while (d.getTime() / 1000 <= end) {
    const s = d.getTime() / 1000;
    if (s >= points[0].x) ticks.push(s);
    d.setDate(d.getDate() + 1);
  }
  const step = Math.ceil(ticks.length / 7);
  return ticks.filter((_, i) => i % step === 0);
}

/**
 * `cumulative`: a running total (reviews). Drawn as a line on an automatic scale, because
 * an area from zero would flatten the growth that matters. Otherwise (players): an area
 * from zero. Straight segments between snapshots, a dot on each while there are few: the
 * data is sparse, and a smooth curve would invent values between snapshots.
 */
export function TimeChart({
  points,
  valueLabel,
  dayOnly = false,
  cumulative = false,
  height = 260,
  marker,
}: {
  points: Point[];
  valueLabel: string;
  dayOnly?: boolean;
  cumulative?: boolean;
  height?: number;
  /** A dashed vertical rule with a label, e.g. where one data source hands over to another. */
  marker?: { x: number; label: string };
}) {
  const { t, lang } = useLang();
  const [table, setTable] = useState(false);
  const fmtX = (x: number) => (dayOnly ? fmtDay(x, lang) : fmtDateTime(x, lang));
  const last = [...points].reverse().find((p) => p.y != null);
  const showDots = points.length <= 60;
  const ticks = dayTicks(points);

  if (points.filter((p) => p.y != null).length < 2) {
    return <p className="py-8 text-center text-sm text-muted">{t.game.fewPoints}</p>;
  }

  return (
    <div>
      <div className="mb-2 flex justify-end">
        <button onClick={() => setTable(!table)} className="text-xs text-ink-2 underline-offset-4 hover:underline">
          {table ? t.game.asChart : t.game.asTable}
        </button>
      </div>
      {table ? (
        <div className="max-h-72 overflow-auto rounded-lg border border-line">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-surface-2 text-left text-xs text-muted">
              <tr>
                <th className="px-3 py-2 font-medium">{t.game.when}</th>
                <th className="px-3 py-2 text-right font-medium">{valueLabel}</th>
              </tr>
            </thead>
            <tbody>
              {[...points].reverse().map((p) => (
                <tr key={p.x} className="border-t border-line">
                  <td className="px-3 py-1.5 text-ink-2">{fmtX(p.x)}</td>
                  <td className="px-3 py-1.5 text-right tabular">{fmtInt(p.y, lang)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div style={{ height }} role="img" aria-label={valueLabel}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 16, right: cumulative ? 72 : 64, bottom: 0, left: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--grid)" strokeWidth={1} />
              {marker && marker.x > points[0].x && (
                <ReferenceLine
                  x={marker.x}
                  stroke="var(--axis)"
                  strokeDasharray="3 3"
                  label={{ value: marker.label, position: "insideTopLeft", fill: "var(--muted)", fontSize: 11 }}
                />
              )}
              <XAxis
                dataKey="x"
                type="number"
                scale="time"
                domain={["dataMin", "dataMax"]}
                ticks={ticks.length >= 2 ? ticks : undefined}
                tickFormatter={(x: number) => fmtDay(x, lang)}
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={{ stroke: "var(--axis)" }}
                minTickGap={40}
              />
              <YAxis
                tickFormatter={(v: number) => (cumulative ? fmtInt(v, lang) : fmtCompact(v, lang))}
                tick={{ fill: "var(--muted)", fontSize: 11 }}
                tickLine={false}
                axisLine={false}
                width={cumulative ? 64 : 52}
                allowDecimals={false}
                domain={cumulative ? ["auto", "auto"] : [0, "auto"]}
              />
              <Tooltip
                cursor={{ stroke: "var(--axis)", strokeWidth: 1 }}
                content={(props: TooltipProps<number, string>) => <Tip {...props} fmtX={fmtX} label={valueLabel} />}
              />
              <Area
                type="linear"
                dataKey="y"
                stroke="var(--accent)"
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
                fill={cumulative ? "none" : "var(--wash)"}
                fillOpacity={1}
                baseValue={cumulative ? "dataMin" : 0}
                connectNulls
                isAnimationActive={false}
                activeDot={{ r: 5, fill: "var(--accent)", stroke: "var(--surface)", strokeWidth: 2 }}
                dot={(props: { cx?: number; cy?: number; index?: number }) =>
                  props.index === points.length - 1 && last && props.cx != null && props.cy != null ? (
                    <g key="end">
                      <circle cx={props.cx} cy={props.cy} r={4} fill="var(--accent)" stroke="var(--surface)" strokeWidth={2} />
                      <text x={props.cx + 8} y={props.cy + 4} fill="var(--ink)" fontSize={12} fontWeight={600}>
                        {cumulative ? fmtInt(last.y, lang) : fmtCompact(last.y, lang)}
                      </text>
                    </g>
                  ) : showDots && props.cx != null && props.cy != null ? (
                    <circle
                      key={props.index}
                      cx={props.cx}
                      cy={props.cy}
                      r={3}
                      fill="var(--accent)"
                      stroke="var(--surface)"
                      strokeWidth={2}
                    />
                  ) : (
                    <g key={props.index} />
                  )
                }
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function Tip({
  active,
  payload,
  fmtX,
  label,
}: TooltipProps<number, string> & { fmtX: (x: number) => string; label: string }) {
  const { lang } = useLang();
  if (!active || !payload?.length) return null;
  const p = payload[0].payload as Point;
  return (
    <div className="card px-3 py-2 text-xs shadow-lg">
      <p className="text-muted">{fmtX(p.x)}</p>
      <p className="mt-0.5 flex items-center gap-2">
        <span className="inline-block h-0.5 w-3 rounded bg-accent" aria-hidden />
        <span className="text-ink-2">{label}</span>
        <span className="ml-auto font-semibold tabular">{fmtInt(p.y, lang)}</span>
      </p>
    </div>
  );
}
