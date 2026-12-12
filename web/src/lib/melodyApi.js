// Client for the MelodyMatch V2 backend (FastAPI, explicit DSP; no AI service, no vector database).
// Dev: the backend runs on http://127.0.0.1:8000 and allows http://localhost:5173 via CORS.
// Deploy: set VITE_API_URL to the backend address before `npm run build`.
const API_BASE_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

/** GET /api/health -> { status, songs } */
export async function getHealth() {
  const response = await fetch(`${API_BASE_URL}/api/health`);
  if (!response.ok) throw new Error(`Server status: ${response.status}`);
  return response.json();
}

/**
 * POST /api/match-melody  (multipart field "file")
 * -> { status: "success" | "ambiguous" | "no_match",
 *      reason, results: [{ id, confidence, title, artist, youtube_url }],
 *      details: [{ id, cost, key_shift, tempo_scale }],   // same order as results
 *      ai_insights,                                         // template text from the matcher, not AI
 *      analysis: { duration_s, voiced_ratio, pitch_min_midi, pitch_max_midi, voiced_steps, pitch_contour } }
 */
export async function searchMelody(audioBlob) {
  const formData = new FormData();
  const extension = audioBlob.type?.split("/")[1]?.split(";")[0] || "wav";
  formData.append("file", audioBlob, audioBlob.name || `hum.${extension}`);

  let response;
  try {
    response = await fetch(`${API_BASE_URL}/api/match-melody`, { method: "POST", body: formData });
  } catch {
    throw new Error(`Cannot reach the MelodyMatch backend at ${API_BASE_URL}. Is it running?`);
  }
  if (!response.ok) {
    let detail = "";
    try {
      detail = (await response.json()).detail || "";
    } catch {
      /* not JSON */
    }
    const error = new Error(detail ? `The backend could not use this audio: ${detail}` : `Server status: ${response.status}`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}
