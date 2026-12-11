import { useQuery } from "@tanstack/react-query";
import type { Lang } from "./i18n";

/** One catalog game, as written by `horror-radar export-site` (short keys keep games.json small). */
export type Game = {
  id: number;
  n: string;
  rd: string | null; // release date
  why: "established" | "new_release" | "allowlist";
  ht: string | null; // best-ranked horror tag
  fs: string | null; // first seen in the catalog
  img: string | null; // capsule art path under IMAGE_BASE
  p: number | null; // players in the latest snapshot
  p24: number | null; // players ~24 h earlier
  d24: number | null; // relative change vs ~24 h earlier
  pk7: number | null; // 7-day peak
  rv: number | null; // store review count (English store view)
  rvp: number | null; // % positive
  rv7: number | null; // reviews added in the last 7 days
  disc?: number | null; // % off in the last store crawl (recorded from 2026-12-10)
};

export type Detail = Game & {
  tags: string[];
  players: [number, number | null][]; // [epoch seconds, players]
  own_from?: number; // epoch of our first snapshot: earlier points come from SteamCharts
  reviews: [string, number | null, number | null][]; // [date, total, % positive]
};

export type Summary = {
  generated: string;
  latest: number;
  reference: number | null;
  snapshots: number;
  first: number;
  games: number;
  players_now: number;
  players_before: number | null;
  reviews_day: string | null;
  mover_floor: { now: number; before: number };
  signal_defaults: import("./signal").Params;
  series_days: number;
  lists: { rising: number[]; moving: number[]; most_played: number[]; new_releases: number[] };
};

const DATA = `${import.meta.env.BASE_URL}data`;

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${DATA}/${path}`);
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json() as Promise<T>;
}

export const useSummary = () => useQuery({ queryKey: ["summary"], queryFn: () => getJson<Summary>("summary.json") });
export const useGames = () => useQuery({ queryKey: ["games"], queryFn: () => getJson<Game[]>("games.json") });
/** appid -> highest players in each 24-hour window, oldest first (null: no data). */
export type Series = Record<string, (number | null)[]>;
export const useSeries = () => useQuery({ queryKey: ["series"], queryFn: () => getJson<Series>("series.json") });

/** YouTube's own values for each video, from the newest daily search (never stored for long). */
export type YtVideo = { id: string; t: string; ch: string; cid: string; pub: string; v: number | null };
export type YouTube = { fetched: string; days: number; searched: number[]; games: Record<string, YtVideo[]>; partial: boolean };
/** Optional: the site goes out without it until the first YouTube run. */
export const useYouTube = () =>
  useQuery({
    queryKey: ["youtube"],
    queryFn: async () => {
      const res = await fetch(`${DATA}/youtube.json`);
      return res.ok ? ((await res.json()) as YouTube) : null;
    },
  });

export const useDetail = (id: number) =>
  useQuery({ queryKey: ["game", id], queryFn: () => getJson<Detail>(`games/${id}.json`), enabled: id > 0 });

export const steamUrl = (id: number) => `https://store.steampowered.com/app/${id}/`;
const IMAGE_BASE = "https://shared.fastly.steamstatic.com/store_item_assets/steam/apps/";
const LEGACY = "https://cdn.akamai.steamstatic.com/steam/apps/";

/**
 * Image URLs to try in order. New games only publish art under a hashed folder, which the
 * catalog records from the store search; older games also answer at the legacy fixed path.
 */
export function capsuleUrls(g: Pick<Game, "id" | "img">): string[] {
  return [g.img && IMAGE_BASE + g.img, `${LEGACY}${g.id}/capsule_231x87.jpg`, `${LEGACY}${g.id}/header.jpg`].filter(
    (u): u is string => !!u,
  );
}

export function headerUrls(g: Pick<Game, "id" | "img">): string[] {
  const hashedHeader = g.img ? IMAGE_BASE + g.img.replace(/[^/]+$/, "header.jpg") : null;
  return [hashedHeader, `${LEGACY}${g.id}/header.jpg`, g.img && IMAGE_BASE + g.img].filter(
    (u): u is string => !!u,
  );
}

const locale = (lang: Lang) => (lang === "es" ? "es-ES" : "en-US");

export const fmtInt = (n: number | null | undefined, lang: Lang) =>
  n == null ? "—" : n.toLocaleString(locale(lang));

export const fmtCompact = (n: number | null | undefined, lang: Lang) =>
  n == null
    ? "—"
    : n < 10_000
      ? n.toLocaleString(locale(lang))
      : new Intl.NumberFormat(locale(lang), { notation: "compact", maximumFractionDigits: 1 }).format(n);

export const fmtPct = (x: number | null | undefined, lang: Lang) =>
  x == null
    ? "—"
    : new Intl.NumberFormat(locale(lang), {
        style: "percent",
        maximumFractionDigits: Math.abs(x) < 0.1 ? 1 : 0,
        signDisplay: "exceptZero",
      }).format(x);

export const fmtDate = (iso: string | null | undefined, lang: Lang) =>
  iso ? new Date(`${iso}T00:00:00`).toLocaleDateString(locale(lang), { day: "numeric", month: "short", year: "numeric" }) : "—";

export const fmtDateTime = (epoch: number, lang: Lang) =>
  new Date(epoch * 1000).toLocaleString(locale(lang), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

export const fmtDay = (epoch: number, lang: Lang) =>
  new Date(epoch * 1000).toLocaleDateString(locale(lang), { day: "numeric", month: "short" });

/** A weekly report, as written by `horror-radar weekly` (Steam data only, never YouTube). */
export type WeeklyGame = { rank: number; name: string; appid: number };
export type Weekly = {
  facts: {
    week: string;
    from: string;
    to: string;
    games_tracked: number;
    rising: {
      passing: number;
      filter: { window_days: number; min_players: number; min_ratio: number };
      games: (WeeklyGame & { ratio: number; recent: number; baseline: number; young: boolean; discount_pct?: number })[];
    };
    new_releases: (WeeklyGame & { release_date: string | null; players_now: number })[];
    most_played: (WeeklyGame & { players_now: number })[];
  };
  summary: Partial<Record<Lang, string>>;
  model: string | null;
};
export const useWeeklyIndex = () =>
  useQuery({
    queryKey: ["reports"],
    queryFn: async () => {
      const res = await fetch(`${DATA}/reports/index.json`);
      return res.ok ? ((await res.json()) as string[]) : [];
    },
  });
export const useWeekly = (week: string | undefined) =>
  useQuery({
    queryKey: ["report", week],
    queryFn: () => getJson<Weekly>(`reports/${week}.json`),
    enabled: !!week,
  });
