import { Link, useParams } from "react-router-dom";
import { Capsule, LoadError, Loading, Section } from "../components/ui";
import { fmtInt, useGames, useWeekly, useWeeklyIndex, type WeeklyGame } from "../data";
import { useLang } from "../i18n";

export function WeeklyPage() {
  const { t, lang } = useLang();
  const { week: wanted } = useParams();
  const index = useWeeklyIndex();
  const week = wanted ?? index.data?.[0];
  const report = useWeekly(week);
  if (index.isPending || (week && report.isPending)) return <Loading />;
  if (index.error || report.error) return <LoadError error={index.error ?? report.error} />;
  if (!week || !report.data) return <p className="py-16 text-center text-sm text-muted">{t.weekly.none}</p>;

  const { facts, summary, model } = report.data;
  const text = summary[lang];
  const other = lang === "es" ? summary.en : summary.es;
  const f = facts.rising.filter;

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.2em] text-accent-ink">{facts.week}</p>
        <h1 className="display mt-2 text-4xl font-bold leading-tight sm:text-5xl">{t.weekly.title}</h1>
        <p className="mt-3 text-ink-2">{t.weekly.range(facts.from, facts.to, fmtInt(facts.games_tracked, lang))}</p>
        {index.data.length > 1 && (
          <nav className="mt-3 flex flex-wrap gap-2 text-xs" aria-label={t.weekly.archive}>
            {index.data.map((w) => (
              <Link
                key={w}
                to={`/weekly/${w}`}
                className={`rounded-full border px-2.5 py-1 ${w === week ? "border-accent text-accent-ink" : "border-line text-ink-2 hover:text-ink"}`}
              >
                {w}
              </Link>
            ))}
          </nav>
        )}
      </div>

      {(text || other) && (
        <section className="card p-5">
          <p className="max-w-3xl leading-relaxed">{text ?? other}</p>
          <p className="mt-3 text-xs text-muted">
            {!text && `${t.weekly.otherLang} `}
            {t.weekly.byModel(model ?? "?")}
          </p>
        </section>
      )}

      <Section title={t.weekly.rising} hint={t.weekly.risingHint(f.window_days, f.min_players, f.min_ratio, facts.rising.passing)}>
        <ol className="-mx-2">
          {facts.rising.games.map((g) => (
            <Row key={g.appid} g={g}>
              <span className="tabular">×{g.ratio.toLocaleString(lang === "es" ? "es-ES" : "en-US", { minimumFractionDigits: 2 })}</span>
              <span className="text-muted">
                {" · "}
                {t.weekly.peaks(fmtInt(g.recent, lang), fmtInt(g.baseline, lang))}
                {g.discount_pct ? ` · −${g.discount_pct}%` : ""}
                {g.young ? ` · ${t.radar.rising.young}` : ""}
              </span>
            </Row>
          ))}
        </ol>
      </Section>

      <div className="grid gap-4 lg:grid-cols-2">
        <Section title={t.weekly.newReleases} hint={t.weekly.newReleasesHint}>
          <ol className="-mx-2">
            {facts.new_releases.map((g) => (
              <Row key={g.appid} g={g}>
                {t.weekly.playing(fmtInt(g.players_now, lang))}
                {g.release_date && <span className="text-muted"> · {g.release_date}</span>}
              </Row>
            ))}
          </ol>
        </Section>
        <Section title={t.weekly.mostPlayed} hint={t.weekly.mostPlayedHint}>
          <ol className="-mx-2">
            {facts.most_played.map((g) => (
              <Row key={g.appid} g={g}>
                {t.weekly.playing(fmtInt(g.players_now, lang))}
              </Row>
            ))}
          </ol>
        </Section>
      </div>
      <p className="text-xs text-muted">{t.weekly.footnote}</p>
    </div>
  );
}

function Row({ g, children }: { g: WeeklyGame; children: React.ReactNode }) {
  // Capsule art paths live in games.json (already cached by the other pages).
  const img = useGames().data?.find((x) => x.id === g.appid)?.img ?? null;
  return (
    <li className="min-w-0">
      <Link to={`/game/${g.appid}`} className="group flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-surface-2">
        <span className="w-5 text-right text-xs text-muted tabular">{g.rank}</span>
        <Capsule game={{ id: g.appid, n: g.name, img }} className="hidden h-[38px] w-[100px] shrink-0 rounded-md sm:block" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium group-hover:text-accent-ink">{g.name}</span>
          <span className="block truncate text-xs">{children}</span>
        </span>
      </Link>
    </li>
  );
}
