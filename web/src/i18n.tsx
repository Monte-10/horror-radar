import { createContext, useContext, useState, type ReactNode } from "react";

export type Lang = "es" | "en";

const es = {
  appName: "Horror Radar",
  tagline: "El terror de Steam, vigilado cada 6 horas",
  nav: { radar: "Radar", catalog: "Catálogo", method: "Cómo funciona" },
  theme: { toLight: "Cambiar a modo claro", toDark: "Cambiar a modo oscuro" },
  lang: { switchTo: "English", label: "Switch to English" },
  footer:
    "Datos: Steam (Valve), SteamSpy, SteamCharts y YouTube. Proyecto personal sin relación con Valve ni con YouTube. Los nombres de los juegos son marcas de sus dueños.",
  sourceCode: "Código y datos en GitHub",
  privacy: "Privacidad",
  loading: "Cargando…",
  loadError: "No se han podido cargar los datos.",
  yt: {
    title: "En YouTube esta semana",
    hint: "Los vídeos más vistos de los últimos 7 días cuyo título nombra el juego, con las visitas que da YouTube.",
    topLine: (views: string, ch: string) => `YouTube: el más visto de la semana, ${views} visitas (${ch})`,
    noneLine: "YouTube: ningún vídeo esta semana",
    none: "YouTube no devuelve vídeos de los últimos 7 días con el nombre del juego en el título.",
    views: (n: string) => `${n} visitas`,
    source: (when: string) => `Datos de la API de YouTube, consultados el ${when}. Se renuevan cada día y no se guardan.`,
    terms: "Condiciones de servicio de YouTube",
    notSearched: "Solo se busca en YouTube a diario para los juegos que despegan y los estrenos más jugados.",
  },
  radar: {
    title: "Qué se juega en el terror de Steam",
    lead: (games: string) =>
      `${games} juegos de terror, con sus jugadores contados cada 6 horas. Esto es lo que se mueve.`,
    updated: (ago: string) => `Última foto ${ago}`,
    stats: {
      games: "Juegos vigilados",
      playing: "Jugando ahora",
      snapshots: "Fotos tomadas",
      since: (date: string) => `desde el ${date}`,
      vsDay: "frente a hace un día",
    },
    moving: "En movimiento",
    movingHint: (now: number, before: number) =>
      `Crecimiento frente a hace ~24 h, con al menos ${now} jugadores ahora y ${before} antes. Es crecimiento bruto: la señal de despegue llega en la fase 2.`,
    movingEmpty: "Hace falta al menos un día de datos para comparar.",
    rising: {
      title: "Despegando",
      hint: (w: number, b: number) =>
        `Jugadores medios de los últimos ${w === 1 ? "día" : `${w} días`} frente a los mismos días de la semana en las ${b / 7} semanas anteriores. Cada juego se compara consigo mismo.`,
      window: "Ventana",
      days: (n: number) => (n === 1 ? "1 día" : `${n} días`),
      minPlayers: "Mínimo de jugadores",
      minRatio: "Crecimiento mínimo",
      onlyNew: "Solo estrenos",
      reset: "Restablecer",
      count: (n: string) => `${n} juegos pasan el filtro`,
      none: "Ningún juego pasa el filtro. Prueba a bajar el mínimo de jugadores o el crecimiento.",
      young: "poca historia",
      youngHint: "Menos de 3 días con los que comparar: la comparación es menos fiable.",
      sale: (pct: number) => `rebaja −${pct} %`,
      saleHint: "Está rebajado en la tienda: la subida puede deberse al descuento y no a que se esté hablando del juego.",
      from: (a: string, b: string) => `${a} → ${b} jugadores`,
      sparkHint: "Últimos 30 días; en rojo, la ventana comparada.",
    },
    mostPlayed: "Los más jugados ahora",
    mostPlayedHint: "Jugadores en la última foto.",
    newReleases: "Estrenos a vigilar",
    newReleasesHint: "Salidos en los últimos 60 días, por jugadores ahora.",
    seeAll: "Ver el catálogo completo",
  },
  catalog: {
    title: "Catálogo",
    lead: (n: string) =>
      `${n} juegos en los que el terror es lo principal. Cada uno está aquí por una regla, explicada en “Cómo funciona”.`,
    search: "Buscar un juego…",
    all: "Todos",
    established: "Consolidados",
    newRelease: "Estrenos",
    results: (n: string) => `${n} juegos`,
    none: "Ningún juego coincide.",
    page: (a: number, b: number) => `Página ${a} de ${b}`,
    floorNote: (now: number, before: number) =>
      `Ordenando por cambio en 24 h: solo juegos con al menos ${now} jugadores ahora y ${before} hace un día.`,
    prev: "Anterior",
    next: "Siguiente",
  },
  cols: {
    game: "Juego",
    players: "Jugadores",
    d24: "24 h",
    peak7: "Pico 7 d",
    reviews: "Reseñas",
    positive: "Positivas",
    release: "Salida",
  },
  reason: {
    established: "Consolidado",
    new_release: "Estreno",
    allowlist: "Añadido a mano",
  },
  game: {
    back: "Volver",
    onSteam: "Ver en Steam",
    released: "Salió el",
    inCatalogSince: "En el catálogo desde el",
    horrorTag: "Etiqueta de terror",
    playersNow: "Jugadores ahora",
    peak7: "Pico en 7 días",
    reviews: "Reseñas",
    reviewsWeek: (n: string) => `${n} esta semana`,
    positive: (p: number) => `${p}% positivas`,
    playersChart: "Jugadores a lo largo del tiempo",
    playersChartHint:
      "Una foto cada ~6 horas: los picos entre fotos no se ven. Antes de la línea discontinua, datos de SteamCharts muestreados igual. Hora en tu zona horaria.",
    ownFrom: "fotos propias →",
    reviewsChart: "Reseñas acumuladas",
    reviewsChartHint: "Recuento de la tienda en inglés, una vez al día.",
    fewPoints: "Aún no hay suficientes datos para una curva.",
    asTable: "Ver como tabla",
    asChart: "Ver como gráfico",
    when: "Cuándo",
    notFound: "Este juego no está en el catálogo.",
  },
  method: {
    title: "Cómo funciona",
  },
  time: {
    justNow: "hace un momento",
    hours: (n: number) => (n === 1 ? "hace 1 hora" : `hace ${n} horas`),
    days: (n: number) => (n === 1 ? "hace 1 día" : `hace ${n} días`),
  },
};

export type Dict = typeof es;

const en: Dict = {
  appName: "Horror Radar",
  tagline: "Steam horror, watched every 6 hours",
  nav: { radar: "Radar", catalog: "Catalog", method: "How it works" },
  theme: { toLight: "Switch to light mode", toDark: "Switch to dark mode" },
  lang: { switchTo: "Español", label: "Cambiar a español" },
  footer:
    "Data: Steam (Valve), SteamSpy, SteamCharts and YouTube. A personal project, not affiliated with Valve or YouTube. Game names are trademarks of their owners.",
  sourceCode: "Code and data on GitHub",
  privacy: "Privacy",
  loading: "Loading…",
  loadError: "The data could not be loaded.",
  yt: {
    title: "On YouTube this week",
    hint: "The most-viewed videos of the last 7 days whose title names the game, with YouTube's view counts.",
    topLine: (views: string, ch: string) => `YouTube: week's most viewed, ${views} views (${ch})`,
    noneLine: "YouTube: no videos this week",
    none: "YouTube returns no videos from the last 7 days with the game's name in the title.",
    views: (n: string) => `${n} views`,
    source: (when: string) => `Data from the YouTube API, fetched on ${when}. Refreshed daily and not kept.`,
    terms: "YouTube Terms of Service",
    notSearched: "YouTube is searched daily only for the games taking off and the most-played new releases.",
  },
  radar: {
    title: "What Steam horror is playing",
    lead: (games: string) =>
      `${games} horror games, their players counted every 6 hours. This is what is moving.`,
    updated: (ago: string) => `Last snapshot ${ago}`,
    stats: {
      games: "Games tracked",
      playing: "Playing now",
      snapshots: "Snapshots taken",
      since: (date: string) => `since ${date}`,
      vsDay: "vs. a day earlier",
    },
    moving: "Moving",
    movingHint: (now: number, before: number) =>
      `Growth against ~24 h earlier, with at least ${now} players now and ${before} before. Raw growth: the take-off signal comes in phase 2.`,
    movingEmpty: "At least a day of data is needed to compare.",
    rising: {
      title: "Taking off",
      hint: (w: number, b: number) =>
        `Average players over the last ${w === 1 ? "day" : `${w} days`} against the same weekdays in the ${b / 7} weeks before. Each game is compared with itself.`,
      window: "Window",
      days: (n: number) => (n === 1 ? "1 day" : `${n} days`),
      minPlayers: "Minimum players",
      minRatio: "Minimum growth",
      onlyNew: "New releases only",
      reset: "Reset",
      count: (n: string) => `${n} games pass the filter`,
      none: "No game passes the filter. Try a lower minimum of players or growth.",
      young: "little history",
      youngHint: "Under 3 days of baseline: the comparison is less reliable.",
      sale: (pct: number) => `−${pct}% sale`,
      saleHint: "On sale in the store: the jump may come from the discount rather than from people talking about the game.",
      from: (a: string, b: string) => `${a} → ${b} players`,
      sparkHint: "Last 30 days; in red, the window being compared.",
    },
    mostPlayed: "Most played now",
    mostPlayedHint: "Players in the latest snapshot.",
    newReleases: "New releases to watch",
    newReleasesHint: "Released in the last 60 days, by players now.",
    seeAll: "See the full catalog",
  },
  catalog: {
    title: "Catalog",
    lead: (n: string) =>
      `${n} games where horror is the point. Each one is here because of a rule, explained in “How it works”.`,
    search: "Search a game…",
    all: "All",
    established: "Established",
    newRelease: "New releases",
    results: (n: string) => `${n} games`,
    none: "No game matches.",
    page: (a: number, b: number) => `Page ${a} of ${b}`,
    floorNote: (now: number, before: number) =>
      `Sorting by 24 h change: only games with at least ${now} players now and ${before} a day earlier.`,
    prev: "Previous",
    next: "Next",
  },
  cols: {
    game: "Game",
    players: "Players",
    d24: "24 h",
    peak7: "7-day peak",
    reviews: "Reviews",
    positive: "Positive",
    release: "Released",
  },
  reason: {
    established: "Established",
    new_release: "New release",
    allowlist: "Added by hand",
  },
  game: {
    back: "Back",
    onSteam: "View on Steam",
    released: "Released",
    inCatalogSince: "In the catalog since",
    horrorTag: "Horror tag",
    playersNow: "Players now",
    peak7: "7-day peak",
    reviews: "Reviews",
    reviewsWeek: (n: string) => `${n} this week`,
    positive: (p: number) => `${p}% positive`,
    playersChart: "Players over time",
    playersChartHint:
      "One snapshot every ~6 hours: peaks between snapshots are missed. Before the dashed line, SteamCharts data sampled the same way. Times in your time zone.",
    ownFrom: "own snapshots →",
    reviewsChart: "Total reviews",
    reviewsChartHint: "The English store count, once a day.",
    fewPoints: "Not enough data for a curve yet.",
    asTable: "Show as table",
    asChart: "Show as chart",
    when: "When",
    notFound: "This game is not in the catalog.",
  },
  method: {
    title: "How it works",
  },
  time: {
    justNow: "just now",
    hours: (n: number) => (n === 1 ? "1 hour ago" : `${n} hours ago`),
    days: (n: number) => (n === 1 ? "1 day ago" : `${n} days ago`),
  },
};

const DICTS: Record<Lang, Dict> = { es, en };
const KEY = "hr-lang";

function initialLang(): Lang {
  try {
    const v = localStorage.getItem(KEY);
    if (v === "es" || v === "en") return v;
  } catch {
    // no storage: fall through to the browser language
  }
  return navigator.language?.toLowerCase().startsWith("es") ? "es" : "en";
}

type Ctx = { lang: Lang; t: Dict; setLang: (l: Lang) => void };
const LangContext = createContext<Ctx>({ lang: "es", t: es, setLang: () => {} });

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(initialLang);
  const setLang = (l: Lang) => {
    setLangState(l);
    document.documentElement.lang = l;
    try {
      localStorage.setItem(KEY, l);
    } catch {
      // private mode
    }
  };
  document.documentElement.lang = lang;
  return <LangContext.Provider value={{ lang, t: DICTS[lang], setLang }}>{children}</LangContext.Provider>;
}

export const useLang = () => useContext(LangContext);
export const useT = () => useContext(LangContext).t;
