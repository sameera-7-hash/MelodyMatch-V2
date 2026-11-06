"""Melody extraction from polyphonic audio by harmonic summation + Viterbi tracking.

YIN assumes ONE periodic source, so it fails on a full song mix. For the reference
catalogue we instead compute a pitch-salience function: for each candidate f0 on a
log-frequency grid, sum the (compressed) STFT magnitude at its harmonics,
    S(f) = sum_{h=1}^{H} g^(h-1) * |X(h f)|^0.6
Peaks of S are likely fundamentals, because a real note puts energy at ALL of its
harmonics. A Viterbi pass with a jump penalty then picks a smooth path through the
per-frame salience, which suppresses octave flips and accompaniment blips.

Limits (be honest in the report): it picks the most salient pitch, which is the
melody only when the melody is the loudest harmonic source. It does no vocal
separation. Voicing is a simple salience/energy threshold.
"""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from ..config import Config
from .windows import hann, iter_frames


def viterbi_track(sal: np.ndarray, jump: int, penalty: float) -> np.ndarray:
    """Best path through sal (T, K) maximising sum(sal) - penalty * sum(|bin jump|)."""
    t_len, k = sal.shape
    score = sal[0].copy()
    back = np.zeros((t_len, k), dtype=np.int16)
    pen = penalty * np.abs(np.arange(-jump, jump + 1))[:, None]
    for t in range(1, t_len):
        padded = np.full(k + 2 * jump, -np.inf)
        padded[jump: jump + k] = score
        cand = sliding_window_view(padded, k) - pen   # cand[r, j] = score[j + r - jump] - pen[r]
        arg = np.argmax(cand, axis=0)
        best = cand[arg, np.arange(k)]
        back[t] = arg - jump
        score = sal[t] + best
    path = np.empty(t_len, dtype=int)
    path[-1] = int(np.argmax(score))
    for t in range(t_len - 1, 0, -1):
        path[t - 1] = path[t] + back[t, path[t]]
    return path


def melody_f0(x: np.ndarray, cfg: Config):
    """Returns (f0_hz, voiced, fps) for the most salient pitch track of x."""
    win = hann(cfg.sal_win)
    n_bins = cfg.sal_nfft // 2 + 1
    df = cfg.sr / cfg.sal_nfft
    b = cfg.sal_bins_per_semitone
    k = int(np.floor(12 * b * np.log2(cfg.sal_fmax / cfg.sal_fmin))) + 1
    cand_f = cfg.sal_fmin * 2.0 ** (np.arange(k) / (12.0 * b))
    h = cfg.sal_harmonics

    pos = (np.arange(1, h + 1)[:, None] * cand_f[None, :]) / df     # (H, K) fractional bins
    idx0 = np.floor(pos).astype(int)
    frac = pos - idx0
    valid = idx0 < n_bins - 1
    idx0 = np.minimum(idx0, n_bins - 2)
    weights = (cfg.sal_decay ** np.arange(h))[:, None] * valid

    sal_parts, rms_parts = [], []
    for fb in iter_frames(x, cfg.sal_win, cfg.sal_hop, batch=512):
        rms_parts.append(np.sqrt(np.mean(fb ** 2, axis=1)))
        mag = np.abs(np.fft.rfft(fb * win, cfg.sal_nfft, axis=1)) ** 0.6
        g = (1.0 - frac) * mag[:, idx0] + frac * mag[:, idx0 + 1]   # (B, H, K)
        sal_parts.append((g * weights).sum(axis=1))
    sal = np.concatenate(sal_parts, axis=0)
    rms = np.concatenate(rms_parts)

    peak = sal.max(axis=1)
    sal_norm = sal / (peak[:, None] + 1e-12)
    path = viterbi_track(sal_norm, cfg.sal_jump_bins, cfg.sal_jump_penalty)
    f0 = cand_f[path]

    ref_peak = np.percentile(peak, 95)
    ref_rms = np.percentile(rms, 95)
    voiced = (peak > cfg.sal_voicing_rel * ref_peak) & (rms > cfg.rms_gate_rel * ref_rms)
    return f0, voiced, cfg.sr / cfg.sal_hop
