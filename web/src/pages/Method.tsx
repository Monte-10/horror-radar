import type { ReactNode } from "react";
import { useLang } from "../i18n";

const REPO = "https://github.com/Monte-10/horror-radar";

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card p-5">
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
            “En movimiento” es crecimiento bruto frente a hace un día. La señal de despegue de verdad, comparando cada juego
            con su propia historia, llega en la fase 2.
          </li>
        </ul>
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
      <Block title="Limits">
        <ul className="list-disc space-y-1 pl-5">
          <li>One snapshot every ~6 hours misses peaks in between, and GitHub's scheduler is sometimes late.</li>
          <li>
            Review counts are the ones the store shows in English, not the all-language total: good for growth, not as an
            absolute number.
          </li>
          <li>
            “Moving” is raw growth against a day earlier. The real take-off signal, comparing each game with its own
            history, comes in phase 2.
          </li>
        </ul>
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
