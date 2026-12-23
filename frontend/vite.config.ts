import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const proxyTarget =
    (env["VITE_API_PROXY_TARGET"] ?? process.env["VITE_API_PROXY_TARGET"] ?? "").trim() ||
    "http://localhost:8000";

  const proxyConfig = {
    "/query": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/evals": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/health": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/chunks": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/corpus": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/crosswalk": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/feedback": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/study/": {
      target: proxyTarget,
      changeOrigin: true,
    },
    "/judgments": {
      target: proxyTarget,
      changeOrigin: true,
    },
  };

  return {
    plugins: [react()],
    resolve: {
      dedupe: ["react", "react-dom"],
    },
    server: {
      port: 5173,
      strictPort: false,
      proxy: proxyConfig,
    },
    preview: {
      port: 4173,
      proxy: proxyConfig,
    },
  };
});
