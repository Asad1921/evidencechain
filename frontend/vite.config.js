import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In GitHub Pages the site lives at /<repo-name>/
// VITE_BASE_PATH is injected by the deploy workflow; defaults to "/" for local dev.
const base = process.env.VITE_BASE_PATH || "/";

const devServer = {
  host: "127.0.0.1",
  port: 5173,
  strictPort: true,
  proxy: { "/api": "http://127.0.0.1:8000" },
};

export default defineConfig({
  plugins: [react()],
  base,
  server: devServer,
  preview: devServer,
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
