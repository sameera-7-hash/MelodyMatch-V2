import { useEffect, useRef, useState } from "react";
import { Activity, ArrowDownUp, ArrowUpRight, GitCompare, ListOrdered, Mic, ShieldCheck, Zap } from "lucide-react";
import { useCountUp } from "../lib/useCountUp";
import { PitchContour, Spectrum } from "./MelodyVisuals";
import LabView from "./LabView";
import { PianoRoll, VinylRecord } from "./MusicArt";
import { noteName as noteTagName } from "../lib/notes";

// ---- helpers for the numbers returned by the V2 backend ------------------------------------
const NOTE_NAMES = ["C", "C♯", "D", "D♯", "E", "F", "F♯", "G", "G♯", "A", "A♯", "B"];
const midiToHz = (m) => 440 * 2 ** ((m - 69) / 12);
const noteName = (m) => {
  const r = Math.round(m);
  return NOTE_NAMES[((r % 12) + 12) % 12] + (Math.floor(r / 12) - 1);
};
const hasNumber = (v) => typeof v === "number" && Number.isFinite(v);
const signed = (v, digits = 1) => `${v > 0 ? "+" : v < 0 ? "−" : "±"}${Math.abs(v).toFixed(digits)}`;

// Engine settings shown in the lab readout. They mirror mm2/config.py in the V2 backend.
const ENGINE_SETTINGS = [
  ["Sample rate", "16000 Hz"],
  ["Pitch tracker", "YIN"],
  ["YIN window", "640 samples · 40 ms"],
  ["Hop", "160 samples · 10 ms"],
  ["Song melody", "Harmonic salience"],
  ["Matching", "Subsequence DTW"],
];

const pipelineStages = [
  {
    title: "Hummed query",
    description: "A short recording, sent as a WAV file, gives MelodyMatch the melody to search for",
    Icon: Mic,
  },
  {
    title: "YIN pitch tracking",
    description: "YIN finds the repeating cycle in your voice every 10 ms and turns it into a note",
    Icon: Activity,
  },
  {
    title: "Relative pitch intervals",
    description: "Pitch changes become semitone steps, so the tune can match in any key",
    Icon: ArrowDownUp,
  },
  {
    title: "Stage 1: shape scan",
    description: "Interval DTW compares your tune with every song and keeps the 8 closest",
    Icon: Zap,
    phase: "fast",
    phaseLabel: "Narrow fast",
  },
  {
    title: "Stage 2: key + tempo DTW",
    description: "Pitch DTW tries 17 key shifts and 3 speeds on those 8 songs to find the best-fitting passage",
    Icon: GitCompare,
    phase: "precise",
    phaseLabel: "Align precisely",
  },
  {
    title: "Confidence filter",
    description: "If even the best song is too far off (more than 0.6 semitones per step), no song is shown instead of a guess",
    Icon: ShieldCheck,
  },
  {
    title: "Ranked results",
    description: "Songs are ordered by alignment cost, with a small penalty for extreme tempos",
    Icon: ListOrdered,
  },
];

const signalStages = [
  ["Raw audio", "Time domain", "A recording is captured as a changing signal over time"],
  ["Waveform", "Signal shape", "We look at the amplitude and rhythm of your hum"],
  ["Frequency", "Fourier transform", "The signal is separated into its component frequencies"],
  ["Pitch", "Pitch extraction", "The strongest musical frequency becomes a pitch trace"],
  ["Melody", "Melody contour", "Notes are simplified into a recognizable shape"],
  ["Match", "Similarity matching", "That shape is compared with the song library"],
];

function useReveal() {
  const ref = useRef(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    const element = ref.current;
    if (!element) return undefined;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setVisible(true);
        observer.disconnect();
      }
    }, { threshold: 0.12 });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return [ref, visible];
}

export function ScrollSection({ id, eyebrow, title, children, className = "" }) {
  const [ref, visible] = useReveal();
  return <section ref={ref} id={id} className={`story-section ${visible ? "is-visible" : ""} ${className}`}><div className="section-heading story-heading"><div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2></div></div>{children}</section>;
}

export function MelodyAnalysis({ analysis }) {
  const contour = analysis?.pitch_contour || [];
  const hasRange = hasNumber(analysis?.pitch_min_midi) && hasNumber(analysis?.pitch_max_midi);
  const stats = [
    ["Duration", analysis ? `${analysis.duration_s} sec` : "—"],
    ["Pitch range", hasRange ? `${Math.round(midiToHz(analysis.pitch_min_midi))}–${Math.round(midiToHz(analysis.pitch_max_midi))} Hz` : "—"],
    ["Melody steps", analysis ? `${analysis.voiced_steps} × 0.1 s` : "—"],
    ["Pitched time", analysis ? `${Math.round(analysis.voiced_ratio * 100)}%` : "—"],
  ];

  return (
    <ScrollSection id="your-melody" eyebrow="02" title="Your melody">
      <div className="analysis-layout">
        <div className="analysis-copy">
          <p>{analysis ? "This is what the engine heard in your recording" : "Before we find the song, we listen to the shape of your tune. Search once to see your own numbers here."}</p>
          <div className="analysis-stats">
            {stats.map(([label, value]) => (
              <div key={label}>
                <span>{label}</span>
                <strong>{value}</strong>
              </div>
            ))}
          </div>
        </div>
        <div className="analysis-visual">
          <div className="visual-label">{contour.length > 1 ? "Your pitch line" : "Example pitch line, yours appears after a search"}</div>
          <PitchContour contour={contour.length > 1 ? contour : null} />
        </div>
      </div>
    </ScrollSection>
  );
}

export function MelodyPipeline() {
  return (
    <ScrollSection id="inside-melody" eyebrow="03" title="How the match is made" className="pipeline-section">
      <p className="section-lede">From a short recording to ranked songs: first narrow the field, then align the melody precisely. Every step is plain signal processing, with no AI model.</p>
      <div className="pipeline-flow" role="list" aria-label="Seven-step melody matching pipeline">
        {pipelineStages.map(({ title, description, Icon, phase, phaseLabel }, index) => (
          <article
            className={`pipeline-flow__stage${phase ? ` pipeline-flow__stage--${phase}` : ""}`}
            key={title}
            role="listitem"
            style={{ "--stage-index": index }}
          >
            <span className="pipeline-flow__step">{String(index + 1).padStart(2, "0")}</span>
            <span className="pipeline-flow__icon"><Icon size={18} strokeWidth={1.5} aria-hidden="true" /></span>
            {phaseLabel && <span className="pipeline-flow__phase">{phaseLabel}</span>}
            <h3>{title}</h3>
            <p>{description}</p>
          </article>
        ))}
      </div>
      <div className="pipeline-illustration">
        <div className="pipeline-illustration__heading">
          <h3>What each transformation looks like</h3>
          <p>Illustrations, not your recording</p>
        </div>
        <div className="pipeline-grid" role="list" aria-label="Illustrated signal stages">
          {signalStages.map(([name, label, description], index) => (
            <article className="pipeline-stage" key={name} role="listitem">
              <span className="stage-index">0{index + 1}</span>
              <div className="stage-visual">
                {index === 0 && <PitchContour compact />}
                {(index === 1 || index === 2) && <Spectrum compact />}
                {index === 3 && <PitchContour compact />}
                {index === 4 && <div className="note-sequence"><i /><i /><i /><i /><i /></div>}
                {index === 5 && <div className="match-traces"><span /><span /></div>}
              </div>
              <p className="stage-label">{label}</p>
              <h3>{name}</h3>
              <p>{description}</p>
            </article>
          ))}
        </div>
      </div>
    </ScrollSection>
  );
}

function MatchDetails({ detail }) {
  if (!detail) {
    return <div className="match-details"><div><p className="eyebrow">Why this match?</p><p className="match-explanation">The backend did not return alignment details for this song.</p></div></div>;
  }
  return (
    <div className="match-details">
      <div>
        <p className="eyebrow">Why this match?</p>
        <p className="match-explanation">
          Your hum lined up with this song after moving it {signed(detail.key_shift)} semitones and playing it at ×{detail.tempo_scale.toFixed(2)} speed.
          The pitch then differed by {detail.cost.toFixed(2)} semitones per step on average (0 would be a perfect fit).
        </p>
      </div>
      <div className="detail-metrics">
        <div><span>Average pitch error</span><b>{detail.cost.toFixed(2)} st/step</b></div>
        <div><span>Key shift applied</span><b>{signed(detail.key_shift)} st</b></div>
        <div><span>Tempo factor tried</span><b>×{detail.tempo_scale.toFixed(2)}</b></div>
      </div>
    </div>
  );
}

function MatchRow({ song, detail, index, isOpen, onOpen, lowConfidence = false }) {
  const score = Math.min(100, Math.max(0, Number(song.confidence) || 0));
  const displayScore = useCountUp(score, { duration: 700 + index * 130, decimals: 1 });
  return (
    <article className={`premium-match ${isOpen ? "is-expanded" : ""} ${lowConfidence ? "is-low" : ""}`} style={{ "--row-delay": `${index * 60}ms` }}>
      <button className="match-main" type="button" onClick={onOpen} aria-expanded={isOpen}>
        <span className="rank">{String(index + 1).padStart(2, "0")}</span>
        <span className="match-info">
          <strong>{song.title || "Untitled track"}</strong>
          <span>{song.artist || "Unknown artist"}</span>
          <i><em style={{ width: `${displayScore}%` }} /></i>
          <small>{displayScore.toFixed(1)}</small>
        </span>
      </button>
      {song.youtube_url && <a className="match-youtube" href={song.youtube_url} target="_blank" rel="noopener noreferrer">YouTube <ArrowUpRight size={16} strokeWidth={1.5} /></a>}
      {isOpen && <MatchDetails detail={detail} />}
    </article>
  );
}

const NO_MATCH_TEXT = {
  too_short: ["Not enough melody heard", "Hum a little longer, at least 3 seconds of clear melody"],
  empty_catalog: ["The song catalogue is empty", "Add songs to the backend first, see README-COMMANDS.md"],
  cost_above_max: ["No confident match", "None of the songs lined up closely enough, so no guess is shown"],
};

export function MatchResults({ matches, details = [], candidates = [], status, reason, hasSearched, aiInsights, onSelect }) {
  const [expanded, setExpanded] = useState(null);
  const lowConfidence = matches.length === 0 && candidates.length > 0;
  const rows = lowConfidence ? candidates : matches;
  // candidates carry their own numbers; confident results get them from `details`
  const detailFor = (song) => (lowConfidence ? song : details?.find((d) => d.id === song.id));
  const top = matches[0];
  const closest = lowConfidence ? candidates[0] : null;
  const topScore = Math.min(100, Number(top?.confidence) || 0);
  const displayTopScore = useCountUp(topScore, { duration: 1100, decimals: 1 });

  let kicker = "Best match";
  let headline = top?.title;
  let subline = top?.artist;
  if (!hasSearched) {
    kicker = "No search yet";
    headline = "Hum something above.";
    subline = "Your ranked matches will appear here.";
  } else if (lowConfidence) {
    kicker = "No confident match · closest songs below, low confidence";
    headline = closest.title;
    subline = `${closest.artist} · pitch error ${closest.cost.toFixed(2)} semitones/step, the limit for a confident match is 0.60`;
  } else if (!top) {
    [headline, subline] = NO_MATCH_TEXT[reason] || NO_MATCH_TEXT.cost_above_max;
    kicker = "Result";
  } else if (status === "ambiguous") {
    kicker = "Close call: several songs fit";
  }

  return (
    <ScrollSection id="matches" eyebrow="04" title="Could this be it?">
      <div className="signal-card">
        <VinylRecord muted={!top} size={88} />
        <div className="signal-card__text">
          <span className="results-kicker">{kicker}</span>
          <strong>{headline}</strong>
          <span>{subline}</span>
        </div>
        {top && <div className="signal-score"><small>match score</small><b>{displayTopScore.toFixed(1)}</b></div>}
        {closest && <div className="signal-score is-low"><small>match score</small><b>{closest.confidence.toFixed(1)}</b></div>}
      </div>
      {rows.length > 0 && (
        <div className={`match-list premium-list ${lowConfidence ? "is-low" : ""}`}>
          {rows.slice(0, 5).map((song, index) => {
            const rowId = song.id || index;
            const isOpen = expanded === rowId;
            return <MatchRow key={rowId} song={song} detail={detailFor(song)} index={index} lowConfidence={lowConfidence} isOpen={isOpen} onOpen={() => { setExpanded(isOpen ? null : rowId); onSelect?.(song); }} />;
          })}
        </div>
      )}
      {rows.length > 0 && (
        <p className="score-note">
          Match score = 100 · exp(−(pitch error ÷ 0.9)²), out of 100. It ranks candidates; it is not a probability.{lowConfidence ? " A confident match needs a pitch error of 0.60 or less, a score of about 64." : ""} Open a song to see its numbers.
        </p>
      )}
      {aiInsights && <div className="insight-block"><div><p className="eyebrow">Matcher notes</p><p>{aiInsights}</p></div></div>}
    </ScrollSection>
  );
}

export function MelodyDNA({ analysis, selectedSong, details = [] }) {
  const contour = analysis?.pitch_contour || [];
  const hasRange = hasNumber(analysis?.pitch_min_midi) && hasNumber(analysis?.pitch_max_midi);
  const detail = details?.find((d) => d.id === selectedSong?.id) || details?.[0];
  const songLabel = detail && selectedSong?.id === detail.id ? selectedSong.title : "best match";

  return (
    <ScrollSection id="melody-dna" eyebrow="05" title="Every melody has a shape">
      <div className="dna-layout">
        <div className="dna-copy">
          <p>The parts of your tune that the matcher actually uses: where it sits, how far it moves, and how it lined up with a song.</p>
          <dl>
            <div><dt>Pitch range</dt><dd>{hasRange ? <><span className="note-tag">{noteName(analysis.pitch_min_midi)}</span> to <span className="note-tag">{noteName(analysis.pitch_max_midi)}</span></> : "—"}</dd></div>
            <div><dt>Range width</dt><dd>{hasRange ? `${Math.round(analysis.pitch_max_midi - analysis.pitch_min_midi)} semitones` : "—"}</dd></div>
            <div><dt>Melody length</dt><dd>{contour.length ? `${(contour.length / 10).toFixed(1)} sec of notes` : "—"}</dd></div>
            <div><dt>Key shift vs {songLabel}</dt><dd>{detail ? `${signed(detail.key_shift)} st, ×${detail.tempo_scale.toFixed(2)} tempo` : "—"}</dd></div>
          </dl>
        </div>
        <NoteSequence contour={contour} />
      </div>
    </ScrollSection>
  );
}

export function MelodyLab({ audioUrl, isRecording, analyserRef, contour }) {
  const [mode, setMode] = useState("waveform");
  const [labMode, setLabMode] = useState(() => {
    const saved = localStorage.getItem("melodymatch-lab-mode");
    return saved ? saved === "true" : false;
  });

  useEffect(() => {
    localStorage.setItem("melodymatch-lab-mode", String(labMode));
  }, [labMode]);

  const handleTabKey = (event, index, keys) => {
    const { key } = event;
    if (key !== "ArrowRight" && key !== "ArrowLeft") return;
    event.preventDefault();
    const delta = key === "ArrowRight" ? 1 : -1;
    const nextIndex = (index + delta + keys.length) % keys.length;
    const target = keys[nextIndex];
    document.getElementById(`tab-${target}`)?.focus();
    setMode(target);
  };

  const tabs = [
    ["waveform", "Waveform"],
    ["frequency", "Frequency spectrum"],
    ["spectrogram", "Spectrogram"],
    ["pitch", "Pitch contour"],
  ];

  return (
    <ScrollSection id="melody-lab" eyebrow="06" title="Melody lab">
      <p className="section-lede">Your own recording, four ways: live while you record, then the whole take. The spectrum and spectrogram are Fourier transforms computed in this page.</p>
      <div className="lab-controls">
        <div className="lab-tabs" role="tablist" aria-label="Melody lab visualizations">
          {tabs.map(([key, label], index) => (
            <button
              id={`tab-${key}`}
              key={key}
              type="button"
              role="tab"
              aria-selected={mode === key}
              tabIndex={mode === key ? 0 : -1}
              className={mode === key ? "is-active" : ""}
              onClick={() => setMode(key)}
              onKeyDown={(event) => handleTabKey(event, index, tabs.map(([value]) => value))}
            >
              {label}
            </button>
          ))}
        </div>
        <button className={`lab-mode-toggle ${labMode ? "is-active" : ""}`} type="button" onClick={() => setLabMode((value) => !value)} aria-pressed={labMode}>
          {labMode ? "Hide engine settings" : "Show engine settings"}
        </button>
      </div>
      <div className="lab-frame">
        <LabView mode={mode} audioUrl={audioUrl} isRecording={isRecording} analyserRef={analyserRef} contour={contour} />
        {labMode && (
          <div className="lab-readout">
            {ENGINE_SETTINGS.map(([label, value]) => <span key={label}>{label} <b>{value}</b></span>)}
          </div>
        )}
      </div>
    </ScrollSection>
  );
}

// Your hum as notes: the pitch line rounded to semitones, keeping notes held for at least
// MIN_NOTE_STEPS x 0.1 s, with the step in semitones written between consecutive notes.
const MIN_NOTE_STEPS = 2;
const MAX_NOTES = 32;

function toNotes(contour) {
  const notes = [];
  let current = null;
  let length = 0;
  for (const value of contour) {
    const midi = Math.round(value);
    if (midi === current) {
      length += 1;
      continue;
    }
    if (current !== null && length >= MIN_NOTE_STEPS && notes[notes.length - 1] !== current) notes.push(current);
    current = midi;
    length = 1;
  }
  if (current !== null && length >= MIN_NOTE_STEPS && notes[notes.length - 1] !== current) notes.push(current);
  return notes.slice(0, MAX_NOTES);
}

function NoteSequence({ contour }) {
  const notes = toNotes(contour || []);
  if (!notes.length) {
    return <div className="note-sequence-panel is-empty"><p>Your hum, written as notes, appears here after a search</p></div>;
  }
  return (
    <div className="note-sequence-panel">
      <p className="visual-label">Your hum as a piano roll · bar length is how long each note was held</p>
      <PianoRoll contour={contour} />
      <p className="visual-label note-sequence-caption">The same notes in order, with the step between them in semitones</p>
      <ol className="note-sequence-list">
        {notes.map((midi, index) => (
          <li key={`${index}-${midi}`}>
            {index > 0 && <span className="note-step">{signed(midi - notes[index - 1], 0)}</span>}
            <span className="note-tag">{noteTagName(midi)}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
