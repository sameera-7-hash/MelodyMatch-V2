// Microphone capture that produces a WAV file in the browser.
//
// V2's backend decodes WAV natively; anything else (MediaRecorder's webm/ogg) needs ffmpeg on the
// server. Capturing raw samples and writing 16-bit PCM WAV makes recordings work without ffmpeg.
// The backend resamples to 16 kHz itself, so the browser's own sample rate is kept.

export async function startWavRecording() {
  const stream = await navigator.mediaDevices.getUserMedia({
    // Voice-call processing (noise suppression, auto gain) distorts the pitch and loudness of a hum.
    audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: 1 },
  });
  const audioContext = new (window.AudioContext || window.webkitAudioContext)();
  const source = audioContext.createMediaStreamSource(stream);

  // Analyser drives the live waveform and pitch readout in HeroRecorder.
  const analyser = audioContext.createAnalyser();
  analyser.fftSize = 2048;
  source.connect(analyser);

  // ScriptProcessorNode is deprecated but universally supported and needs no extra module file.
  const processor = audioContext.createScriptProcessor(4096, 1, 1);
  const chunks = [];
  processor.onaudioprocess = (event) => chunks.push(new Float32Array(event.inputBuffer.getChannelData(0)));
  source.connect(processor);
  processor.connect(audioContext.destination); // required for onaudioprocess to fire in some browsers

  return {
    audioContext,
    analyser,
    async stop() {
      processor.disconnect();
      source.disconnect();
      stream.getTracks().forEach((track) => track.stop());
      const samples = concat(chunks);
      const blob = encodeWav(samples, audioContext.sampleRate);
      return { blob, seconds: samples.length / audioContext.sampleRate };
    },
  };
}

function concat(chunks) {
  const out = new Float32Array(chunks.reduce((n, c) => n + c.length, 0));
  let offset = 0;
  for (const c of chunks) {
    out.set(c, offset);
    offset += c.length;
  }
  return out;
}

/** Mono 16-bit PCM WAV: 44-byte RIFF header followed by little-endian samples. */
export function encodeWav(samples, sampleRate) {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const text = (offset, s) => [...s].forEach((ch, i) => view.setUint8(offset + i, ch.charCodeAt(0)));
  text(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  text(8, "WAVE");
  text(12, "fmt ");
  view.setUint32(16, 16, true); // fmt chunk size
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  text(36, "data");
  view.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true);
  }
  const blob = new Blob([buffer], { type: "audio/wav" });
  blob.name = "hum.wav";
  return blob;
}
