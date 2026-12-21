import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The browser talks to /api on its own address, so no CORS setup is needed:
// Vite (development) and nginx (Docker) both forward /api to the backend.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 3000, proxy: { "/api": "http://localhost:8000" } },
});
