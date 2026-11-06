"""From an f0 track to the representation used for matching.

Pipeline:  f0 (Hz) -> MIDI pitch -> median filter -> voicing clean-up
           -> pitch at `match_fps` steps (voiced steps only) -> semitone intervals.

Pitch in MIDI units:  m = 69 + 12 log2(f / 440).   One unit = one semitone.
Interval:             d[k] = m[k+1] - m[k]         (independent of the key sung in)
Octave folding:       d <- ((d + 6) mod 12) - 6    (immune to octave errors)
"""
import warnings

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ..config import Config


def hz_to_midi(f) -> np.ndarray:
    f = np.asarray(f, dtype=np.float64)
    with np.errstate(divide="ignore", invalid="ignore"):
        return 69.0 + 12.0 * np.log2(f / 440.0)


def midi_to_hz(m) -> np.ndarray:
    return 440.0 * 2.0 ** ((np.asarray(m, dtype=np.float64) - 69.0) / 12.0)


def median_filter_nan(x: np.ndarray, k: int) -> np.ndarray:
    """Sliding median of odd length k that ignores NaNs."""
    if k <= 1 or x.size == 0:
        return x.copy()
    pad = k // 2
    xp = np.pad(x, (pad, pad), mode="edge")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", category=RuntimeWarning)
        return np.nanmedian(sliding_window_view(xp, k), axis=1)


def runs(mask: np.ndarray):
    """(start, end) index pairs of consecutive True values."""
    m = np.concatenate([[0], mask.astype(np.int8), [0]])
    edges = np.flatnonzero(np.diff(m))
    return list(zip(edges[::2], edges[1::2]))


def clean_voicing(voiced: np.ndarray, max_gap: int, min_run: int) -> np.ndarray:
    v = voiced.copy()
    for s, e in runs(~v):
        if s > 0 and e < len(v) and (e - s) <= max_gap:
            v[s:e] = True
    for s, e in runs(v):
        if (e - s) < min_run:
            v[s:e] = False
    return v


def to_steps(midi: np.ndarray, voiced: np.ndarray, src_fps: float, dst_fps: float) -> np.ndarray:
    """Pool frames into steps of 1/dst_fps seconds. A step is voiced if at least half its
    frames are; its pitch is the median of those frames. Unvoiced steps are NaN."""
    n = len(midi)
    if n == 0:
        return np.array([])
    bins = np.floor(np.arange(n) / src_fps * dst_fps).astype(int)
    nb = int(bins[-1]) + 1
    edges = np.searchsorted(bins, np.arange(nb + 1))
    out = np.full(nb, np.nan)
    for i in range(nb):
        seg = slice(edges[i], edges[i + 1])
        v = voiced[seg]
        if v.size and v.mean() >= 0.5:
            out[i] = np.median(midi[seg][v])
    return out


def build_pitch_sequence(f0_hz: np.ndarray, voiced: np.ndarray, fps: float, cfg: Config) -> np.ndarray:
    """f0 track -> voiced-only pitch sequence at cfg.match_fps (float32 MIDI)."""
    midi = hz_to_midi(f0_hz)
    midi[~voiced] = np.nan
    k = max(3, int(round(cfg.median_sec * fps)) | 1)
    smooth = median_filter_nan(midi, k)

    v = clean_voicing(voiced, int(round(cfg.max_gap_sec * fps)), int(round(cfg.min_run_sec * fps)))
    ok = np.flatnonzero(~np.isnan(smooth))
    if ok.size == 0:
        return np.array([], dtype=np.float32)
    filled = np.interp(np.arange(len(smooth)), ok, smooth[ok])
    steps = to_steps(filled, v, fps, cfg.match_fps)
    return steps[~np.isnan(steps)].astype(np.float32)


def intervals(p: np.ndarray, fold: bool = True, lag: int = 1) -> np.ndarray:
    """Semitone differences d[k] = p[k+lag] - p[k]; optionally octave-folded into [-6, 6).

    lag=1 gives the plain note-to-note interval. lag>1 spreads every pitch change over `lag`
    consecutive values, which makes the sequence far less sparse and the DTW alignment far more
    discriminative (measured: stage-1 top-1 51% -> 93% on the synthetic set, see docs/MATH.md).
    """
    p = np.asarray(p, dtype=np.float64)
    d = p[lag:] - p[:-lag]
    if fold:
        d = np.mod(d + 6.0, 12.0) - 6.0
    return d


def time_scale(p: np.ndarray, factor: float) -> np.ndarray:
    """Stretch a pitch sequence in time by `factor` (linear interpolation)."""
    n = len(p)
    if n < 2 or factor == 1.0:
        return np.asarray(p, dtype=np.float64)
    new_n = max(3, int(round(n * factor)))
    return np.interp(np.linspace(0, n - 1, new_n), np.arange(n), p)


def segment_notes(p: np.ndarray, thr: float = 0.8, min_len: int = 2) -> np.ndarray:
    """Group a pitch sequence into notes: a new note starts when the pitch stays more than
    `thr` semitones away from the current note's median for `min_len` consecutive steps."""
    p = np.asarray(p, dtype=np.float64)
    if p.size == 0:
        return p
    notes, cur, pending = [], [p[0]], []
    for x in p[1:]:
        if abs(x - np.median(cur)) > thr:
            pending.append(x)
            if len(pending) >= min_len:
                notes.append(np.median(cur))
                cur, pending = pending, []
        else:
            cur.extend(pending)
            pending = []
            cur.append(x)
    notes.append(np.median(cur))
    return np.asarray(notes)
