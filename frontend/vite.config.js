import { defineConfig, loadEnv } from "vite";

// The UI calls /api/*; FastAPI serves the same routes under /api, so no rewrite is needed.
// Point at another backend with TRUSTLEND_API_URL (e.g. in .env.local).
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.TRUSTLEND_API_URL || "http://127.0.0.1:8000";
  return {
    server: { proxy: { "/api": { target, changeOrigin: true } } },
    preview: { proxy: { "/api": { target, changeOrigin: true } } },
  };
});
