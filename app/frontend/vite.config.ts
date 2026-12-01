import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// Khi phát triển: giao diện chạy ở 5173, API chuyển tiếp sang máy chủ Python 8765
export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": path.resolve(__dirname, "src") } },
  server: { proxy: { "/api": "http://127.0.0.1:8765" } },
  build: { outDir: "dist", emptyOutDir: true },
});
