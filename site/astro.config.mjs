import { defineConfig } from "astro/config";

export default defineConfig({
  site: "https://apodikt.vercel.app",
  trailingSlash: "never",
  build: { format: "file", inlineStylesheets: "never" },
  prefetch: { prefetchAll: true, defaultStrategy: "viewport" },
  devToolbar: { enabled: false },
  vite: { worker: { format: "es" }, build: { target: "es2022", assetsInlineLimit: 0 } },
});
