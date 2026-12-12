import { useEffect, useRef, useState } from "react";
import { noteName } from "../lib/notes";

const PITCH_POINTS = "0,108 38,88 72,94 108,54 143,68 180,35 220,53 260,29 302,42 344,20 388,47 432,31 468,52 500,39";
const STEPS_PER_SECOND = 10; // V2 sends the pitch line at 10 values per second (config.match_fps)
const CLEF = "\u{1D11E}"; // G clef from the Noto Music webfont

// Score geometry (viewBox 0 0 640 200, scaled evenly so note heads and the clef keep their shape)
const VB_W = 640;
const VB_H = 200;
const LINES = [44, 68, 92, 116, 140]; // five staff lines, 24 apart
const X0 = 76; // first x after the clef
const X1 = 628;
const HOLLOW_STEPS = 8; // notes held >= 0.8 s are drawn as hollow (half) notes

// An example tune (MIDI, 10 values per second), shown before the first search
const EXAMPLE = [67, 67, 67, 69, 69, 71, 71, 71, 71, 74, 74, 74, 72, 72, 71, 71, 71, 69, 69, 67, 67, 67, 67, 67, 64, 64, 64, 67, 67, 69, 69, 69, 69, 69, 69, 69, 69, 67, 67, 67]
  .map((m, i) => m + 0.12 * Math.sin(i * 1.7));

function scoreScale(contour) {
  let lo = Math.min(...contour);
  let hi = Math.max(...contour);
  const span = Math.max(hi - lo, 7); // never stretch a small range over the whole staff
  const mid = (hi + lo) / 2;
  lo = mid - span / 2;
  hi = mid + span / 2;
  const top = LINES[0] - 4;
  const bottom = LINES[4] + 4;
  const last = Math.max(contour.length - 1, 1);
  return {
    x: (i) => X0 + (i / last) * (X1 - X0),
    y: (m) => bottom - ((m - lo) / (hi - lo)) * (bottom - top),
  };
}

// Held notes: runs of the same rounded pitch lasting at least 0.2 s
function heldNotes(contour) {
  const out = [];
  let start = 0;
  for (let i = 1; i <= contour.length; i += 1) {
    if (i === contour.length || Math.round(contour[i]) !== Math.round(contour[start])) {
      if (i - start >= 2) out.push({ start, end: i - 1, midi: Math.round(contour[start]) });
      start = i;
    }
  }
  return out;
}

/** Your hum as a line of sheet music (real data), or the example tune before a search.
 *  `compact` draws a small plain line for the illustration cards. */
export function PitchContour({ compact = false, contour = null }) {
  const [activePoint, setActivePoint] = useState(null);
  const isReal = Array.isArray(contour) && contour.length > 1;

  if (compact) {
    return (
      <div className="pitch-visual is-compact">
        <svg viewBox="0 0 500 130" preserveAspectRatio="none" aria-hidden="true">
          <polyline className="pitch-line" points={PITCH_POINTS} vectorEffect="non-scaling-stroke" />
        </svg>
      </div>
    );
  }

  const data = isReal ? contour : EXAMPLE;
  const scale = scoreScale(data);
  const points = data.map((m, i) => [scale.x(i), scale.y(m)]);
  const pointString = points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const notes = heldNotes(data);
  const seconds = data.length / STEPS_PER_SECOND;
  const hitStride = Math.max(1, Math.ceil(points.length / 60));
  const point = activePoint === null ? null : points[activePoint];

  return (
    <div className={`pitch-visual ${isReal ? "is-real" : "is-example"}`}>
      {isReal && (
        <div className="pitch-scale" aria-hidden="true">
          <span className="note-tag">{noteName(Math.max(...contour))}</span>
          <span className="note-tag">{noteName(Math.min(...contour))}</span>
        </div>
      )}
      <svg viewBox={`0 0 ${VB_W} ${VB_H}`} role="img" aria-label={isReal ? `Your hum written on a staff: ${notes.map((n) => noteName(n.midi)).join(", ")}` : "Example tune written on a staff"} onMouseLeave={() => setActivePoint(null)}>
        <g className="score-staff">
          {LINES.map((y) => <line key={y} x1="0" x2={VB_W} y1={y} y2={y} />)}
        </g>
        <text className="score-clef" x="6" y={LINES[3]} fontSize="96">{CLEF}</text>
        <polyline className="pitch-line" points={pointString} />
        {notes.map((n) => {
          const cx = scale.x((n.start + n.end) / 2);
          const cy = scale.y(n.midi);
          return <ellipse key={`${n.start}-${n.midi}`} className={`score-head ${n.end - n.start + 1 >= HOLLOW_STEPS ? "is-hollow" : ""}`} cx={cx} cy={cy} rx="8" ry="5.6" transform={`rotate(-20 ${cx} ${cy})`} />;
        })}
        {point && <line className="pitch-playhead" x1={point[0]} x2={point[0]} y1={LINES[0] - 16} y2={LINES[4] + 16} />}
        {point && <circle className="pitch-node" cx={point[0]} cy={point[1]} r="4" />}
        {points.map(([x, y], i) => (i % hitStride === 0 ? (
          <circle key={i} className="pitch-hit-area" cx={x} cy={y} r="14" onMouseEnter={() => setActivePoint(i)} onFocus={() => setActivePoint(i)} onClick={() => setActivePoint(i)} />
        ) : null))}
      </svg>
      {point && (
        <div className="pitch-tooltip">
          <span>{(activePoint / STEPS_PER_SECOND).toFixed(1)} s</span>
          <b>{noteName(data[activePoint])} · {Math.round(440 * 2 ** ((data[activePoint] - 69) / 12))} Hz</b>
        </div>
      )}
      <div className="visual-axis"><span>0 s</span><span>{(seconds / 2).toFixed(1)} s</span><span>{seconds.toFixed(1)} s{isReal ? " of melody" : ""}</span></div>
    </div>
  );
}

export function Spectrum({ compact = false }) {
  const bars = [18, 32, 26, 48, 74, 42, 62, 34, 54, 28, 82, 46, 35, 59, 24, 41, 30, 22, 18, 13];
  return (
    <div className={`spectrum-visual ${compact ? "is-compact" : ""}`} aria-hidden="true">
      {bars.map((height, index) => <i key={index} style={{ "--bar-height": `${height}%` }} />)}
    </div>
  );
}

/** Illustrations for the lab tabs, drawn in the quiet text colours of the current theme. */
export function LaboratoryCanvas({ mode }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const context = canvas.getContext("2d");

    const draw = () => {
      const ratio = window.devicePixelRatio || 1;
      const { width, height } = canvas.getBoundingClientRect();
      canvas.width = width * ratio;
      canvas.height = height * ratio;
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      const styles = getComputedStyle(canvas);
      const muted = styles.getPropertyValue("--text-muted").trim() || "#8a847a";
      const secondary = styles.getPropertyValue("--text-secondary").trim() || "#aaa398";
      context.clearRect(0, 0, width, height);

      context.fillStyle = muted;
      context.globalAlpha = 0.18;
      for (let row = 1; row < 5; row += 1) context.fillRect(0, Math.round((height / 5) * row), width, 1);
      context.globalAlpha = 1;

      if (mode === "spectrogram") {
        context.fillStyle = secondary;
        for (let row = 0; row < 12; row += 1) {
          for (let column = 0; column < 48; column += 1) {
            context.globalAlpha = 0.06 + (((row * 17 + column * 11) % 100) / 100) * 0.3;
            context.fillRect((column * width) / 48, (row * height) / 12, width / 48 - 1, height / 12 - 1);
          }
        }
      } else if (mode === "frequency") {
        context.fillStyle = secondary;
        context.globalAlpha = 0.55;
        for (let column = 0; column < 42; column += 1) {
          const bar = 14 + ((column * 29) % 58);
          context.fillRect(column * (width / 42) + 2, height - (bar / 100) * height, width / 42 - 4, (bar / 100) * height);
        }
      } else {
        context.strokeStyle = secondary;
        context.lineWidth = 1.5;
        context.beginPath();
        for (let column = 0; column <= 80; column += 1) {
          const x = (column * width) / 80;
          const wave = mode === "pitch" ? Math.sin(column * 0.19) * 24 + Math.sin(column * 0.06) * 12 : Math.sin(column * 0.58) * 17 + Math.sin(column * 0.13) * 9;
          if (column === 0) context.moveTo(x, height / 2 + wave);
          else context.lineTo(x, height / 2 + wave);
        }
        context.stroke();
      }
      context.globalAlpha = 1;
    };

    draw();
    window.addEventListener("resize", draw);
    // Colours come from the theme, so redraw when the theme attribute changes.
    const themeObserver = new MutationObserver(draw);
    themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => {
      window.removeEventListener("resize", draw);
      themeObserver.disconnect();
    };
  }, [mode]);

  return <canvas ref={canvasRef} className="lab-canvas" aria-label={`${mode} illustration`} />;
}
