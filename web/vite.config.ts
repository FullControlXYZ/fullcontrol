import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev flow: Vite on 5173 proxies /api and /health to the FastAPI service on
// 8100, so the frontend uses relative paths everywhere. Production is served
// by FastAPI itself (see services/api/app/main.py), so the same relative
// paths work there unchanged.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8100",
        changeOrigin: false,
      },
      "/health": {
        target: "http://127.0.0.1:8100",
        changeOrigin: false,
      },
    },
  },
});
