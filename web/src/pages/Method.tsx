import { useEffect, type ReactNode } from "react";
import { useLocation } from "react-router-dom";
import { YT_TERMS } from "../components/YouTube";
import { useLang } from "../i18n";

const REPO = "https://github.com/Monte-10/horror-radar";

const GOOGLE_PRIVACY = "https://policies.google.com/privacy";

function Block({ title, id, children }: { title: string; id?: string; children: ReactNode }) {
  return (
    <section id={id} className="card scroll-mt-24 p-5">
      <h2 className="display text-2xl font-semibold">{title}</h2>
      <div className="mt-2 space-y-2 text-sm leading-relaxed text-ink-2">{children}</div>
    </section>
  );
}

const A = ({ href, children }: { href: string; children: ReactNode }) => (
  <a href={href} className="text-accent-ink underline-offset-4 hover:underline">
    {children}
  </a>
);

export function MethodPage() {
  const { t, lang } = useLang();
  // HashRouter: "#/method#privacy" arrives as location.hash "#privacy".
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView();
  }, [hash, lang]);
  return (
    <div className="mx-auto max-w-3xl space-y-4">
      <h1 className="display text-4xl font-bold">{t.method.title}</h1>
      {lang === "es" ? <Es /> : <En />}
    </div>
  );
}

function Es() {
  return (
    <>
      <Block title="Qué es">
        <p>
          Un radar de los juegos de terror de Steam. Cada ~6 horas cuenta cuánta gente está jugando a cada juego del
          catálogo y guarda el número. Con esa historia se puede ver qué juegos empiezan a despegar antes de que nadie
          hable de ellos.
        </p>
        <p>
          Todo corre en GitHub Actions y los datos se guardan en el propio repositorio, así que no hay servidor ni coste.
        </p>
      </Block>
      <Block title="Qué juegos entran">
        <p>De los ~24.600 juegos de Steam con la etiqueta Terror, entran los que cumplen todo esto:</p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            El terror está entre sus 5 etiquetas más votadas por la comunidad (Horror, Psychological Horror, Survival
            Horror o Lovecraftian). Así quedan fuera los shooters con un modo zombi.
          </li>
          <li>Ya ha salido, y es un juego: no una demo, una banda sonora, un DLC o un pack.</li>
          <li>Tiene al menos 50 reseñas en la tienda, o salió hace menos de 60 días (los despegues empiezan pequeños).</li>
        </ul>
        <p>
          Hay además una lista de juegos añadidos y quitados a mano. Las reglas y su porqué están en{" "}
          <A href={`${REPO}/blob/main/docs/catalog-rules.md`}>docs/catalog-rules.md</A>.
        </p>
      </Block>
      <Block title="De dónde salen los datos">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-ink">Steam (Valve)</strong>: la búsqueda de la tienda, para el catálogo y las
            reseñas, y la Steam Web API, para los jugadores actuales.
          </li>
          <li>
            <strong className="text-ink">SteamSpy</strong> (<A href="https://steamspy.com/">steamspy.com</A>): una
            segunda opinión sobre qué es terror. Nunca añade juegos por sí solo.
          </li>
        </ul>
      </Block>
      <Block title="La señal de despegue">
        <p>
          Cada juego se compara consigo mismo, no con los demás: 300 jugadores es un pico para un juego indie y un mal día
          para Dead by Daylight. Para cada día (24 horas contadas hacia atrás desde la última foto) se guarda el máximo de
          jugadores visto, lo que esquiva el ciclo diario de mañana y noche.
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <b>Ahora</b>: la media de los últimos días de la ventana (1, 3 o 7).
          </li>
          <li>
            <b>Lo normal</b>: para cada día de la ventana, el mismo día de la semana en las dos semanas anteriores, y la
            media de todos ellos. Un lunes se compara con lunes y un sábado con sábados.
          </li>
          <li>
            <b>Crecimiento</b>: (ahora + 10) / (lo normal + 10). El +10 evita que pasar de 2 a 8 jugadores parezca un
            despegue de ×4.
          </li>
        </ul>
        <p>
          Un juego entra si supera el mínimo de jugadores y el crecimiento mínimo. Los dos se pueden mover en el radar, y
          el enlace guarda el filtro. Comparar con el mismo día de la semana importa: los fines de semana suben a casi
          todos los juegos hasta un ×1,3 o ×1,5, y comparando con todos los días cada lunes salían el doble de
          “despegues”, Lethal Company incluido.
        </p>
      </Block>
      <Block title="Límites">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            Una foto cada ~6 horas no ve los picos entre fotos. El planificador de GitHub, además, a veces llega tarde.
          </li>
          <li>
            Las reseñas son las que la tienda enseña en inglés, no el total en todos los idiomas: sirven para ver
            crecimiento, no como cifra absoluta.
          </li>
          <li>
            Las rebajas de Steam suben a muchos juegos a la vez. Desde el 10 de diciembre de 2026 el radar marca los juegos
            rebajados; antes no se sabe.
          </li>
          <li>
            La historia anterior al 7 de diciembre de 2026 viene de SteamCharts, descargada una sola vez y muestreada como
            nuestras fotos. Lo anterior a 30 días solo existe allí como media mensual y no se usa.
          </li>
        </ul>
      </Block>
      <Block title="YouTube">
        <p>
          Cada día se buscan en YouTube los juegos que despegan y los estrenos más jugados: los vídeos más vistos de los
          últimos 7 días cuyo título nombra el juego. Se muestran tal cual los da YouTube (título, canal, fecha y
          visitas), con enlace a cada vídeo. No se suman visitas ni se puntúan canales, y los datos no se guardan: se
          renuevan cada día y nunca entran en el repositorio, como piden las normas de la API de YouTube.
        </p>
        <p>
          La búsqueda es por nombre: un vídeo que no nombra el juego en el título no aparece, y un juego con un nombre
          muy común (INSIDE, Capsule Hotel) puede traer vídeos de otra cosa. Para esos hay búsquedas a mano en{" "}
          <A href={`${REPO}/blob/main/config/youtube_queries.csv`}>config/youtube_queries.csv</A>.
        </p>
      </Block>
      <Block title="Privacidad" id="privacy">
        <p>
          Esta web no recoge ningún dato de quien la visita: no hay cookies, ni analítica, ni formularios, ni cuentas.
          Es una página estática en GitHub Pages; GitHub registra las visitas como cualquier servidor web. Las fuentes se
          cargan de Google Fonts y las imágenes de los juegos del servidor de Steam, así que esos servicios ven tu
          dirección IP al cargarlas.
        </p>
        <p>
          Usa los servicios de la API de YouTube. Al usar las partes con datos de YouTube aceptas las{" "}
          <A href={YT_TERMS}>Condiciones de servicio de YouTube</A>, y se aplica la{" "}
          <A href={GOOGLE_PRIVACY}>Política de privacidad de Google</A>.
        </p>
      </Block>
      <Block title="Código y datos">
        <p>
          Todo es abierto: <A href={REPO}>github.com/Monte-10/horror-radar</A>. Los datos son ficheros Parquet que se
          pueden consultar con DuckDB.
        </p>
      </Block>
    </>
  );
}

function En() {
  return (
    <>
      <Block title="What it is">
        <p>
          A radar for Steam horror games. About every 6 hours it counts how many people are playing each game in the
          catalog and keeps the number. With that history you can see which games start taking off before anyone covers
          them.
        </p>
        <p>Everything runs on GitHub Actions and the data lives in the repository itself: no server, no cost.</p>
      </Block>
      <Block title="Which games are in">
        <p>Of the ~24,600 Steam games tagged Horror, a game is in when all of this holds:</p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            Horror is among its 5 most-voted community tags (Horror, Psychological Horror, Survival Horror or
            Lovecraftian). That leaves out shooters with a zombie mode.
          </li>
          <li>It is out, and it is a game: not a demo, soundtrack, DLC or bundle.</li>
          <li>It has at least 50 store reviews, or came out in the last 60 days (breakouts start small).</li>
        </ul>
        <p>
          A hand-kept list adds and removes games on top. The rules and the reasoning are in{" "}
          <A href={`${REPO}/blob/main/docs/catalog-rules.md`}>docs/catalog-rules.md</A>.
        </p>
      </Block>
      <Block title="Where the data comes from">
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <strong className="text-ink">Steam (Valve)</strong>: the store search, for the catalog and reviews, and the
            Steam Web API, for current players.
          </li>
          <li>
            <strong className="text-ink">SteamSpy</strong> (<A href="https://steamspy.com/">steamspy.com</A>): a second
            opinion on what counts as horror. It never adds a game on its own.
          </li>
        </ul>
      </Block>
      <Block title="The take-off signal">
        <p>
          Each game is compared with itself, not with the others: 300 players is a peak for an indie game and a bad day
          for Dead by Daylight. For each day (24 hours counted back from the latest snapshot) we keep the highest player
          count seen, which sidesteps the morning-and-night cycle.
        </p>
        <ul className="list-disc space-y-1 pl-5">
          <li>
            <b>Now</b>: the mean over the window's last days (1, 3 or 7).
          </li>
          <li>
            <b>Normal</b>: for each day of the window, the same weekday in the two weeks before, and the mean of those. A
            Monday is compared with Mondays and a Saturday with Saturdays.
          </li>
          <li>
            <b>Growth</b>: (now + 10) / (normal + 10). The +10 keeps 2 → 8 players from looking like a ×4 take-off.
          </li>
        </ul>
        <p>
          A game makes the list when it clears both the minimum players and the minimum growth. Both can be moved on the
          radar, and the link keeps the filter. Comparing with the same weekday matters: weekends lift almost every game by
          up to ×1.3–×1.5, and against all days every Monday showed twice as many “take-offs”, Lethal Company included.
        </p>
      </Block>
      <Block title="Limits">
        <ul className="list-disc space-y-1 pl-5">
          <li>One snapshot every ~6 hours misses peaks in between, and GitHub's scheduler is sometimes late.</li>
          <li>
            Review counts are the ones the store shows in English, not the all-language total: good for growth, not as an
            absolute number.
          </li>
          <li>
            Steam sales lift many games at once. From 10 December 2026 the radar marks discounted games; before that it
            cannot tell.
          </li>
          <li>
            History before 7 December 2026 comes from SteamCharts, downloaded once and sampled like our own snapshots.
            Anything older than 30 days only exists there as a monthly average and is not used.
          </li>
        </ul>
      </Block>
      <Block title="YouTube">
        <p>
          Every day, YouTube is searched for the games taking off and the most-played new releases: the most-viewed videos
          of the last 7 days whose title names the game. They are shown as YouTube gives them (title, channel, date and
          views), linking to each video. Views are not added up and channels are not scored, and the data is not kept: it
          is refreshed daily and never enters the repository, as YouTube's API policies require.
        </p>
        <p>
          The search is by name: a video that does not name the game in its title does not appear, and a game with a very
          common name (INSIDE, Capsule Hotel) may bring videos about something else. Those get a hand-written search in{" "}
          <A href={`${REPO}/blob/main/config/youtube_queries.csv`}>config/youtube_queries.csv</A>.
        </p>
      </Block>
      <Block title="Privacy" id="privacy">
        <p>
          This site collects no data about its visitors: no cookies, no analytics, no forms, no accounts. It is a static
          page on GitHub Pages; GitHub logs visits like any web server. Fonts load from Google Fonts and game images from
          Steam's servers, so those services see your IP address when they load.
        </p>
        <p>
          It uses YouTube API Services. By using the parts with YouTube data you agree to the{" "}
          <A href={YT_TERMS}>YouTube Terms of Service</A>, and the <A href={GOOGLE_PRIVACY}>Google Privacy Policy</A>{" "}
          applies.
        </p>
      </Block>
      <Block title="Code and data">
        <p>
          All open: <A href={REPO}>github.com/Monte-10/horror-radar</A>. The data is Parquet files you can query with
          DuckDB.
        </p>
      </Block>
    </>
  );
}
