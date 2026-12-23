/** The front page for GitHub Pages: the introduction only, as static files. */

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";

export default defineConfig({
  root: fileURLToPath(new URL("front", import.meta.url)),
  publicDir: fileURLToPath(new URL("public", import.meta.url)),
  base: "/cargogap/",
  plugins: [react(), tailwindcss()],
  build: {
    outDir: fileURLToPath(new URL("dist-front", import.meta.url)),
    emptyOutDir: true,
  },
});
