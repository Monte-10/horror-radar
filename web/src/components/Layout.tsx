import { Languages, Moon, Sun } from "lucide-react";
import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { useLang } from "../i18n";
import { currentTheme, setTheme, type Theme } from "../theme";
import { YT_TERMS } from "./YouTube";

const REPO = "https://github.com/Monte-10/horror-radar";

function Logo() {
  return (
    <svg viewBox="0 0 32 32" className="h-8 w-8 shrink-0" aria-hidden>
      <circle cx="16" cy="16" r="13" fill="none" stroke="var(--accent)" strokeWidth="1.25" opacity=".35" />
      <circle cx="16" cy="16" r="8" fill="none" stroke="var(--accent)" strokeWidth="1.25" opacity=".6" />
      <circle cx="16" cy="16" r="3" fill="none" stroke="var(--accent)" strokeWidth="1.25" />
      <path d="M16 16 L26 8" stroke="var(--ink)" strokeWidth="1.75" strokeLinecap="round" />
      <circle cx="22.5" cy="21.5" r="2" fill="var(--accent)" />
    </svg>
  );
}

export function Layout() {
  const { t, lang, setLang } = useLang();
  const [theme, setThemeState] = useState<Theme>(currentTheme());
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    setThemeState(next);
  };
  const link = ({ isActive }: { isActive: boolean }) =>
    `rounded-lg px-3 py-1.5 text-sm transition-colors ${
      isActive ? "bg-surface-2 text-ink" : "text-ink-2 hover:text-ink"
    }`;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-line bg-page/85 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
          <NavLink to="/" className="flex items-center gap-2.5">
            <Logo />
            <span className="leading-tight">
              <span className="display block text-xl font-bold">{t.appName}</span>
              <span className="hidden text-xs text-muted sm:block">{t.tagline}</span>
            </span>
          </NavLink>
          <nav className="order-3 flex w-full gap-1 sm:order-none sm:w-auto">
            <NavLink to="/" end className={link}>
              {t.nav.radar}
            </NavLink>
            <NavLink to="/weekly" className={link}>
            {t.nav.weekly}
          </NavLink>
          <NavLink to="/catalog" className={link}>
              {t.nav.catalog}
            </NavLink>
            <NavLink to="/method" className={link}>
              {t.nav.method}
            </NavLink>
          </nav>
          <div className="ml-auto flex items-center gap-1">
            <button
              onClick={() => setLang(lang === "es" ? "en" : "es")}
              className="flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-sm text-ink-2 hover:text-ink"
              aria-label={t.lang.label}
            >
              <Languages size={16} aria-hidden />
              {t.lang.switchTo}
            </button>
            <button
              onClick={toggleTheme}
              className="rounded-lg p-2 text-ink-2 hover:text-ink"
              aria-label={theme === "dark" ? t.theme.toLight : t.theme.toDark}
              title={theme === "dark" ? t.theme.toLight : t.theme.toDark}
            >
              {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
            </button>
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-4 py-6 text-xs text-muted sm:flex-row sm:justify-between">
          <p className="max-w-2xl">{t.footer}</p>
          <span className="flex flex-wrap gap-x-4 gap-y-1">
            <Link to="/method#privacy" className="text-ink-2 underline-offset-4 hover:underline">
              {t.privacy}
            </Link>
            <a href={YT_TERMS} target="_blank" rel="noopener noreferrer" className="text-ink-2 underline-offset-4 hover:underline">
              {t.yt.terms}
            </a>
            <a href={REPO} className="text-ink-2 underline-offset-4 hover:underline">
              {t.sourceCode}
            </a>
          </span>
        </div>
      </footer>
    </div>
  );
}
