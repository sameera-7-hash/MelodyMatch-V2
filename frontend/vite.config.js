import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Minimal test UI. The main web app is ../../melodymatch-frontend (the V1 design) on port 5173;
// this one uses 5174 so both can run. The browser talks only to Vite, which forwards /api/* to
// the FastAPI server. Override the target with:  MM2_API=http://host:port npm run dev
const api = process.env.MM2_API || "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: { "/api": { target: api, changeOrigin: true } },
  },
});
