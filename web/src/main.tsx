import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { lazy, StrictMode, Suspense, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter, Route, Routes, useLocation } from "react-router-dom";
import { Layout } from "./components/Layout";
import { LangProvider } from "./i18n";
import "./index.css";
import { CatalogPage } from "./pages/Catalog";
import { MethodPage } from "./pages/Method";
import { RadarPage } from "./pages/Radar";
import { WeeklyPage } from "./pages/Weekly";
import { initTheme } from "./theme";

// The game page carries the charting library: load it only when a game is opened.
const GamePage = lazy(() => import("./pages/Game").then((m) => ({ default: m.GamePage })));

initTheme();
const queryClient = new QueryClient({ defaultOptions: { queries: { staleTime: 5 * 60_000, retry: 1 } } });

function ScrollToTop() {
  const { pathname } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);
  return null;
}

// Hash routes: GitHub Pages has no server-side rewrites, so /#/game/123 is a link that always works.
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <LangProvider>
        <HashRouter>
          <ScrollToTop />
          <Routes>
            <Route element={<Layout />}>
              <Route index element={<RadarPage />} />
              <Route path="weekly" element={<WeeklyPage />} />
              <Route path="weekly/:week" element={<WeeklyPage />} />
              <Route path="catalog" element={<CatalogPage />} />
              <Route
                path="game/:id"
                element={
                  <Suspense fallback={null}>
                    <GamePage />
                  </Suspense>
                }
              />
              <Route path="method" element={<MethodPage />} />
              <Route path="*" element={<RadarPage />} />
            </Route>
          </Routes>
        </HashRouter>
      </LangProvider>
    </QueryClientProvider>
  </StrictMode>,
);
