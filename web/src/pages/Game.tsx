import { ArrowLeft, ExternalLink } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { TimeChart } from "../components/TimeChart";
import { VideoList } from "../components/YouTube";
import { Delta, FallbackImg, LoadError, Loading, StatTile } from "../components/ui";
import { fmtCompact, fmtDate, fmtInt, headerUrls, steamUrl, useDetail, useYouTube } from "../data";
import { useLang } from "../i18n";

export function GamePage() {
  const { t, lang } = useLang();
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const game = useDetail(id);
  const yt = useYouTube();

  if (game.isPending) return <Loading />;
  if (game.error) return <LoadError error={t.game.notFound} />;
  const g = game.data;

  const players = g.players.map(([x, y]) => ({ x, y }));
  const reviews = g.reviews.map(([d, total]) => ({ x: Date.parse(`${d}T00:00:00Z`) / 1000, y: total }));

  return (
    <div className="space-y-6">
      <button
        onClick={() => (history.length > 1 ? navigate(-1) : navigate("/catalog"))}
        className="inline-flex items-center gap-1 text-sm text-ink-2 hover:text-ink"
      >
        <ArrowLeft size={14} aria-hidden /> {t.game.back}
      </button>

      <div className="grid gap-6 md:grid-cols-[minmax(0,460px)_1fr] md:items-start">
        <FallbackImg urls={headerUrls(g)} className="w-full rounded-xl border border-line" />
        <div>
          <p className="text-xs uppercase tracking-[0.2em] text-accent-ink">{t.reason[g.why]}</p>
          <h1 className="display mt-1 text-4xl font-bold leading-tight">{g.n}</h1>
          <dl className="mt-3 space-y-1 text-sm text-ink-2">
            {g.rd && (
              <div>
                <dt className="inline">{t.game.released} </dt>
                <dd className="inline">{fmtDate(g.rd, lang)}</dd>
              </div>
            )}
            {g.ht && (
              <div>
                <dt className="inline">{t.game.horrorTag}: </dt>
                <dd className="inline">{g.ht}</dd>
              </div>
            )}
            {g.fs && (
              <div>
                <dt className="inline">{t.game.inCatalogSince} </dt>
                <dd className="inline">{fmtDate(g.fs, lang)}</dd>
              </div>
            )}
          </dl>
          {g.tags.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-1.5">
              {g.tags.map((tag) => (
                <li
                  key={tag}
                  className={`rounded-full border px-2.5 py-0.5 text-xs ${
                    tag === g.ht ? "border-accent bg-accent-soft text-ink" : "border-line text-ink-2"
                  }`}
                >
                  {tag}
                </li>
              ))}
            </ul>
          )}
          <a
            href={steamUrl(g.id)}
            target="_blank"
            rel="noreferrer"
            className="mt-4 inline-flex items-center gap-1.5 rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-white hover:opacity-90"
          >
            {t.game.onSteam} <ExternalLink size={14} aria-hidden />
          </a>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
        <StatTile
          label={t.game.playersNow}
          value={fmtInt(g.p, lang)}
          sub={
            <span className="inline-flex items-center gap-1">
              <Delta value={g.d24} /> {t.radar.stats.vsDay}
            </span>
          }
        />
        <StatTile label={t.game.peak7} value={fmtInt(g.pk7, lang)} />
        <StatTile
          label={t.game.reviews}
          value={fmtCompact(g.rv, lang)}
          sub={[g.rvp != null && t.game.positive(g.rvp), g.rv7 != null && t.game.reviewsWeek(fmtInt(g.rv7, lang))]
            .filter(Boolean)
            .join(" · ")}
        />
      </div>

      <section className="card p-4">
        <h2 className="display text-2xl font-semibold">{t.game.playersChart}</h2>
        <p className="mt-1 text-xs text-muted">{t.game.playersChartHint}</p>
        <div className="mt-3">
          <TimeChart
            points={players}
            valueLabel={t.cols.players}
            marker={g.own_from ? { x: g.own_from, label: t.game.ownFrom } : undefined}
          />
        </div>
      </section>

      <section className="card p-4">
        <h2 className="display text-2xl font-semibold">{t.game.reviewsChart}</h2>
        <p className="mt-1 text-xs text-muted">{t.game.reviewsChartHint}</p>
        <div className="mt-3">
          <TimeChart points={reviews} valueLabel={t.cols.reviews} dayOnly cumulative height={200} />
        </div>
      </section>

      {yt.data && (
        <section className="card p-4">
          <h2 className="display text-2xl font-semibold">{t.yt.title}</h2>
          {yt.data.searched.includes(g.id) ? (
            <>
              <p className="mt-1 text-xs text-muted">{t.yt.hint}</p>
              <div className="mt-2">
                <VideoList yt={yt.data} appid={g.id} />
              </div>
            </>
          ) : (
            <p className="mt-1 text-sm text-muted">{t.yt.notSearched}</p>
          )}
        </section>
      )}

      <Link to="/catalog" className="inline-block text-sm text-ink-2 hover:text-ink">
        ← {t.nav.catalog}
      </Link>
    </div>
  );
}
