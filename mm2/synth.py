"""Synthetic melodies, 'recordings' and simulated hums.

EVERYTHING HERE IS SYNTHETIC. It exists so the pipeline can be tested and measured
deterministically without audio files. Results on it say the maths works on idealised
signals; they say nothing certain about real voices, real songs or real microphones.
"""
from dataclasses import dataclass

import numpy as np

MAJOR = [0, 2, 4, 5, 7, 9, 11]


@dataclass
class SynthSong:
    id: str
    title: str
    notes: list          # [(midi, seconds), ...]
    tonic: int
    beat: float          # seconds per beat


def make_song(rng: np.random.Generator, idx: int) -> SynthSong:
    tonic = int(rng.integers(55, 61))
    bpm = float(rng.uniform(90, 130))
    beat = 60.0 / bpm
    scale = [n for n in (tonic + 12 * o + d for o in range(2) for d in MAJOR) if n <= 78]

    def motif(n=8):
        i = int(rng.integers(2, len(scale) - 2))
        out = []
        for _ in range(n):
            i = int(np.clip(i + rng.choice([-3, -2, -1, -1, 0, 1, 1, 2, 3]), 0, len(scale) - 1))
            out.append((float(scale[i]), float(rng.choice([0.5, 0.5, 1, 1, 1, 1.5, 2])) * beat))
        return out

    def vary(m):
        m = list(m)
        p, d = m[-1]
        j = int(np.clip(scale.index(int(p)) + int(rng.choice([-2, -1, 1, 2])), 0, len(scale) - 1))
        m[-1] = (float(scale[j]), d)
        return m

    a, b = motif(), motif()
    notes = a + vary(a) + b + vary(a) + vary(b) + a      # A A' B A'' B' A  (48 notes)
    return SynthSong(f"synth_{idx:03d}", f"Synthetic Song {idx:03d}", notes, tonic, beat)


def _tone(midi_track: np.ndarray, sr: int, harmonics) -> np.ndarray:
    f = 440.0 * 2.0 ** ((midi_track - 69.0) / 12.0)
    phase = 2.0 * np.pi * np.cumsum(f) / sr
    y = np.zeros_like(phase)
    for h, a in enumerate(harmonics, start=1):
        y += a * np.sin(h * phase)
    return y


def render_notes(notes, sr: int, harmonics=(1.0, 0.5, 0.33, 0.25), vib_hz=0.0, vib_depth=0.0,
                 gap: float = 0.03, rng=None) -> np.ndarray:
    segs = []
    for midi, dur in notes:
        n = max(int(dur * sr), 8)
        t = np.arange(n) / sr
        m = np.full(n, float(midi))
        if vib_depth > 0:
            phi = rng.uniform(0, 2 * np.pi) if rng is not None else 0.0
            m = m + vib_depth * np.sin(2 * np.pi * vib_hz * t + phi)
        y = _tone(m, sr, harmonics)
        ramp = max(int(0.02 * sr), 1)
        env = np.ones(n)
        env[:ramp] = np.linspace(0, 1, ramp)
        env[-ramp:] = np.linspace(1, 0, ramp)
        segs.append(y * env)
        segs.append(np.zeros(int(gap * sr)))
    return np.concatenate(segs)


def render_reference(song: SynthSong, sr: int, accompaniment: bool = True) -> np.ndarray:
    """Melody, optionally with a sustained chord pad underneath (to test polyphonic extraction)."""
    mel = render_notes(song.notes, sr)
    if not accompaniment:
        return mel / np.max(np.abs(mel))
    pad = np.zeros_like(mel)
    seg = int(2.0 * sr)
    roots = [0, 5, 7, 0]
    for k, s in enumerate(range(0, len(mel), seg)):
        n = min(seg, len(mel) - s)
        base = song.tonic - 12 + roots[k % 4]
        chord = sum(_tone(np.full(n, float(base + iv)), sr, (1.0, 0.5, 0.3)) for iv in (0, 4, 7))
        pad[s: s + n] = chord * 0.35
    out = mel + pad
    return out / np.max(np.abs(out))


def simulate_hum(rng: np.random.Generator, song: SynthSong, sr: int, snr_db: float = 20.0):
    """A messy imitation of a person humming an excerpt of `song`."""
    n = int(rng.integers(8, 13))
    start = int(rng.integers(0, len(song.notes) - n + 1))
    transpose = float(rng.uniform(-6, 6))
    tempo = float(rng.uniform(0.8, 1.25))
    drift = float(rng.uniform(-0.3, 0.3))
    notes = []
    for i, (m, d) in enumerate(song.notes[start: start + n]):
        mm = m + transpose + rng.normal(0, 0.25) + drift * i / n
        if rng.random() < 0.05:
            mm += float(rng.choice([-2, -1, 1, 2]))          # a wrong note
        notes.append((mm, d * tempo * float(np.exp(rng.normal(0, 0.12)))))
    audio = render_notes(notes, sr, harmonics=(1.0, 0.4, 0.2), vib_hz=5.5, vib_depth=0.15, rng=rng)
    noise = rng.normal(0, 1, len(audio))
    sig_p = np.mean(audio ** 2)
    noise *= np.sqrt(sig_p / (10 ** (snr_db / 10)) / np.mean(noise ** 2))
    audio = audio + noise
    return audio / np.max(np.abs(audio)), {"start": start, "n_notes": n, "transpose": transpose,
                                           "tempo": tempo}
