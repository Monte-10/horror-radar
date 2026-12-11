import { RotateCcw } from "lucide-react";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { fmtCompact, fmtInt, useYouTube, type Game, type Series } from "../data";
import { useLang } from "../i18n";
import { evaluate, passes, type Params, type Result } from "../signal";
import { Capsule } from "./ui";
import { matchesCoverage, TopVideoLine, useCoverageParam } from "./YouTube";

const WINDOWS = [1, 3, 7];
const MIN_PLAYERS = [10, 25, 50, 100, 250, 500, 1000];
const MIN_RATIOS = [1.25, 1.5, 2, 3, 5];
const SHOWN = 25;

/** Read the filter from the URL, so a filtered view can be shared as a link. */
function useParamsFromUrl(defaults: Params) {
  const [url, setUrl] = useSearchParams();
  const num = (k: string, allowed: number[], d: number) => {
    const v = Number(url.get(k));
    return allowed.includes(v) ? v : d;
  };
  const p: Params = {
    ...defaults,
    window: num("w", WINDOWS, defaults.window),
    min_players: num("mp", MIN_PLAYERS, defaults.min_players),
    min_ratio: num("mr", MIN_RATIOS, defaults.min_ratio),
  };
  const onlyNew = url.get("new") === "1";
  const set = (k: string, v: string | null) => {
    const next = new URLSearchParams(url);
    if (v == null) next.delete(k);
    else next.set(k, v);
    setUrl(next, { replace: true });
  };
  const reset = () => {
    const next = new URLSearchParams(url);
    for (const k of ["w", "mp", "mr", "new"]) next.delete(k);
    setUrl(next, { replace: true });
  };
  const dirty = ["w", "mp", "mr", "new"].some((k) => url.has(k));
  return { p, onlyNew, set, reset, dirty };
}

function Choice<T extends number>({
  label,
  options,
  value,
  format,
  onChange,
}: {
  label: string;
  options: T[];
  value: T;
  format: (v: T) => string;
  onChange: (v: T) => void;
}) {
  return (
    <div role="group" aria-label={label} className="min-w-0">
      <p className="mb-1 text-xs text-muted">{label}</p>
      <div className="flex flex-wrap gap-1">
        {options.map((o) => (
          <button
            key={o}
            onClick={() => onChange(o)}
            aria-pressed={o === value}
            className={`rounded-lg border px-2.5 py-1 text-xs tabular transition-colors ${
              o === value ? "border-accent bg-accent-soft text-ink" : "border-line text-ink-2 hover:text-ink"
            }`}
          >
            {format(o)}
          </button>
        ))}
      </div>
    </div>
  );
}

/** 30 days in a muted line; the compared window in the accent, with its end dot. */
function Sparkline({ days, window }: { days: (number | null)[]; window: number }) {
  const w = 120;
  const h = 32;
  const vals = days.map((v) => v ?? null);
  const max = Math.max(1, ...vals.filter((v): v is number => v != null));
  const x = (i: number) => (i / Math.max(1, days.length - 1)) * (w - 4) + 2;
  const y = (v: number) => h - 3 - (v / max) * (h - 6);
  const path = (from: number) => {
    let d = "";
    let pen = false;
    vals.forEach((v, i) => {
      if (i < from || v == null) {
        pen = false;
        return;
      }
      d += `${pen ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`;
      pen = true;
    });
    return d;
  };
  const cut = days.length - window;
  const lastIdx = vals.length - 1;
  const last = vals[lastIdx];
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="hidden h-8 w-[120px] shrink-0 sm:block" aria-hidden>
      <path d={path(0)} fill="none" stroke="var(--muted)" strokeWidth={1.5} strokeLinejoin="round" opacity={0.7} />
      <path d={path(Math.max(0, cut - 1))} fill="none" stroke="var(--accent)" strokeWidth={2} strokeLinejoin="round" />
      {last != null && (
        <circle cx={x(lastIdx)} cy={y(last)} r={3} fill="var(--accent)" stroke="var(--surface)" strokeWidth={1.5} />
      )}
    </svg>
  );
}

export function RisingPanel({ games, series, defaults }: { games: Game[]; series: Series; defaults: Params }) {
  const { t, lang } = useLang();
  const { p, onlyNew, set, reset, dirty } = useParamsFromUrl(defaults);
  const yt = useYouTube();
  const [coverage] = useCoverageParam();

  const ranked = useMemo(() => {
    const out: { g: Game; r: Result; days: (number | null)[] }[] = [];
    for (const g of games) {
      if (onlyNew && g.why !== "new_release") continue;
      if (!matchesCoverage(yt.data, g.id, coverage)) continue;
      const days = series[String(g.id)];
      if (!days) continue;
      const r = evaluate(days, p);
      if (r && passes(r, p)) out.push({ g, r, days });
    }
    return out.sort((a, b) => b.r.ratio - a.r.ratio || b.r.recent - a.r.recent);
  }, [games, series, p, onlyNew, yt.data, coverage]);

  const ratio = (x: number) =>
    `×${x.toLocaleString(lang === "es" ? "es-ES" : "en-US", { maximumFractionDigits: x < 10 ? 2 : 0 })}`;

  return (
    <section className="card min-w-0 p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="display text-3xl font-semibold">{t.radar.rising.title}</h2>
        <span className="text-xs text-muted tabular">{t.radar.rising.count(fmtInt(ranked.length, lang))}</span>
      </div>
      <p className="mt-1 max-w-3xl text-xs leading-relaxed text-muted">
        {t.radar.rising.hint(p.window, p.baseline_days)}
      </p>

      <div className="mt-4 grid gap-4 rounded-xl bg-surface-2 p-3 sm:grid-cols-2 lg:grid-cols-[auto_1fr_auto_auto]">
        <Choice
          label={t.radar.rising.window}
          options={WINDOWS}
          value={p.window}
          format={t.radar.rising.days}
          onChange={(v) => set("w", v === defaults.window ? null : String(v))}
        />
        <Choice
          label={t.radar.rising.minPlayers}
          options={MIN_PLAYERS}
          value={p.min_players}
          format={(v) => fmtCompact(v, lang)}
          onChange={(v) => set("mp", v === defaults.min_players ? null : String(v))}
        />
        <Choice
          label={t.radar.rising.minRatio}
          options={MIN_RATIOS}
          value={p.min_ratio}
          format={ratio}
          onChange={(v) => set("mr", v === defaults.min_ratio ? null : String(v))}
        />
        <div className="flex items-end gap-3">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-ink-2">
            <input
              type="checkbox"
              checked={onlyNew}
              onChange={(e) => set("new", e.target.checked ? "1" : null)}
              className="accent-[var(--accent)]"
            />
            {t.radar.rising.onlyNew}
          </label>
          {dirty && (
            <button onClick={reset} className="inline-flex items-center gap-1 text-xs text-ink-2 hover:text-ink">
              <RotateCcw size={12} aria-hidden /> {t.radar.rising.reset}
            </button>
          )}
        </div>
      </div>

      {ranked.length ? (
        <>
          <ol className="-mx-2 mt-3 grid gap-x-6 lg:grid-cols-2">
            {ranked.slice(0, SHOWN).map(({ g, r, days }, i) => (
              <li key={g.id} className="min-w-0">
                <Link
                  to={`/game/${g.id}`}
                  className="group flex items-center gap-3 rounded-xl px-2 py-2 transition-colors hover:bg-surface-2"
                >
                  <span className="w-5 text-right text-xs text-muted tabular">{i + 1}</span>
                  <Capsule game={g} className="hidden h-[38px] w-[100px] shrink-0 rounded-md sm:block" />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-sm font-medium group-hover:text-accent-ink">{g.n}</span>
                    <span className="block truncate text-xs text-muted tabular">
                      {t.radar.rising.from(fmtCompact(Math.round(r.baseline), lang), fmtCompact(Math.round(r.recent), lang))}
                      {g.disc ? (
                        <span
                          className="ml-1.5 rounded border border-line px-1 py-px text-[10px] text-ink-2"
                          title={t.radar.rising.saleHint}
                        >
                          {t.radar.rising.sale(g.disc)}
                        </span>
                      ) : null}
                      {r.young && (
                        <span className="ml-1.5 rounded border border-line px-1 py-px text-[10px]" title={t.radar.rising.youngHint}>
                          {t.radar.rising.young}
                        </span>
                      )}
                    </span>
                    <TopVideoLine yt={yt.data} appid={g.id} />
                  </span>
                  <Sparkline days={days} window={p.window} />
                  <span className="w-14 text-right text-sm font-semibold tabular">{ratio(r.ratio)}</span>
                </Link>
              </li>
            ))}
          </ol>
          <p className="mt-2 hidden text-[11px] text-muted sm:block">{t.radar.rising.sparkHint}</p>
        </>
      ) : (
        <p className="py-8 text-center text-sm text-muted">{t.radar.rising.none}</p>
      )}
    </section>
  );
}
