import { ChevronDown, ChevronUp, Search } from "lucide-react";
import { useMemo } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { Capsule, Delta, LoadError, Loading } from "../components/ui";
import { CoverageFilter, matchesCoverage, useCoverageParam } from "../components/YouTube";
import { fmtCompact, fmtDate, fmtInt, useGames, useSummary, useYouTube, type Game } from "../data";
import { useLang } from "../i18n";

type SortKey = "p" | "d24" | "pk7" | "rv" | "rvp" | "rd";
const PAGE = 50;

const normalize = (s: string) =>
  s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

export function CatalogPage() {
  const { t, lang } = useLang();
  const games = useGames();
  const floor = useSummary().data?.mover_floor ?? { now: 50, before: 10 };
  const yt = useYouTube();
  const [coverage] = useCoverageParam();
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const kind = params.get("kind") ?? "all";
  const sort = (params.get("sort") as SortKey) ?? "p";
  const desc = params.get("dir") !== "asc";
  const page = Math.max(1, Number(params.get("page") ?? 1));

  const update = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [k, v] of Object.entries(patch)) (v == null || v === "" ? next.delete(k) : next.set(k, v));
    if (!("page" in patch)) next.delete("page");
    setParams(next, { replace: true });
  };

  const rows = useMemo(() => {
    if (!games.data) return [];
    const needle = normalize(q.trim());
    const filtered = games.data.filter(
      (g) =>
        (kind === "all" || g.why === kind) &&
        matchesCoverage(yt.data, g.id, coverage) &&
        (!needle || normalize(g.n).includes(needle) || String(g.id) === needle) &&
        // Sorting by change: 1 -> 6 players is +500% and means nothing, so apply the radar's floor.
        (sort !== "d24" || ((g.p ?? 0) >= floor.now && (g.p24 ?? 0) >= floor.before)),
    );
    const val = (g: Game) => g[sort];
    return filtered.sort((a, b) => {
      const va = val(a);
      const vb = val(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1; // missing values always last
      if (vb == null) return -1;
      const c = va < vb ? -1 : va > vb ? 1 : 0;
      return desc ? -c : c;
    });
  }, [games.data, q, kind, sort, desc, floor.now, floor.before, yt.data, coverage]);

  if (games.isPending) return <Loading />;
  if (games.error) return <LoadError error={games.error} />;

  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const current = Math.min(page, pages);
  const shown = rows.slice((current - 1) * PAGE, current * PAGE);

  const Th = ({ k, label, className = "" }: { k: SortKey; label: string; className?: string }) => (
    <th className={`px-3 py-2 font-medium ${className}`} aria-sort={sort === k ? (desc ? "descending" : "ascending") : "none"}>
      <button
        onClick={() => update({ sort: k, dir: sort === k && desc ? "asc" : null })}
        className={`inline-flex items-center gap-0.5 hover:text-ink ${sort === k ? "text-ink" : ""}`}
      >
        {label}
        {sort === k && (desc ? <ChevronDown size={12} /> : <ChevronUp size={12} />)}
      </button>
    </th>
  );

  const chip = (value: string, label: string) => (
    <button
      onClick={() => update({ kind: value === "all" ? null : value })}
      className={`rounded-full border px-3 py-1 text-xs transition-colors ${
        kind === value ? "border-accent bg-accent-soft text-ink" : "border-line text-ink-2 hover:text-ink"
      }`}
      aria-pressed={kind === value}
    >
      {label}
    </button>
  );

  return (
    <div className="space-y-5">
      <div>
        <h1 className="display text-4xl font-bold">{t.catalog.title}</h1>
        <p className="mt-2 max-w-2xl text-ink-2">{t.catalog.lead(fmtInt(games.data.length, lang))}</p>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <label className="relative w-full sm:w-80">
          <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" aria-hidden />
          <input
            value={q}
            onChange={(e) => update({ q: e.target.value })}
            placeholder={t.catalog.search}
            aria-label={t.catalog.search}
            className="w-full rounded-xl border border-line bg-surface py-2 pl-9 pr-3 text-sm placeholder:text-muted"
          />
        </label>
        <div className="flex gap-2">
          {chip("all", t.catalog.all)}
          {chip("established", t.catalog.established)}
          {chip("new_release", t.catalog.newRelease)}
        </div>
        <span className="text-xs text-muted sm:ml-auto">{t.catalog.results(fmtInt(rows.length, lang))}</span>
      </div>
      <CoverageFilter />
      {sort === "d24" && <p className="-mt-2 text-xs text-muted">{t.catalog.floorNote(floor.now, floor.before)}</p>}

      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="border-b border-line text-left text-xs text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">{t.cols.game}</th>
              <Th k="p" label={t.cols.players} className="text-right" />
              <Th k="d24" label={t.cols.d24} className="text-right" />
              <Th k="pk7" label={t.cols.peak7} className="hidden text-right md:table-cell" />
              <Th k="rv" label={t.cols.reviews} className="hidden text-right md:table-cell" />
              <Th k="rvp" label={t.cols.positive} className="hidden text-right lg:table-cell" />
              <Th k="rd" label={t.cols.release} className="hidden text-right lg:table-cell" />
            </tr>
          </thead>
          <tbody>
            {shown.map((g) => (
              <tr key={g.id} className="border-t border-line first:border-t-0 hover:bg-surface-2">
                <td className="px-3 py-2">
                  <Link to={`/game/${g.id}`} className="flex items-center gap-3 hover:text-accent-ink">
                    <Capsule game={g} className="hidden h-[30px] w-[80px] shrink-0 rounded sm:block" />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">{g.n}</span>
                      <span className="block text-xs text-muted">{t.reason[g.why]}</span>
                    </span>
                  </Link>
                </td>
                <td className="px-3 py-2 text-right tabular">{fmtCompact(g.p, lang)}</td>
                <td className="px-3 py-2 text-right">
                  <Delta value={g.d24} className="justify-end text-xs" />
                </td>
                <td className="hidden px-3 py-2 text-right tabular md:table-cell">{fmtCompact(g.pk7, lang)}</td>
                <td className="hidden px-3 py-2 text-right tabular md:table-cell">{fmtCompact(g.rv, lang)}</td>
                <td className="hidden px-3 py-2 text-right tabular lg:table-cell">{g.rvp == null ? "—" : `${g.rvp}%`}</td>
                <td className="hidden px-3 py-2 text-right text-ink-2 lg:table-cell">{fmtDate(g.rd, lang)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!shown.length && <p className="py-10 text-center text-sm text-muted">{t.catalog.none}</p>}
      </div>

      {pages > 1 && (
        <div className="flex items-center justify-center gap-3 text-sm">
          <button
            disabled={current <= 1}
            onClick={() => update({ page: String(current - 1) })}
            className="rounded-lg border border-line px-3 py-1.5 disabled:opacity-40"
          >
            {t.catalog.prev}
          </button>
          <span className="text-muted tabular">{t.catalog.page(current, pages)}</span>
          <button
            disabled={current >= pages}
            onClick={() => update({ page: String(current + 1) })}
            className="rounded-lg border border-line px-3 py-1.5 disabled:opacity-40"
          >
            {t.catalog.next}
          </button>
        </div>
      )}
    </div>
  );
}
