import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { capsuleUrls, fmtCompact, fmtPct, type Game } from "../data";
import { useLang } from "../i18n";

export function Loading() {
  const t = useLang().t;
  return <p className="py-16 text-center text-sm text-muted">{t.loading}</p>;
}

export function LoadError({ error }: { error: unknown }) {
  const t = useLang().t;
  return (
    <div className="card mx-auto max-w-lg p-6 text-sm">
      <p className="font-medium">{t.loadError}</p>
      <p className="mt-1 text-muted">{String(error)}</p>
    </div>
  );
}

/** Signed change with an arrow, so direction never rests on color alone. */
export function Delta({ value, className = "" }: { value: number | null; className?: string }) {
  const { lang } = useLang();
  if (value == null) return <span className={`text-muted ${className}`}>—</span>;
  const Icon = value > 0.005 ? ArrowUpRight : value < -0.005 ? ArrowDownRight : Minus;
  const tone = value > 0.005 ? "text-up" : "text-down";
  return (
    <span className={`inline-flex items-center gap-0.5 tabular ${tone} ${className}`}>
      <Icon size={14} aria-hidden />
      {fmtPct(value, lang)}
    </span>
  );
}

export function StatTile({ label, value, sub }: { label: string; value: ReactNode; sub?: ReactNode }) {
  return (
    <div className="card p-4">
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-1 text-2xl font-semibold tabular">{value}</p>
      {sub && <div className="mt-1 text-xs text-ink-2">{sub}</div>}
    </div>
  );
}

/** Tries each URL in turn; a quiet placeholder when Steam has none of them. */
export function FallbackImg({ urls, className = "", placeholder }: { urls: string[]; className?: string; placeholder?: ReactNode }) {
  const [i, setI] = useState(0);
  if (i >= urls.length) return placeholder ? <>{placeholder}</> : null;
  return (
    <img
      key={urls[i]}
      src={urls[i]}
      alt=""
      loading="lazy"
      onError={() => setI(i + 1)}
      className={`object-cover ${className}`}
    />
  );
}

/** Steam capsule art for a game row. */
export function Capsule({ game, className = "" }: { game: Pick<Game, "id" | "img" | "n">; className?: string }) {
  return (
    <FallbackImg
      urls={capsuleUrls(game)}
      className={className}
      placeholder={
        <div className={`flex items-center justify-center bg-surface-2 text-[10px] text-muted ${className}`} aria-hidden>
          {game.n.slice(0, 2).toUpperCase()}
        </div>
      }
    />
  );
}

export function GameRow({ game, rank, metric }: { game: Game; rank: number; metric: "players" | "delta" }) {
  const { lang } = useLang();
  return (
    <li>
      <Link
        to={`/game/${game.id}`}
        className="group flex items-center gap-3 rounded-xl px-2 py-2 transition-colors hover:bg-surface-2"
      >
        <span className="w-5 text-right text-xs text-muted tabular">{rank}</span>
        <Capsule game={game} className="h-[38px] w-[100px] shrink-0 rounded-md" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium group-hover:text-accent-ink">{game.n}</span>
          <span className="block text-xs text-muted tabular">
            {fmtCompact(game.p, lang)} {lang === "es" ? "jugando" : "playing"}
          </span>
        </span>
        {metric === "delta" ? (
          <Delta value={game.d24} className="text-sm font-medium" />
        ) : (
          <Delta value={game.d24} className="text-xs" />
        )}
      </Link>
    </li>
  );
}

export function Section({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="card min-w-0 p-4">
      <h2 className="display text-2xl font-semibold">{title}</h2>
      {hint && <p className="mt-1 text-xs leading-relaxed text-muted">{hint}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}
