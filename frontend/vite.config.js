import { defineConfig } from "vite";
import tailwindcss from "@tailwindcss/vite";
const proxy = {
  "/api": "http://127.0.0.1:8010",
  "/health": "http://127.0.0.1:8010",
};
export default defineConfig({
  plugins: [tailwindcss()],
  server: { host: "127.0.0.1", port: 5173, strictPort: true, proxy },
  preview: { proxy },
});
