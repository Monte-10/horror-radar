import { ExternalLink } from "lucide-react";
import { fmtCompact, fmtInt, type YouTube } from "../data";
import { useLang } from "../i18n";

export const YT_TERMS = "https://www.youtube.com/t/terms";
const watch = (id: string) => `https://www.youtube.com/watch?v=${id}`;
const channel = (id: string) => `https://www.youtube.com/channel/${id}`;

function fmtWhen(iso: string, lang: string) {
  return new Date(iso).toLocaleDateString(lang === "es" ? "es-ES" : "en-US", { day: "numeric", month: "short" });
}

/** One line under a game in the radar: YouTube's most-viewed video of the week, or none. */
export function TopVideoLine({ yt, appid }: { yt: YouTube | null | undefined; appid: number }) {
  const { t, lang } = useLang();
  if (!yt || !yt.searched.includes(appid)) return null;
  const top = yt.games[String(appid)]?.[0];
  return (
    <span className="block truncate text-[11px] text-muted">
      {top ? t.yt.topLine(top.v == null ? "?" : fmtCompact(top.v, lang), top.ch) : t.yt.noneLine}
    </span>
  );
}

/** The game page section: YouTube's values for each video, as YouTube gives them. */
export function VideoList({ yt, appid }: { yt: YouTube; appid: number }) {
  const { t, lang } = useLang();
  const videos = yt.games[String(appid)] ?? [];
  return (
    <div>
      {videos.length ? (
        <ol className="divide-y divide-line">
          {videos.map((v) => (
            <li key={v.id} className="flex items-baseline gap-3 py-2">
              <span className="min-w-0 flex-1">
                <a
                  href={watch(v.id)}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex max-w-full items-baseline gap-1 text-sm hover:text-accent-ink"
                >
                  <span className="truncate">{v.t}</span>
                  <ExternalLink size={11} className="shrink-0 text-muted" aria-hidden />
                </a>
                <span className="block text-xs text-muted">
                  <a href={channel(v.cid)} target="_blank" rel="noopener noreferrer" className="hover:underline">
                    {v.ch}
                  </a>
                  {" · "}
                  {fmtWhen(v.pub, lang)}
                </span>
              </span>
              <span className="shrink-0 text-right text-sm tabular">{t.yt.views(fmtInt(v.v, lang))}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="py-4 text-sm text-muted">{t.yt.none}</p>
      )}
      <p className="mt-3 text-[11px] leading-relaxed text-muted">
        {t.yt.source(fmtWhen(yt.fetched, lang))}{" "}
        <a href={YT_TERMS} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">
          {t.yt.terms}
        </a>
      </p>
    </div>
  );
}
