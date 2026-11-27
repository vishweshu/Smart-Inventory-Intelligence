import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const proxyTarget = process.env.VITE_PROXY_TARGET || "http://127.0.0.1:18421";

export default defineConfig({
  plugins: [react()],

  // In production (Render Static Site), VITE_API_URL is set to the backend URL.
  // The browser calls it directly, so no server-side proxy is needed.
  // In development, the Vite dev server proxies /api to localhost backend.
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: proxyTarget,
        changeOrigin: true,
      },
      "/health": {
        target: proxyTarget,
        changeOrigin: true,
      },
    },
  },

  build: {
    // Chunk vendor libraries for better caching
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ["react", "react-dom", "react-router-dom"],
          query: ["@tanstack/react-query"],
          charts: ["recharts"],
          icons: ["lucide-react"],
        },
      },
    },
    // Warn only if chunks exceed 1 MB
    chunkSizeWarningLimit: 1000,
  },
});
