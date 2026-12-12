// Music vectors drawn in code, in the page's ink and one accent.
//  HeroScore    a hummed wave drifting onto a staff and settling into printed notes (what the product does)
//  PianoKeys    C3 to C5; the note being hummed lights up, the hum's range is shaded after a search
//  VinylRecord  the matched song as an object; muted before the first search
import { noteName } from "../lib/notes";

const CLEF = "\u{1D11E}"; // musical symbol G clef, served by the Noto Music webfont

// ---------------------------------------------------------------- hero score
const STAFF_TOP = 40;
const SPACE = 16; // distance between staff lines
const BOTTOM_LINE = STAFF_TOP + 4 * SPACE; // E4 sits on the bottom line
const stepY = (step) => BOTTOM_LINE - step * (SPACE / 2); // step 0 = E4, 1 = F4, 2 = G4 ...

// A short phrase: G4 B4 | D5 | C5 B4 | G4 | A4 (half note)
const HERO_NOTES = [
  { x: 300, step: 2, midi: 67, beam: "a", stem: "up" },
  { x: 334, step: 4, midi: 71, beam: "a", stem: "up" },
  { x: 376, step: 6, midi: 74, stem: "down" },
  { x: 418, step: 5, midi: 72, beam: "b", stem: "down" },
  { x: 452, step: 4, midi: 71, beam: "b", stem: "down" },
  { x: 494, step: 2, midi: 67, stem: "up" },
  { x: 538, step: 3, midi: 69, stem: "up", hollow: true },
];
const STEM = 46;
const WIDTH = 600;
const BLEED = 2400; // staff lines run past both edges of the screen

function stemEnd(note) {
  const y = stepY(note.step);
  return note.stem === "up" ? { x: note.x + 7, y1: y - 1, y2: y - STEM } : { x: note.x - 7, y1: y + 1, y2: y + STEM };
}

// The hum: an irregular, vibrato-ish line that narrows as it reaches the first printed note.
function humPath() {
  const start = 74;
  const end = 286;
  const target = stepY(2);
  const points = [];
  for (let x = start; x <= end; x += 2) {
    const t = (x - start) / (end - start);
    const amplitude = 18 * (1 - t) ** 1.4 + 1.2;
    const drift = -10 * Math.sin(t * Math.PI * 1.3) * (1 - t);
    const y = target + drift + amplitude * Math.sin(x / 5.2) * Math.cos(x / 23);
    points.push(`${x},${y.toFixed(1)}`);
  }
  return `M${points.join(" L")}`;
}
const HUM_PATH = humPath();

export function HeroScore() {
  const beams = ["a", "b"].map((id) => HERO_NOTES.filter((n) => n.beam === id).map(stemEnd));
  return (
    <figure className="hero-score">
      <svg viewBox={`0 0 ${WIDTH} 150`} role="img" aria-label="A hummed line drifting onto a music staff and turning into printed notes: G, B, D, C, B, G, A">
        <g className="score-staff">
          {[0, 1, 2, 3, 4].map((i) => <line key={i} x1={-BLEED} x2={WIDTH + BLEED} y1={STAFF_TOP + i * SPACE} y2={STAFF_TOP + i * SPACE} />)}
          <line x1="572" x2="572" y1={STAFF_TOP} y2={BOTTOM_LINE} />
        </g>
        <text className="score-clef" x="6" y={stepY(2)} fontSize="64">{CLEF}</text>
        <path className="score-hum" d={HUM_PATH} />
        {HERO_NOTES.map((note) => {
          const y = stepY(note.step);
          const stem = stemEnd(note);
          return (
            <g key={note.x} className="score-note">
              <ellipse cx={note.x} cy={y} rx="7.6" ry="5.3" transform={`rotate(-20 ${note.x} ${y})`} className={note.hollow ? "is-hollow" : ""} />
              <line x1={stem.x} x2={stem.x} y1={stem.y1} y2={stem.y2} />
              <text className="score-name" x={note.x} y="146" textAnchor="middle">{noteName(note.midi)}</text>
            </g>
          );
        })}
        {beams.map((ends, i) => (
          <line key={i} className="score-beam" x1={ends[0].x - 0.5} x2={ends[1].x + 0.5} y1={ends[0].y2} y2={ends[1].y2} />
        ))}
      </svg>
    </figure>
  );
}

// ---------------------------------------------------------------- piano keys
const LOW = 48; // C3
const HIGH = 72; // C5
const WHITE = [0, 2, 4, 5, 7, 9, 11];
const KEY_W = 20;

export function PianoKeys({ activeMidi = null, rangeMin = null, rangeMax = null }) {
  const whites = [];
  const blacks = [];
  for (let m = LOW; m <= HIGH; m += 1) {
    if (WHITE.includes(m % 12)) whites.push(m);
    else blacks.push(m);
  }
  const active = Number.isFinite(activeMidi) ? Math.round(activeMidi) : null;
  const inRange = (m) => Number.isFinite(rangeMin) && Number.isFinite(rangeMax) && m >= Math.round(rangeMin) && m <= Math.round(rangeMax);
  const state = (m) => (m === active ? "is-active" : inRange(m) ? "is-range" : "");
  const width = whites.length * KEY_W;
  const outOfView = active !== null && (active < LOW || active > HIGH);

  return (
    <div className="piano">
      <svg viewBox={`0 0 ${width} 48`} role="img" aria-label={active !== null ? `Piano keyboard, ${noteName(active)} is sounding` : "Piano keyboard from C3 to C5"}>
        {whites.map((m, i) => <rect key={m} className={`piano-white ${state(m)}`} x={i * KEY_W + 0.5} y="0.5" width={KEY_W - 1} height="47" rx="2.5" />)}
        {blacks.map((m) => {
          const left = whites.filter((w) => w < m).length; // white keys to the left
          return <rect key={m} className={`piano-black ${state(m)}`} x={left * KEY_W - 6} y="0.5" width="12" height="29" rx="2" />;
        })}
      </svg>
      <div className="piano-labels" aria-hidden="true">
        <span>C3</span><span>C4</span><span>{outOfView ? `${noteName(active)} is outside this range` : "C5"}</span>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- vinyl record
const GROOVES = Array.from({ length: 12 }, (_, i) => 54 - i * 2.4);

export function VinylRecord({ muted = false, size = 96 }) {
  return (
    <svg className={`vinyl ${muted ? "is-muted" : ""}`} width={size} height={size} viewBox="0 0 120 120" aria-hidden="true">
      <circle className="vinyl-disc" cx="60" cy="60" r="58" />
      {GROOVES.map((r, i) => <circle key={r} className={`vinyl-groove ${i % 4 === 0 ? "is-bright" : ""}`} cx="60" cy="60" r={r} />)}
      <path className="vinyl-sheen" d="M60 60 L104 26 A56 56 0 0 1 112 42 Z M60 60 L16 94 A56 56 0 0 1 8 78 Z" />
      <circle className="vinyl-label" cx="60" cy="60" r="20" />
      <circle className="vinyl-label-ring" cx="60" cy="60" r="15" />
      <circle className="vinyl-hole" cx="60" cy="60" r="2.4" />
    </svg>
  );
}

// ---------------------------------------------------------------- piano roll
// The hum's held notes as bars: one row per semitone (sharps shaded like black keys),
// bar length = how long the note was held. Real data from analysis.pitch_contour.
const ROLL_W = 600;
const GUTTER = 44;
const SHARPS = [1, 3, 6, 8, 10];

function heldRuns(contour) {
  const runs = [];
  let start = 0;
  for (let i = 1; i <= contour.length; i += 1) {
    if (i === contour.length || Math.round(contour[i]) !== Math.round(contour[start])) {
      if (i - start >= 2) runs.push({ start, end: i - 1, midi: Math.round(contour[start]) });
      start = i;
    }
  }
  return runs;
}

export function PianoRoll({ contour }) {
  const runs = heldRuns(contour || []);
  if (!runs.length) return null;
  const lo = Math.min(...runs.map((r) => r.midi)) - 1;
  const hi = Math.max(...runs.map((r) => r.midi)) + 1;
  const rows = hi - lo + 1;
  const rowH = Math.max(9, Math.min(16, 220 / rows));
  const height = rows * rowH;
  const stepW = (ROLL_W - GUTTER) / contour.length;
  const y = (m) => (hi - m) * rowH;
  const labelled = (m) => m % 12 === 0 || m === lo + 1 || m === hi - 1;

  return (
    <svg className="piano-roll" viewBox={`0 0 ${ROLL_W} ${height}`} role="img" aria-label={`Piano roll of your hum: ${runs.map((r) => noteName(r.midi)).join(", ")}`}>
      {Array.from({ length: rows }, (_, i) => {
        const m = hi - i;
        return (
          <g key={m}>
            <rect className={`roll-row ${SHARPS.includes(((m % 12) + 12) % 12) ? "is-sharp" : ""}`} x={GUTTER} y={i * rowH} width={ROLL_W - GUTTER} height={rowH} />
            {m % 12 === 0 && <line className="roll-octave" x1={GUTTER} x2={ROLL_W} y1={(i + 1) * rowH} y2={(i + 1) * rowH} />}
            {labelled(m) && <text className="roll-label" x={GUTTER - 8} y={i * rowH + rowH / 2} dominantBaseline="central" textAnchor="end">{noteName(m)}</text>}
          </g>
        );
      })}
      {runs.map((r) => (
        <rect key={`${r.start}-${r.midi}`} className="roll-note" x={GUTTER + r.start * stepW + 1} y={y(r.midi) + 1.5} width={Math.max(4, (r.end - r.start + 1) * stepW - 2)} height={rowH - 3} rx="3" />
      ))}
    </svg>
  );
}
