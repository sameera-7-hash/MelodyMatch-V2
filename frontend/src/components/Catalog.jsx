import { useMemo, useState } from "react";

export default function Catalog({ songs, online }) {
  const [q, setQ] = useState("");
  const shown = useMemo(() => {
    const s = q.trim().toLowerCase();
    return s ? songs.filter((x) => `${x.title} ${x.artist} ${x.id}`.toLowerCase().includes(s)) : songs;
  }, [songs, q]);

  return (
    <div className="card catalog">
      <div className="catalog-head">
        <h2>Song catalogue</h2>
        <span className="muted">{songs.length}</span>
      </div>
      {!online ? (
        <p className="muted">
          Start the backend to see the catalogue:
          <code className="block">python -m uvicorn mm2.api:create_app --factory --port 8000</code>
        </p>
      ) : songs.length === 0 ? (
        <p className="muted">
          No songs yet. Add some with <code>python -m scripts.ingest</code> (see README-COMMANDS.md).
        </p>
      ) : (
        <>
          <input
            className="search"
            type="search"
            placeholder="Filter songs…"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            aria-label="Filter songs"
          />
          <ul className="song-list">
            {shown.map((s) => (
              <li key={s.id}>
                <span className="song-title">{s.title}</span>
                <span className="muted song-artist">{s.artist || s.id}</span>
              </li>
            ))}
            {shown.length === 0 && <li className="muted">No song matches “{q}”.</li>}
          </ul>
        </>
      )}
    </div>
  );
}
