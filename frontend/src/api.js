// Thin client for the FastAPI backend (mm2/api.py).
// Dev: requests go to /api on the Vite server, which proxies them to FastAPI (vite.config.js).
// Production build: set VITE_API_URL=http://your-api-host:8000 before `npm run build`.
const BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

async function request(path, options) {
  let res;
  try {
    res = await fetch(BASE + path, options);
  } catch {
    throw new Error("Cannot reach the MelodyMatch API. Is the backend running on port 8000?");
  }
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* non-JSON error page */
  }
  if (!res.ok) {
    const detail = body && body.detail ? body.detail : `HTTP ${res.status}`;
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return body;
}

/** GET /api/health -> { status, songs } */
export const getHealth = () => request("/api/health");

/** GET /api/catalog -> { songs: [{ id, title, artist, youtube_url }] } */
export const getCatalog = () => request("/api/catalog");

/** POST /api/match-melody (multipart field "file")
 *  -> { status, reason, results[], ai_insights, analysis } */
export function matchMelody(blob, filename) {
  const form = new FormData();
  form.append("file", blob, filename);
  return request("/api/match-melody", { method: "POST", body: form });
}
