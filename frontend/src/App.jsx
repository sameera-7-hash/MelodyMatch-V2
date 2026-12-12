import { useCallback, useEffect, useState } from "react";
import { getCatalog, getHealth, matchMelody } from "./api.js";
import Capture from "./components/Capture.jsx";
import Results from "./components/Results.jsx";
import Catalog from "./components/Catalog.jsx";
import HowItWorks from "./components/HowItWorks.jsx";

export default function App() {
  const [health, setHealth] = useState({ state: "checking" });
  const [songs, setSongs] = useState([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const h = await getHealth();
      setHealth({ state: "online", songs: h.songs });
      const c = await getCatalog();
      setSongs(c.songs || []);
    } catch (e) {
      setHealth({ state: "offline", message: e.message });
      setSongs([]);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function submit(blob, filename) {
    setBusy(true);
    setError("");
    setResult(null);
    const t0 = performance.now();
    try {
      const r = await matchMelody(blob, filename);
      setResult({ ...r, elapsed_s: (performance.now() - t0) / 1000 });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">♪</span>
          <div>
            <h1>MelodyMatch</h1>
            <p className="tagline">Hum a tune. Find the song.</p>
          </div>
        </div>
        <ApiStatus health={health} onRetry={refresh} />
      </header>

      <main className="layout">
        <section className="main-col">
          <Capture disabled={busy || health.state !== "online"} busy={busy} onSubmit={submit} />
          {error && (
            <div className="card alert alert-error" role="alert">
              <strong>Something went wrong.</strong> {error}
            </div>
          )}
          {busy && (
            <div className="card analysing" aria-live="polite">
              <span className="spinner" aria-hidden="true" /> Listening to your melody and comparing it with
              every song…
            </div>
          )}
          {result && <Results data={result} />}
          <HowItWorks />
        </section>
        <aside className="side-col">
          <Catalog songs={songs} online={health.state === "online"} />
        </aside>
      </main>

      <footer className="footer">
        MelodyMatch V2 · explicit signal processing (YIN pitch tracking, harmonic salience, subsequence DTW) ·
        API docs at <a href="/docs" onClick={(e) => apiDocs(e)}>/docs</a>
      </footer>
    </div>
  );
}

function apiDocs(e) {
  // /docs lives on the FastAPI server, not on Vite.
  e.preventDefault();
  const base = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000";
  window.open(base.replace(/\/$/, "") + "/docs", "_blank", "noopener");
}

function ApiStatus({ health, onRetry }) {
  if (health.state === "checking") return <span className="pill">Connecting…</span>;
  if (health.state === "offline")
    return (
      <span className="pill pill-bad" title={health.message}>
        API offline <button className="link-btn" onClick={onRetry}>retry</button>
      </span>
    );
  return (
    <span className="pill pill-ok">
      <span className="dot" aria-hidden="true" /> API online · {health.songs} songs
    </span>
  );
}
