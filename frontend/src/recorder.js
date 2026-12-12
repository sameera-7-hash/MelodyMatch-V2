// Microphone recorder that produces a WAV file in the browser.
//
// Why not MediaRecorder? It produces webm/ogg, which the backend can only decode with ffmpeg.
// Capturing raw samples and writing a 16-bit PCM WAV means recordings work even when ffmpeg
// is not installed. The backend resamples to 16 kHz itself.

export async function startRecording({ onLevel } = {}) {
  const stream = await navigator.mediaDevices.getUserMedia({
    // Browser "voice call" processing (noise suppression, gain control) distorts a hum's pitch
    // and loudness, so it is switched off.
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
  });
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  const source = ctx.createMediaStreamSource(stream);
  // ScriptProcessorNode is deprecated but universally supported and needs no extra module file.
  const proc = ctx.createScriptProcessor(4096, 1, 1);
  const chunks = [];
  proc.onaudioprocess = (e) => {
    const data = e.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(data));
    if (onLevel) {
      let sum = 0;
      for (let i = 0; i < data.length; i++) sum += data[i] * data[i];
      onLevel(Math.sqrt(sum / data.length));
    }
  };
  source.connect(proc);
  proc.connect(ctx.destination); // required for onaudioprocess to fire in some browsers

  return {
    sampleRate: ctx.sampleRate,
    async stop() {
      proc.disconnect();
      source.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      await ctx.close();
      const samples = concat(chunks);
      return { samples, sampleRate: ctx.sampleRate, blob: encodeWav(samples, ctx.sampleRate) };
    },
  };
}

function concat(chunks) {
  const n = chunks.reduce((a, c) => a + c.length, 0);
  const out = new Float32Array(n);
  let o = 0;
  for (const c of chunks) {
    out.set(c, o);
    o += c.length;
  }
  return out;
}

/** Mono 16-bit PCM WAV: 44-byte RIFF header + little-endian samples. */
export function encodeWav(samples, sampleRate) {
  const buf = new ArrayBuffer(44 + samples.length * 2);
  const v = new DataView(buf);
  const str = (off, s) => [...s].forEach((ch, i) => v.setUint8(off + i, ch.charCodeAt(0)));
  str(0, "RIFF");
  v.setUint32(4, 36 + samples.length * 2, true);
  str(8, "WAVE");
  str(12, "fmt ");
  v.setUint32(16, 16, true); // fmt chunk size
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * 2, true); // byte rate
  v.setUint16(32, 2, true); // block align
  v.setUint16(34, 16, true); // bits per sample
  str(36, "data");
  v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  return new Blob([buf], { type: "audio/wav" });
}

/** Peak envelope of `samples` in `n` buckets, for drawing a waveform. */
export function envelope(samples, n = 160) {
  const out = new Float32Array(n);
  const step = Math.max(1, Math.floor(samples.length / n));
  for (let b = 0; b < n; b++) {
    let m = 0;
    for (let i = b * step; i < Math.min(samples.length, (b + 1) * step); i++) m = Math.max(m, Math.abs(samples[i]));
    out[b] = m;
  }
  return out;
}

/** Decode any browser-playable audio file to samples (for the uploaded-file waveform). */
export async function decodeFile(file) {
  const ctx = new (window.AudioContext || window.webkitAudioContext)();
  try {
    const audio = await ctx.decodeAudioData(await file.arrayBuffer());
    return { samples: audio.getChannelData(0), seconds: audio.duration };
  } finally {
    ctx.close();
  }
}
