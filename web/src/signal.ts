/**
 * The take-off signal, same formula as src/horror_radar/signal.py (both are checked against
 * tests/fixtures/signal_cases.json). Input: the highest player count in each 24-hour window,
 * oldest first, null where there is no data.
 *
 *   recent   = mean of the last `window` days
 *   baseline = median of the `baseline_days` days before those
 *   ratio    = (recent + smoothing) / (baseline + smoothing)
 */

export type Params = {
  window: number;
  baseline_days: number;
  min_players: number;
  min_ratio: number;
  smoothing: number;
};

export type Result = { recent: number; baseline: number; ratio: number; young: boolean };

export const DEFAULTS: Params = { window: 3, baseline_days: 14, min_players: 50, min_ratio: 1.5, smoothing: 10 };
export const MIN_BASELINE_DAYS = 3;

function median(xs: number[]): number {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

const present = (xs: (number | null)[]): number[] => xs.filter((v): v is number => v != null);

export function evaluate(days: (number | null)[], p: Params): Result | null {
  if (p.window < 1 || days.length <= p.window) return null;
  const recentVals = present(days.slice(-p.window));
  const start = Math.max(0, days.length - p.window - p.baseline_days);
  const baseVals = present(days.slice(start, days.length - p.window));
  if (!recentVals.length || !baseVals.length) return null;
  const recent = recentVals.reduce((a, b) => a + b, 0) / recentVals.length;
  const baseline = median(baseVals);
  const ratio = (recent + p.smoothing) / (baseline + p.smoothing);
  return { recent, baseline, ratio, young: baseVals.length < MIN_BASELINE_DAYS };
}

export const passes = (r: Result, p: Params) => r.recent >= p.min_players && r.ratio >= p.min_ratio;
