export type Theme = "light" | "dark";

const KEY = "hr-theme";

function stored(): Theme | null {
  try {
    const v = localStorage.getItem(KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
}

/** Dark unless the visitor chose light before: this is a horror site. */
export function initTheme() {
  const fromUrl = new URLSearchParams(location.search).get("theme");
  if (fromUrl === "light" || fromUrl === "dark") return setTheme(fromUrl, false);
  setTheme(stored() ?? "dark", false);
}

export function setTheme(theme: Theme, remember = true) {
  document.documentElement.dataset.theme = theme;
  if (!remember) return;
  try {
    localStorage.setItem(KEY, theme);
  } catch {
    // private mode: the choice lasts for this visit only
  }
}

export const currentTheme = (): Theme =>
  document.documentElement.dataset.theme === "light" ? "light" : "dark";
