import { LoaderCircle, Mic, RotateCcw, Search, Square, Upload } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { autoCorrelate, frequencyToNote } from "../lib/pitchDetection";
import { PianoKeys } from "./MusicArt";

const PROCESSING_STEPS = ["Reading audio", "Tracking pitch", "Building melody", "Comparing songs", "Ranking matches"];
const STEP_DURATION_MS = 850;

function LiveWaveform({ analyserRef, canvasRef, isRecording, audioUrl, audioRef }) {
  const historyRef = useRef([]);
  const smoothRef = useRef([]);
  useRecordedEnvelope(audioUrl, isRecording, historyRef);
  useEffect(() => {
    const canvas = canvasRef.current; if (!canvas) return undefined;
    const context = canvas.getContext("2d"); const data = new Uint8Array(analyserRef.current?.frequencyBinCount || 64); let frame;
    const resize = () => { const ratio = window.devicePixelRatio || 1; const bounds = canvas.getBoundingClientRect(); canvas.width = bounds.width * ratio; canvas.height = bounds.height * ratio; context.setTransform(ratio, 0, 0, ratio, 0, 0); };
    const draw = () => { const { width, height } = canvas.getBoundingClientRect(); context.clearRect(0, 0, width, height); const styles = getComputedStyle(canvas); const ink = styles.getPropertyValue("--text-muted").trim() || "#8a847a"; const accent = styles.getPropertyValue("--accent").trim() || "#f2994a"; context.fillStyle = ink; context.globalAlpha = 0.25; context.fillRect(0, height / 2, width, 1); context.globalAlpha = 1; if (isRecording && analyserRef.current) { analyserRef.current.getByteFrequencyData(data); historyRef.current.push(Math.max(.05, data.reduce((sum, value) => sum + value, 0) / data.length / 255)); if (historyRef.current.length > 64) historyRef.current.shift(); } smoothRef.current = Array.from({ length: 64 }, (_, index) => { const previous = smoothRef.current[index] || .05; const target = historyRef.current[index] || .05; return previous + (target - previous) * .16; }); smoothRef.current.forEach((value, index) => { const barWidth = width / 64; const barHeight = Math.max(3, value * height * 0.72); const w = Math.max(2, barWidth * 0.42); const x = index * barWidth + (barWidth - w) / 2; context.fillStyle = isRecording ? accent : ink; context.globalAlpha = isRecording ? 1 : 0.75; context.beginPath(); if (context.roundRect) context.roundRect(x, (height - barHeight) / 2, w, barHeight, w / 2); else context.rect(x, (height - barHeight) / 2, w, barHeight); context.fill(); context.globalAlpha = 1; }); const audio = audioRef.current; if (audio?.duration && audio.currentTime > 0) { const x = audio.currentTime / audio.duration * width; context.strokeStyle = accent; context.lineWidth = 2; context.beginPath(); context.moveTo(x, 8); context.lineTo(x, height - 8); context.stroke(); } frame = requestAnimationFrame(draw); };
    resize(); draw(); window.addEventListener("resize", resize); return () => { cancelAnimationFrame(frame); window.removeEventListener("resize", resize); };
  }, [analyserRef, audioRef, audioUrl, canvasRef, isRecording]);
  return <canvas ref={canvasRef} className="waveform-canvas" aria-label={isRecording ? "Live recording waveform" : "Recorded melody waveform"} />;
}

// After recording stops (or a file is uploaded), show that audio's real peak envelope.
function useRecordedEnvelope(audioUrl, isRecording, historyRef) {
  useEffect(() => {
    if (isRecording || !audioUrl) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const buffer = await (await fetch(audioUrl)).arrayBuffer();
        const context = new (window.AudioContext || window.webkitAudioContext)();
        const audio = await context.decodeAudioData(buffer);
        context.close();
        const data = audio.getChannelData(0);
        const buckets = 64;
        const size = Math.max(1, Math.floor(data.length / buckets));
        const envelope = Array.from({ length: buckets }, (_, b) => {
          let peak = 0;
          for (let i = b * size; i < Math.min(data.length, (b + 1) * size); i += 4) peak = Math.max(peak, Math.abs(data[i]));
          return peak;
        });
        const top = Math.max(...envelope, 1e-6);
        if (!cancelled) historyRef.current = envelope.map((v) => Math.max(0.05, (v / top) * 0.9));
      } catch {
        /* undecodable in the browser: keep the flat line */
      }
    })();
    return () => { cancelled = true; };
  }, [audioUrl, isRecording, historyRef]);
}

function usePitchDetection(analyserRef, isRecording) {
  const [pitch, setPitch] = useState(null);
  const frameRef = useRef(null);
  useEffect(() => {
    if (!isRecording || !analyserRef.current) { setPitch(null); return undefined; }
    const analyser = analyserRef.current;
    const buffer = new Float32Array(analyser.fftSize);
    const tick = () => {
      analyser.getFloatTimeDomainData(buffer);
      const freq = autoCorrelate(buffer, analyser.context.sampleRate);
      if (freq !== -1 && freq > 70 && freq < 1200) {
        const note = frequencyToNote(freq);
        setPitch({ hz: Math.round(freq), note: note?.name, midi: note?.midi, cents: note?.cents ?? 0 });
      }
      frameRef.current = requestAnimationFrame(tick);
    };
    frameRef.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frameRef.current);
  }, [analyserRef, isRecording]);
  return pitch;
}

// Advances one step at a time while isLoading is true. Holds on the final
// step (rather than looping or finishing early) if the real request takes
// longer than the animation — so it never claims to be "done" before the
// backend actually responds.
// ProcessingSteps is only mounted while a search runs, so the counter starts at 0 on every search.
function useProcessingSteps(isLoading) {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    if (!isLoading) return undefined;
    const timer = window.setInterval(() => {
      setIndex((current) => (current < PROCESSING_STEPS.length - 1 ? current + 1 : current));
    }, STEP_DURATION_MS);
    return () => window.clearInterval(timer);
  }, [isLoading]);

  return index;
}

function ProcessingSteps({ isLoading }) {
  const activeIndex = useProcessingSteps(isLoading);
  if (!isLoading) return null;

  return (
    <div className="processing-steps" aria-live="polite">
      {PROCESSING_STEPS.map((label, index) => {
        const status = index < activeIndex ? "done" : index === activeIndex ? "active" : "pending";
        return (
          <span key={label} className={`step-card step-${status}`}>{label}</span>
        );
      })}
    </div>
  );
}

function BestMatchInline({ matches, candidates = [], onUpload, uploadDisabled }) {
  const fileInputRef = useRef(null);
  const low = !matches?.length && candidates.length > 0;
  const top = low ? candidates[0] : matches?.[0];
  const confidence = top?.confidence ?? top?.similarity ?? top?.score;

  return (
    <>
      <div className="audio-upload-row">
        <input
          ref={fileInputRef}
          className="audio-file-input"
          type="file"
          accept="audio/*"
          aria-label="Choose an audio file shorter than 20 seconds"
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) onUpload(file);
            event.target.value = "";
          }}
        />
        <button
          type="button"
          className="upload-audio-button"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploadDisabled}
        >
          <Upload size={16} strokeWidth={1.5} /> Upload audio
        </button>
        <span>Audio clip under 20 seconds</span>
      </div>
      {top && (
        <div className={`best-match-inline ${low ? "is-low" : ""}`} aria-live="polite">
          <span>{low ? "Closest song, low confidence" : "Best match"}</span>
          <div>
            <strong>{top.title}</strong>
            <small>{top.artist}</small>
          </div>
          <b title="Match score from the alignment cost (100 = perfect). Not a probability.">{typeof confidence === "number" ? `${confidence.toFixed(1)}` : confidence}</b>
        </div>
      )}
    </>
  );
}

export default function HeroRecorder({ isRecording, isLoading, audioBlob, audioUrl, recordingSeconds, inputVolume, maxDuration, matches, candidates, analysis, analyserRef, canvasRef, audioRef, onStart, onStop, onSearch, onReplay, onUpload }) {
  const state = isRecording ? "Listening" : isLoading ? "Matching" : audioBlob ? "Melody captured" : "Ready";
  const seconds = `${Math.floor(recordingSeconds / 60).toString().padStart(2, "0")}:${Math.floor(recordingSeconds % 60).toString().padStart(2, "0")}`;
  const pitch = usePitchDetection(analyserRef, isRecording);
  const hasRange = Number.isFinite(analysis?.pitch_min_midi) && Number.isFinite(analysis?.pitch_max_midi);
  const needleOffset = pitch ? Math.max(-12, Math.min(12, (pitch.cents / 50) * 12)) : 0;

  return (
    <section className={`recorder-panel ${isRecording ? "is-recording" : ""} ${isLoading ? "is-processing" : ""}`} aria-label="Melody recorder">
      <div className="panel-topline">
        <span>Recorder</span>
        <span className="duration">{isRecording ? `${seconds} / 00:${String(maxDuration).padStart(2, "0")}` : `Up to ${maxDuration} s`}</span>
      </div>
      <div className="waveform-shell">
        <LiveWaveform analyserRef={analyserRef} canvasRef={canvasRef} isRecording={isRecording} audioUrl={audioUrl} audioRef={audioRef} />
      </div>
      <div className="pitch-readout">
        <span>Pitch</span>
        <b className="note-tag">{isRecording && pitch ? pitch.note : "—"}</b>
        <strong>{isRecording && pitch ? `${pitch.hz} Hz` : isRecording ? "Listening" : hasRange ? "Shaded keys: the range you hummed" : "Lights up while you record"}</strong>
        <i style={{ transform: `translateY(${needleOffset}px)` }} />
      </div>
      <PianoKeys
        activeMidi={isRecording && pitch ? pitch.midi : null}
        rangeMin={!isRecording && hasRange ? analysis.pitch_min_midi : null}
        rangeMax={!isRecording && hasRange ? analysis.pitch_max_midi : null}
      />
      <div className="recorder-action">
        <div className="record-button-wrap" style={{ "--volume": inputVolume, "--countdown": `${(recordingSeconds / maxDuration) * 100}%` }}>
          <span className="countdown-ring" />
          <button className={`record-button ${isRecording ? "stop" : ""}`} onClick={isRecording ? onStop : onStart} aria-label={isRecording ? "Stop recording" : "Start recording"}>
            {isRecording ? <Square size={18} fill="currentColor" strokeWidth={1.5} /> : <Mic size={22} strokeWidth={1.5} />}
          </button>
        </div>
        <div>
          <strong>{state}</strong>
          <span>{isRecording ? "Keep humming, 5 to 15 seconds is enough" : audioBlob ? "Play it back, then search" : "Hum, whistle or sing the part you remember"}</span>
        </div>
      </div>
      {audioUrl && !isRecording && (
        <div className="sample-preview">
          <audio ref={audioRef} src={audioUrl} controls />
          <button className="icon-button" onClick={onReplay} aria-label="Record again" title="Record again"><RotateCcw size={16} strokeWidth={1.5} /></button>
        </div>
      )}
      {!isRecording && audioBlob && (
        <button className="search-button" onClick={onSearch} disabled={isLoading}>
          {isLoading ? <><LoaderCircle className="spin" size={16} strokeWidth={1.5} /> Matching</> : <><Search size={16} strokeWidth={1.5} /> Search melody</>}
        </button>
      )}
      {isLoading && (
        <div className="matching-skeleton" aria-live="polite">
          <span className="skeleton-art" />
          <span className="skeleton-lines"><i /><i /><i /></span>
          <ProcessingSteps isLoading={isLoading} />
        </div>
      )}
      {!isLoading && <BestMatchInline matches={matches} candidates={candidates} onUpload={onUpload} uploadDisabled={isRecording} />}
      <p className="privacy-note">Your recording is analysed and not stored</p>
    </section>
  );
}
