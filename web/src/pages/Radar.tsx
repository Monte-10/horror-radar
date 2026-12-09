import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { Delta, GameRow, LoadError, Loading, Section, StatTile } from "../components/ui";
import { fmtCompact, fmtDay, fmtInt, useGames, useSummary, type Game } from "../data";
import { useLang, type Dict } from "../i18n";

export function ago(epoch: number, t: Dict) {
  const hours = Math.floor((Date.now() / 1000 - epoch) / 3600);
  if (hours < 1) return t.time.justNow;
  if (hours < 48) return t.time.hours(hours);
  return t.time.days(Math.floor(hours / 24));
}

export function RadarPage() {
  const { t, lang } = useLang();
  const summary = useSummary();
  const games = useGames();
  if (summary.isPending || games.isPending) return <Loading />;
  if (summary.error || games.error) return <LoadError error={summary.error ?? games.error} />;

  const s = summary.data;
  const byId = new Map(games.data.map((g) => [g.id, g]));
  const pick = (ids: number[]) => ids.map((id) => byId.get(id)).filter((g): g is Game => !!g);
  const totalDelta =
    s.players_before && s.players_before > 0 ? (s.players_now - s.players_before) / s.players_before : null;

  return (
    <div className="space-y-8">
      <div>
        <p className="text-xs uppercase tracking-[0.2em] text-accent-ink">{t.radar.updated(ago(s.latest, t))}</p>
        <h1 className="display mt-2 text-4xl font-bold leading-tight sm:text-5xl">{t.radar.title}</h1>
        <p className="mt-3 max-w-2xl text-ink-2">{t.radar.lead(fmtInt(s.games, lang))}</p>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatTile label={t.radar.stats.games} value={fmtInt(s.games, lang)} />
        <StatTile
          label={t.radar.stats.playing}
          value={fmtCompact(s.players_now, lang)}
          sub={
            totalDelta != null && (
              <span className="inline-flex items-center gap-1">
                <Delta value={totalDelta} /> {t.radar.stats.vsDay}
              </span>
            )
          }
        />
        <StatTile
          label={t.radar.stats.snapshots}
          value={fmtInt(s.snapshots, lang)}
          sub={t.radar.stats.since(fmtDay(s.first, lang))}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Section title={t.radar.moving} hint={t.radar.movingHint(s.mover_floor.now, s.mover_floor.before)}>
          {s.lists.moving.length ? (
            <List games={pick(s.lists.moving)} metric="delta" />
          ) : (
            <p className="py-6 text-center text-sm text-muted">{t.radar.movingEmpty}</p>
          )}
        </Section>
        <Section title={t.radar.mostPlayed} hint={t.radar.mostPlayedHint}>
          <List games={pick(s.lists.most_played)} metric="players" />
        </Section>
        <Section title={t.radar.newReleases} hint={t.radar.newReleasesHint}>
          <List games={pick(s.lists.new_releases)} metric="players" />
        </Section>
      </div>

      <Link to="/catalog" className="inline-flex items-center gap-1.5 text-sm text-accent-ink hover:underline">
        {t.radar.seeAll} <ArrowRight size={14} aria-hidden />
      </Link>
    </div>
  );
}

function List({ games, metric }: { games: Game[]; metric: "players" | "delta" }) {
  return (
    <ol className="-mx-2">
      {games.slice(0, 10).map((g, i) => (
        <GameRow key={g.id} game={g} rank={i + 1} metric={metric} />
      ))}
    </ol>
  );
}
