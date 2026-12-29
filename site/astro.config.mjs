import { defineConfig } from "astro/config";

// On Vercel the same path is sent on by vercel.json.
const desk = { target: process.env.DESK ?? "http://91.90.80.176:8092", rewrite: (p) => p.replace("/api/jobs", "") || "/" };
const records = { target: "http://91.90.80.176:8090", rewrite: (p) => p.replace("/api/records", "") };

export default defineConfig({
  site: "https://apodikt.vercel.app",
  trailingSlash: "never",
  build: { format: "file", inlineStylesheets: "never" },
  prefetch: { prefetchAll: true, defaultStrategy: "viewport" },
  devToolbar: { enabled: false },
  vite: {
    worker: { format: "es" },
    build: { target: "es2022", assetsInlineLimit: 0 },
    server: { fs: { allow: [".."] }, proxy: { "/api/jobs": desk, "/api/records": records } },
  },
});
