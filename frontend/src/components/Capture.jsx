import { useEffect, useRef, useState } from "react";
import { decodeFile, envelope, startRecording } from "../recorder.js";

const MAX_SECONDS = 20; // auto-stop so a forgotten recording does not grow forever
const MIN_SECONDS = 3; // the matcher needs >= 1.5 s of voiced melody; ask for a little more

export default function Capture({ disabled, busy, onSubmit }) {
  const [mode, setMode] = useState("record");
  const [take, setTake] = useState(null); // { blob, name, url, env, seconds, source }
  const [notice, setNotice] = useState("");

  useEffect(() => () => take && URL.revokeObjectURL(take.url), [take]);

  return (
    <div className="card capture">
      <div className="tabs" role="tablist">
        {[
          ["record", "🎙 Record a hum"],
          ["upload", "📁 Upload audio"],
        ].map(([id, label]) => (
          <button
            key={id}
            role="tab"
            aria-selected={mode === id}
            className={"tab" + (mode === id ? " tab-active" : "")}
            onClick={() => setMode(id)}
          >
            {label}
          </button>
        ))}
      </div>

      {mode === "record" ? (
        <Recorder onTake={setTake} onNotice={setNotice} disabled={disabled} />
      ) : (
        <Uploader onTake={setTake} onNotice={setNotice} disabled={disabled} />
      )}

      {notice && <p className="notice">{notice}</p>}

      {take && (
        <div className="take">
          <Waveform env={take.env} />
          <div className="take-row">
            <audio controls src={take.url} />
            <span className="muted">
              {take.name} · {take.seconds.toFixed(1)} s
            </span>
          </div>
          <button className="btn btn-primary btn-wide" disabled={disabled} onClick={() => onSubmit(take.blob, take.name)}>
            {busy ? "Matching…" : "Find this song"}
          </button>
        </div>
      )}
    </div>
  );
}

function Recorder({ onTake, onNotice, disabled }) {
  const [rec, setRec] = useState(null);
  const [level, setLevel] = useState(0);
  const [elapsed, setElapsed] = useState(0);
  const timer = useRef(null);
  const recRef = useRef(null);

  async function start() {
    onNotice("");
    onTake(null);
    try {
      const r = await startRecording({ onLevel: (l) => setLevel(l) });
      recRef.current = r;
      setRec(r);
      const t0 = performance.now();
      setElapsed(0);
      timer.current = setInterval(() => {
        const s = (performance.now() - t0) / 1000;
        setElapsed(s);
        if (s >= MAX_SECONDS) stop();
      }, 100);
    } catch (e) {
      onNotice(
        e && e.name === "NotAllowedError"
          ? "Microphone permission was denied. Allow it in the browser's address bar, or upload a file instead."
          : `Could not open the microphone: ${e.message || e}`
      );
    }
  }

  async function stop() {
    clearInterval(timer.current);
    const r = recRef.current;
    recRef.current = null;
    if (!r) return;
    setRec(null);
    setLevel(0);
    const { samples, sampleRate, blob } = await r.stop();
    const seconds = samples.length / sampleRate;
    if (seconds < MIN_SECONDS)
      onNotice(`That was only ${seconds.toFixed(1)} s. Hum for at least ${MIN_SECONDS} s for a reliable match.`);
    onTake({ blob, name: "hum.wav", url: URL.createObjectURL(blob), env: envelope(samples), seconds });
  }

  useEffect(() => () => clearInterval(timer.current), []);

  return (
    <div className="recorder">
      <p className="hint">
        Hum, sing or whistle about <strong>5–15 seconds</strong> of the tune. Any key and any speed is fine.
      </p>
      <div className="rec-row">
        {rec ? (
          <button className="btn btn-stop" onClick={stop}>
            ■ Stop
          </button>
        ) : (
          <button className="btn btn-record" onClick={start} disabled={disabled}>
            ● Start recording
          </button>
        )}
        <div className="meter" aria-label="input level">
          <div className="meter-fill" style={{ width: `${Math.min(100, level * 400)}%` }} />
        </div>
        <span className="timer">
          {elapsed.toFixed(1)} / {MAX_SECONDS} s
        </span>
      </div>
    </div>
  );
}

function Uploader({ onTake, onNotice, disabled }) {
  async function pick(e) {
    const file = e.target.files && e.target.files[0];
    if (!file) return;
    onNotice("");
    let env = new Float32Array(0);
    let seconds = 0;
    try {
      const decoded = await decodeFile(file);
      env = envelope(decoded.samples);
      seconds = decoded.seconds;
    } catch {
      onNotice("The browser cannot preview this file, but it will still be sent to the server.");
    }
    onTake({ blob: file, name: file.name, url: URL.createObjectURL(file), env, seconds });
  }

  return (
    <div className="uploader">
      <p className="hint">
        WAV always works. MP3, M4A, OGG and WebM work if <code>ffmpeg</code> is installed on the server.
      </p>
      <label className={"drop" + (disabled ? " drop-disabled" : "")}>
        <input type="file" accept="audio/*,.wav,.mp3,.m4a,.ogg,.webm" onChange={pick} disabled={disabled} />
        <span>Choose an audio file…</span>
      </label>
    </div>
  );
}

function Waveform({ env }) {
  const ref = useRef(null);
  useEffect(() => {
    const c = ref.current;
    if (!c) return;
    const dpr = window.devicePixelRatio || 1;
    const w = c.clientWidth;
    const h = c.clientHeight;
    c.width = w * dpr;
    c.height = h * dpr;
    const g = c.getContext("2d");
    g.scale(dpr, dpr);
    g.clearRect(0, 0, w, h);
    const color = getComputedStyle(c).getPropertyValue("--accent").trim() || "#6d5efc";
    g.fillStyle = color;
    const peak = Math.max(1e-6, ...env);
    const bw = w / Math.max(1, env.length);
    env.forEach((v, i) => {
      const bh = Math.max(1, (v / peak) * (h - 4));
      g.fillRect(i * bw + 0.5, (h - bh) / 2, Math.max(1, bw - 1), bh);
    });
  }, [env]);
  return <canvas ref={ref} className="wave" aria-label="waveform of the recording" />;
}
