const NOTE_NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"];

/** MIDI number -> note name, e.g. 69 -> A4. */
function noteName(m) {
  if (m == null) return "–";
  const r = Math.round(m);
  return NOTE_NAMES[((r % 12) + 12) % 12] + (Math.floor(r / 12) - 1);
}

const HEADLINES = {
  success: { cls: "ok", title: "Match found" },
  ambiguous: { cls: "warn", title: "Close call: several songs fit" },
  no_match: { cls: "none", title: "No confident match" },
};
const NO_MATCH_TITLES = {
  too_short: "Not enough melody heard",
  empty_catalog: "The catalogue is empty",
};

export default function Results({ data }) {
  const head = HEADLINES[data.status] || HEADLINES.no_match;
  const title = (data.status === "no_match" && NO_MATCH_TITLES[data.reason]) || head.title;
  const a = data.analysis || {};

  return (
    <div className="card results">
      <div className={`banner banner-${head.cls}`}>
        <h2>{title}</h2>
        {data.ai_insights && <p>{data.ai_insights}</p>}
      </div>

      {data.results.length > 0 && (
        <ol className="hits">
          {data.results.map((r, i) => (
            <li key={r.id} className={"hit" + (i === 0 ? " hit-top" : "")}>
              <span className="rank">{i + 1}</span>
              <div className="hit-body">
                <div className="hit-title">
                  <strong>{r.title}</strong>
                  {r.artist && <span className="muted"> · {r.artist}</span>}
                </div>
                <div
                  className="bar"
                  title="Display score from the alignment cost (100 = perfect alignment). Not a probability."
                >
                  <div className="bar-fill" style={{ width: `${Math.max(2, r.confidence)}%` }} />
                </div>
              </div>
              <span className="score">{r.confidence.toFixed(1)}</span>
              {r.youtube_url ? (
                <a className="btn btn-small" href={r.youtube_url} target="_blank" rel="noopener noreferrer">
                  ▶ Listen
                </a>
              ) : (
                <span className="btn btn-small btn-ghost" aria-disabled="true">no link</span>
              )}
            </li>
          ))}
        </ol>
      )}
      {data.results.length > 0 && (
        <p className="fineprint">
          Score = 100·exp(−(cost/0.9)²), where cost is the average pitch error per step in semitones after the
          best key and tempo shift. It ranks candidates; it is not a probability.
        </p>
      )}

      <h3 className="sub">What the analyser heard</h3>
      <dl className="stats">
        <Stat label="Recording length" value={`${a.duration_s ?? "–"} s`} />
        <Stat label="Voiced (pitched) time" value={a.voiced_ratio != null ? `${Math.round(a.voiced_ratio * 100)} %` : "–"} />
        <Stat label="Pitch range" value={`${noteName(a.pitch_min_midi)} – ${noteName(a.pitch_max_midi)}`} />
        <Stat label="Melody steps (0.1 s each)" value={a.voiced_steps ?? "–"} />
        <Stat label="Round trip" value={`${data.elapsed_s.toFixed(2)} s`} />
      </dl>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="stat">
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  );
}
