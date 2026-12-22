import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";
import { fileURLToPath, URL } from "node:url";

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    port: Number(process.env.RACKLOOM_INTERFACE_PORT || 5173),
    strictPort: true,
    proxy: {
      "/api": {
        target:
          process.env.RACKLOOM_API ??
          `http://127.0.0.1:${process.env.RACKLOOM_PORT || 8000}`,
        changeOrigin: true,
      },
    },
  },
});
