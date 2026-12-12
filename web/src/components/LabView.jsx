// Melody lab: the user's own audio, four ways. Live while recording (from the microphone),
// then the whole take after recording or uploading. Spectrum and spectrogram use the FFT in
// lib/dsp.js; the pitch view shows the line the backend extracted.
import { useEffect, useMemo, useRef, useState } from "react";
import { Pause, Play } from "lucide-react";
import { averageSpectrum, peakFrequency, spectrumDb, stft } from "../lib/dsp";
import { autoCorrelate } from "../lib/pitchDetection";
import { noteName } from "../lib/notes";

const F_MAX_SPECTRUM = 4000; // Hz shown in the frequency view (a voice's fundamental and harmonics)
const F_MAX_SPECTROGRAM = 2000; // Hz shown in the spectrogram
const DB_RANGE = 70; // dB from the loudest bin to the bottom of the colour scale
const LIVE_PITCH_POINTS = 360; // about 6 s of live pitch history at 60 frames per second

const hzToMidi = (hz) => 69 + 12 * Math.log2(hz / 440);

function palette(el) {
  const s = getComputedStyle(el);
  const get = (name, fallback) => s.getPropertyValue(name).trim() || fallback;
  return { text: get("--text", "#1f1b16"), muted: get("--text-muted", "#7b7266"), accent: get("--accent", "#d9762f"), surface: get("--surface", "#fbf8f1"), line: get("--line-strong", "rgba(0,0,0,.18)") };
}

function hexToRgb(hex) {
  const h = hex.replace("#", "");
  const v = h.length === 3 ? h.split("").map((c) => c + c).join("") : h.slice(0, 6);
  return [0, 2, 4].map((i) => parseInt(v.slice(i, i + 2), 16));
}

// colour for a 0..1 level: page surface -> accent -> primary text
function heatColor(t, surface, accent, text) {
  const mix = (a, b, u) => a.map((v, i) => Math.round(v + (b[i] - v) * u));
  return t < 0.65 ? mix(surface, accent, t / 0.65) : mix(accent, text, (t - 0.65) / 0.35);
}

function setupCanvas(canvas) {
  const ratio = window.devicePixelRatio || 1;
  const { width, height } = canvas.getBoundingClientRect();
  if (canvas.width !== Math.round(width * ratio) || canvas.height !== Math.round(height * ratio)) {
    canvas.width = Math.round(width * ratio);
    canvas.height = Math.round(height * ratio);
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  return { ctx, width, height };
}

function gridLines(ctx, width, height, color) {
  ctx.fillStyle = color;
  for (let i = 1; i < 4; i += 1) ctx.fillRect(0, Math.round((height / 4) * i), width, 1);
}

// ---------------------------------------------------------------- decode the take
function useRecording(audioUrl, isRecording) {
  // the decoded take is tagged with its URL, so a stale one is never shown for a newer recording
  const [decoded, setDecoded] = useState(null);
  useEffect(() => {
    if (isRecording || !audioUrl) return undefined;
    let cancelled = false;
    (async () => {
      try {
        const buffer = await (await fetch(audioUrl)).arrayBuffer();
        const context = new (window.AudioContext || window.webkitAudioContext)();
        const audio = await context.decodeAudioData(buffer);
        context.close();
        if (!cancelled) setDecoded({ url: audioUrl, samples: audio.getChannelData(0), sampleRate: audio.sampleRate, duration: audio.duration });
      } catch {
        /* undecodable in this browser: the lab stays empty */
      }
    })();
    return () => { cancelled = true; };
  }, [audioUrl, isRecording]);
  return !isRecording && decoded && decoded.url === audioUrl ? decoded : null;
}

// ---------------------------------------------------------------- static views
function drawWaveform(ctx, width, height, rec, colors) {
  const { samples } = rec;
  const per = samples.length / width;
  const mid = height / 2;
  ctx.fillStyle = colors.accent;
  for (let x = 0; x < width; x += 1) {
    let lo = 1;
    let hi = -1;
    const end = Math.min(samples.length, Math.floor((x + 1) * per));
    for (let i = Math.floor(x * per); i < end; i += 1) {
      const v = samples[i];
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    }
    if (hi < lo) continue;
    ctx.fillRect(x, mid - hi * mid * 0.92, 1, Math.max(1, (hi - lo) * mid * 0.92));
  }
}

function drawSpectrum(ctx, width, height, spec, sampleRate, n, colors) {
  const kMax = Math.floor((F_MAX_SPECTRUM * n) / sampleRate);
  let top = -Infinity;
  for (let k = 1; k <= kMax; k += 1) top = Math.max(top, spec[k]);
  const y = (db) => height - 6 - Math.max(0, Math.min(1, (db - (top - DB_RANGE)) / DB_RANGE)) * (height - 16);
  ctx.beginPath();
  ctx.moveTo(0, height);
  for (let k = 1; k <= kMax; k += 1) ctx.lineTo((k / kMax) * width, y(spec[k]));
  ctx.lineTo(width, height);
  ctx.closePath();
  ctx.globalAlpha = 0.16;
  ctx.fillStyle = colors.accent;
  ctx.fill();
  ctx.globalAlpha = 1;
  ctx.beginPath();
  for (let k = 1; k <= kMax; k += 1) {
    const px = (k / kMax) * width;
    if (k === 1) ctx.moveTo(px, y(spec[k]));
    else ctx.lineTo(px, y(spec[k]));
  }
  ctx.strokeStyle = colors.accent;
  ctx.lineWidth = 1.5;
  ctx.stroke();
}

function spectrogramImage(frames, sampleRate, n, colors) {
  const rows = Math.floor((F_MAX_SPECTROGRAM * n) / sampleRate);
  let top = -Infinity;
  for (const f of frames) for (let k = 1; k <= rows; k += 1) top = Math.max(top, f[k]);
  const img = document.createElement("canvas");
  img.width = frames.length;
  img.height = rows;
  const ictx = img.getContext("2d");
  const data = ictx.createImageData(frames.length, rows);
  const [surface, accent, text] = [colors.surface, colors.accent, colors.text].map(hexToRgb);
  frames.forEach((f, x) => {
    for (let r = 0; r < rows; r += 1) {
      const t = Math.max(0, Math.min(1, (f[r + 1] - (top - DB_RANGE)) / DB_RANGE));
      const [cr, cg, cb] = heatColor(t, surface, accent, text);
      const i = ((rows - 1 - r) * frames.length + x) * 4;
      data.data[i] = cr;
      data.data[i + 1] = cg;
      data.data[i + 2] = cb;
      data.data[i + 3] = 255;
    }
  });
  ictx.putImageData(data, 0, 0);
  return img;
}

function drawPitch(ctx, width, height, midis, colors) {
  const valid = midis.filter(Number.isFinite);
  if (valid.length < 2) return;
  const lo = Math.min(...valid) - 1;
  const hi = Math.max(...valid) + 1;
  const y = (m) => height - 8 - ((m - lo) / (hi - lo)) * (height - 16);
  ctx.strokeStyle = colors.accent;
  ctx.lineWidth = 2;
  ctx.lineJoin = "round";
  ctx.beginPath();
  let pen = false;
  midis.forEach((m, i) => {
    const x = (i / Math.max(1, midis.length - 1)) * width;
    if (!Number.isFinite(m)) { pen = false; return; }
    if (pen) ctx.lineTo(x, y(m));
    else { ctx.moveTo(x, y(m)); pen = true; }
  });
  ctx.stroke();
}

function playheadLine(ctx, x, height, color) {
  ctx.fillStyle = color;
  ctx.fillRect(Math.round(x), 0, 1.5, height);
}

// ---------------------------------------------------------------- component
export default function LabView({ mode, audioUrl, isRecording, analyserRef, contour }) {
  const canvasRef = useRef(null);
  const recording = useRecording(audioUrl, isRecording);
  const [themeTick, setThemeTick] = useState(0);
  const [playing, setPlaying] = useState(false);
  const audioRef = useRef(null);

  // heavy maths once per take
  const avgSpec = useMemo(() => (recording ? averageSpectrum(recording.samples, 4096) : null), [recording]);
  const peakHz = useMemo(() => (avgSpec ? peakFrequency(avgSpec, recording.sampleRate, 4096) : null), [avgSpec, recording]);
  const stftData = useMemo(() => (recording ? stft(recording.samples, 2048, 480) : null), [recording]);
  const range = useMemo(() => {
    const v = (contour || []).filter(Number.isFinite);
    return v.length > 1 ? { lo: Math.min(...v), hi: Math.max(...v) } : null;
  }, [contour]);

  useEffect(() => {
    const obs = new MutationObserver(() => setThemeTick((t) => t + 1));
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    const onResize = () => setThemeTick((t) => t + 1);
    window.addEventListener("resize", onResize);
    return () => { obs.disconnect(); window.removeEventListener("resize", onResize); };
  }, []);

  // live views while recording
  useEffect(() => {
    if (!isRecording) return undefined;
    const canvas = canvasRef.current;
    let frame;
    let scroll = null;
    const history = [];
    const tick = () => {
      const analyser = analyserRef.current;
      if (canvas && analyser) {
        const { ctx, width, height } = setupCanvas(canvas);
        const colors = palette(canvas);
        const buf = new Float32Array(analyser.fftSize);
        analyser.getFloatTimeDomainData(buf);
        const sr = analyser.context.sampleRate;
        if (mode !== "spectrogram") ctx.clearRect(0, 0, width, height);
        if (mode === "waveform") {
          gridLines(ctx, width, height, colors.line);
          // auto-scale so a quiet hum is still visible (gain capped so silence stays flat)
          let peak = 0;
          for (let i = 0; i < buf.length; i += 1) peak = Math.max(peak, Math.abs(buf[i]));
          const gain = 0.92 / Math.max(peak, 0.02);
          ctx.strokeStyle = colors.accent;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          for (let i = 0; i < buf.length; i += 1) {
            const x = (i / (buf.length - 1)) * width;
            const yy = height / 2 - buf[i] * (height / 2) * gain;
            if (i === 0) ctx.moveTo(x, yy);
            else ctx.lineTo(x, yy);
          }
          ctx.stroke();
        } else if (mode === "frequency") {
          gridLines(ctx, width, height, colors.line);
          drawSpectrum(ctx, width, height, spectrumDb(buf), sr, buf.length, colors);
        } else if (mode === "spectrogram") {
          if (!scroll) {
            scroll = document.createElement("canvas");
            scroll.width = Math.max(1, Math.round(width));
            scroll.height = Math.max(1, Math.round(height));
            const sctx = scroll.getContext("2d");
            sctx.fillStyle = colors.surface;
            sctx.fillRect(0, 0, scroll.width, scroll.height);
          }
          const sctx = scroll.getContext("2d");
          sctx.drawImage(scroll, -2, 0);
          const spec = spectrumDb(buf);
          const rows = Math.floor((F_MAX_SPECTROGRAM * buf.length) / sr);
          let top = -Infinity;
          for (let k = 1; k <= rows; k += 1) top = Math.max(top, spec[k]);
          top = Math.max(top, -20); // keep near-silence dark instead of stretching noise to full colour
          const [surface, accent, text] = [colors.surface, colors.accent, colors.text].map(hexToRgb);
          for (let py = 0; py < scroll.height; py += 1) {
            const k = 1 + Math.floor(((scroll.height - 1 - py) / scroll.height) * rows);
            const t = Math.max(0, Math.min(1, (spec[k] - (top - DB_RANGE)) / DB_RANGE));
            const [cr, cg, cb] = heatColor(t, surface, accent, text);
            sctx.fillStyle = `rgb(${cr},${cg},${cb})`;
            sctx.fillRect(scroll.width - 2, py, 2, 1);
          }
          ctx.drawImage(scroll, 0, 0, width, height);
        } else if (mode === "pitch") {
          const hz = autoCorrelate(buf, sr);
          history.push(hz > 70 && hz < 1200 ? hzToMidi(hz) : NaN);
          if (history.length > LIVE_PITCH_POINTS) history.shift();
          gridLines(ctx, width, height, colors.line);
          drawPitch(ctx, width, height, history, colors);
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [isRecording, mode, analyserRef]);

  // whole-take views
  useEffect(() => {
    if (isRecording) return undefined;
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    let frame;
    const draw = () => {
      const { ctx, width, height } = setupCanvas(canvas);
      const colors = palette(canvas);
      ctx.clearRect(0, 0, width, height);
      const audio = audioRef.current;
      const progress = audio && audio.duration ? audio.currentTime / audio.duration : null;
      if (mode === "pitch" && contour?.length > 1) {
        gridLines(ctx, width, height, colors.line);
        drawPitch(ctx, width, height, contour, colors);
      } else if (recording) {
        if (mode === "waveform") {
          ctx.fillStyle = colors.line;
          ctx.fillRect(0, Math.round(height / 2), width, 1);
          drawWaveform(ctx, width, height, recording, colors);
          if (progress !== null) playheadLine(ctx, progress * width, height, colors.text);
        } else if (mode === "frequency" && avgSpec) {
          gridLines(ctx, width, height, colors.line);
          drawSpectrum(ctx, width, height, avgSpec, recording.sampleRate, 4096, colors);
          if (peakHz) {
            const x = (peakHz / F_MAX_SPECTRUM) * width;
            ctx.setLineDash([3, 4]);
            ctx.strokeStyle = colors.text;
            ctx.beginPath();
            ctx.moveTo(x, 0);
            ctx.lineTo(x, height);
            ctx.stroke();
            ctx.setLineDash([]);
          }
        } else if (mode === "spectrogram" && stftData?.frames.length) {
          const img = spectrogramImage(stftData.frames, recording.sampleRate, stftData.n, colors);
          ctx.imageSmoothingEnabled = true;
          ctx.drawImage(img, 0, 0, width, height);
          if (progress !== null) playheadLine(ctx, progress * width, height, colors.text);
        }
      }
      if (playing) frame = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, [isRecording, mode, recording, avgSpec, peakHz, stftData, contour, playing, themeTick]);

  // play the take with a moving playhead
  useEffect(() => {
    if (!audioUrl) return undefined;
    const audio = new Audio(audioUrl);
    audio.onended = () => setPlaying(false);
    audioRef.current = audio;
    return () => { audio.pause(); audioRef.current = null; setPlaying(false); };
  }, [audioUrl]);

  const togglePlay = () => {
    const audio = audioRef.current;
    if (!audio) return;
    if (playing) { audio.pause(); setPlaying(false); }
    else { if (audio.ended) audio.currentTime = 0; audio.play(); setPlaying(true); }
  };

  const showPitch = mode === "pitch" && contour?.length > 1;
  const hasTake = Boolean(recording);
  const empty = !isRecording && !hasTake && !showPitch;

  let label = "";
  let caption = "";
  let axis = null;
  if (isRecording) {
    label = "Live from the microphone";
    caption = {
      waveform: "The last 2048 samples of the microphone signal, redrawn every frame",
      frequency: "Fourier transform (2048-point FFT, Hann window) of the current sound, 0 to 4 kHz",
      spectrogram: "A new 2048-point FFT column every frame, scrolling left; 0 to 2 kHz, louder is darker",
      pitch: "Pitch of each frame in the browser, by autocorrelation (display only)",
    }[mode];
  } else if (showPitch) {
    label = "Pitch line the engine extracted (YIN), used for matching";
    caption = `${(contour.length / 10).toFixed(1)} s of melody, 10 values per second${range ? ` · ${noteName(range.lo)} to ${noteName(range.hi)}` : ""}`;
    axis = ["0 s", `${(contour.length / 20).toFixed(1)} s`, `${(contour.length / 10).toFixed(1)} s of melody`];
  } else if (hasTake) {
    const { duration, sampleRate, samples } = recording;
    label = "Your recording";
    if (mode === "waveform") {
      caption = `${duration.toFixed(2)} s · ${sampleRate.toLocaleString("en")} samples per second · ${samples.length.toLocaleString("en")} samples`;
      axis = ["0 s", `${(duration / 2).toFixed(1)} s`, `${duration.toFixed(1)} s`];
    } else if (mode === "frequency") {
      caption = `Average spectrum of the louder half of the take · 4096-point FFT, Hann window${peakHz ? ` · strongest peak ${peakHz.toFixed(0)} Hz (${noteName(hzToMidi(peakHz))})` : ""}`;
      axis = ["0 Hz", "1 kHz", "2 kHz", "3 kHz", "4 kHz"];
    } else if (mode === "spectrogram") {
      caption = `${stftData?.frames.length ?? 0} FFT frames of 2048 samples, one every ${stftData ? ((stftData.hop / sampleRate) * 1000).toFixed(0) : "–"} ms · 0 to 2 kHz, louder is darker`;
      axis = ["0 s", `${(duration / 2).toFixed(1)} s`, `${duration.toFixed(1)} s`];
    } else if (mode === "pitch") {
      caption = "Search the melody to see the pitch line the engine extracts from it";
    }
  }

  return (
    <div className="lab-view">
      <div className="lab-view__head">
        <span className="visual-label">{empty ? "Nothing recorded yet" : label}</span>
        {hasTake && !isRecording && (mode === "waveform" || mode === "spectrogram") && (
          <button type="button" className="lab-play" onClick={togglePlay}>
            {playing ? <Pause size={16} strokeWidth={1.5} /> : <Play size={16} strokeWidth={1.5} />}
            {playing ? "Pause" : "Play with playhead"}
          </button>
        )}
      </div>
      <div className="lab-view__frame">
        <canvas ref={canvasRef} className="lab-canvas" aria-label={`${mode} of ${isRecording ? "the live microphone" : "your recording"}`} />
        {empty && <p className="lab-empty">Record or upload a hum above. Its waveform, spectrum, spectrogram and pitch appear here, live while you record.</p>}
        {!empty && !isRecording && mode === "pitch" && !showPitch && <p className="lab-empty">{caption}</p>}
      </div>
      {axis && <div className="visual-axis lab-axis">{axis.map((a) => <span key={a}>{a}</span>)}</div>}
      {caption && !(mode === "pitch" && !showPitch && !isRecording) && <p className="lab-caption">{caption}</p>}
    </div>
  );
}
