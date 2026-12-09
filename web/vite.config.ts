import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// GitHub Pages serves the project at /horror-radar/; locally it lives at /.
export default defineConfig(({ command }) => ({
  base: command === "build" ? "/horror-radar/" : "/",
  plugins: [react(), tailwindcss()],
}));
