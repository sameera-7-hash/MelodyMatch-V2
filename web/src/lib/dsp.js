// Signal processing for the Melody lab, written out in plain JavaScript (same maths as the
// backend's mm2/dsp/fft.py): iterative radix-2 Cooley-Tukey FFT, Hann window, magnitude
// spectrum in dB and a short-time Fourier transform (spectrogram).

/** In-place radix-2 FFT. re and im are Float64Array of the same power-of-two length.
 *  X[k] = sum_n x[n] e^{-2 pi i k n / N} */
export function fft(re, im) {
  const n = re.length;
  // bit-reversal permutation
  for (let i = 1, j = 0; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  // butterflies: combine pairs of half-size transforms with twiddle factors e^{-2 pi i k / size}
  for (let size = 2; size <= n; size <<= 1) {
    const half = size >> 1;
    const step = (-2 * Math.PI) / size;
    for (let start = 0; start < n; start += size) {
      for (let k = 0; k < half; k += 1) {
        const wr = Math.cos(step * k);
        const wi = Math.sin(step * k);
        const a = start + k;
        const b = a + half;
        const tr = re[b] * wr - im[b] * wi;
        const ti = re[b] * wi + im[b] * wr;
        re[b] = re[a] - tr;
        im[b] = im[a] - ti;
        re[a] += tr;
        im[a] += ti;
      }
    }
  }
}

const windows = new Map();
/** Periodic Hann window: w[k] = 0.5 - 0.5 cos(2 pi k / N) */
export function hann(n) {
  if (!windows.has(n)) windows.set(n, Float64Array.from({ length: n }, (_, k) => 0.5 - 0.5 * Math.cos((2 * Math.PI * k) / n)));
  return windows.get(n);
}

/** Magnitude spectrum of one frame in dB (bins 0..N/2), Hann windowed. */
export function spectrumDb(frame) {
  const n = frame.length;
  const w = hann(n);
  const re = new Float64Array(n);
  const im = new Float64Array(n);
  for (let i = 0; i < n; i += 1) re[i] = frame[i] * w[i];
  fft(re, im);
  const out = new Float32Array(n / 2 + 1);
  for (let k = 0; k <= n / 2; k += 1) out[k] = 20 * Math.log10(Math.hypot(re[k], im[k]) + 1e-9);
  return out;
}

/** Short-time Fourier transform: about `columns` frames of `n` samples spread over the signal.
 *  Returns { frames: Float32Array[] (dB per bin), hop, n }. */
export function stft(samples, n = 2048, columns = 400) {
  const hop = Math.max(64, Math.floor(Math.max(1, samples.length - n) / columns));
  const frames = [];
  for (let start = 0; start + n <= samples.length; start += hop) frames.push(spectrumDb(samples.subarray(start, start + n)));
  return { frames, hop, n };
}

/** Average spectrum (dB) over the loudest half of the frames, so silence does not dilute it. */
export function averageSpectrum(samples, n = 4096) {
  const hop = n / 2;
  const frames = [];
  for (let start = 0; start + n <= samples.length; start += hop) {
    const f = samples.subarray(start, start + n);
    let e = 0;
    for (let i = 0; i < n; i += 1) e += f[i] * f[i];
    frames.push({ e, start });
  }
  if (!frames.length) return null;
  frames.sort((a, b) => b.e - a.e);
  const keep = frames.slice(0, Math.max(1, Math.ceil(frames.length / 2)));
  const sum = new Float64Array(n / 2 + 1);
  for (const { start } of keep) {
    const s = spectrumDb(samples.subarray(start, start + n));
    for (let k = 0; k < s.length; k += 1) sum[k] += 10 ** (s[k] / 20);
  }
  return Float32Array.from(sum, (v) => 20 * Math.log10(v / keep.length + 1e-9));
}

/** Strongest peak of a dB spectrum between fLo and fHi, refined between bins with a parabola. */
export function peakFrequency(spectrum, sampleRate, n, fLo = 70, fHi = 1200) {
  const lo = Math.max(1, Math.floor((fLo * n) / sampleRate));
  const hi = Math.min(spectrum.length - 2, Math.ceil((fHi * n) / sampleRate));
  let k = lo;
  for (let i = lo; i <= hi; i += 1) if (spectrum[i] > spectrum[k]) k = i;
  const [a, b, c] = [spectrum[k - 1], spectrum[k], spectrum[k + 1]];
  const den = a - 2 * b + c;
  const shift = Math.abs(den) > 1e-9 ? Math.max(-1, Math.min(1, (0.5 * (a - c)) / den)) : 0;
  return ((k + shift) * sampleRate) / n;
}
