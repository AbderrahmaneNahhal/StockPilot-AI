import { fileURLToPath } from "node:url";
import { loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import { configDefaults, defineConfig } from "vitest/config";

export default defineConfig(({ mode }) => {
  const envDir = fileURLToPath(new URL("..", import.meta.url));
  const env = loadEnv(mode, envDir, "");
  return {
    plugins: [react(), tailwindcss()],
    envDir,
    server: {
      port: Number(env.FRONTEND_PORT || 5173),
      strictPort: true,
      fs: {
        deny: [".env", ".env.*", "*.{crt,pem,key,p12,pfx}", "**/.git/**", "**/.secrets/**", "**/storage/**", "**/data/private/**"],
      },
      proxy: Object.fromEntries(
        ["/api", "/docs", "/openapi.json"].map((path) => [
          path,
          {
            target: env.API_PROXY_TARGET || "http://127.0.0.1:8000",
            changeOrigin: true,
          },
        ]),
      ),
    },
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      exclude: [...configDefaults.exclude],
    },
  };
});
