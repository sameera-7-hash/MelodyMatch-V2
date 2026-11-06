"""YIN fundamental-frequency estimator (de Cheveigne & Kawahara, 2002).

For each frame we compute, over an integration window of W samples,
    d(tau)  = sum_{j=0}^{W-1} (x[j] - x[j+tau])^2
            = E1 + E2(tau) - 2 r(tau)          (r = cross-correlation, via FFT)
then the cumulative-mean-normalised difference
    d'(tau) = d(tau) / ( (1/tau) sum_{k=1}^{tau} d(k) ),   d'(0) = 1
and pick the first tau with d'(tau) below a threshold (descending to the local
minimum), refined by parabolic interpolation. f0 = sr / tau.
d'(tau*) is the "aperiodicity": near 0 for a clean periodic signal, near 1 for noise.
"""
import numpy as np

from ..config import Config
from .windows import iter_frames


def _next_pow2(n: int) -> int:
    return 1 << (int(n) - 1).bit_length()


def difference_function(frames: np.ndarray, w: int, tau_max: int):
    """d(tau) for tau = 0..tau_max, for a batch of frames (B, L), L >= w + tau_max."""
    length = frames.shape[1]
    nfft = _next_pow2(length + w)
    fa = np.fft.rfft(frames[:, :w], nfft, axis=1)
    fb = np.fft.rfft(frames, nfft, axis=1)
    r = np.fft.irfft(np.conj(fa) * fb, nfft, axis=1)[:, : tau_max + 1]
    cs = np.concatenate([np.zeros((frames.shape[0], 1)), np.cumsum(frames ** 2, axis=1)], axis=1)
    e1 = cs[:, w]
    e2 = cs[:, w: w + tau_max + 1] - cs[:, : tau_max + 1]
    d = e1[:, None] + e2 - 2.0 * r
    d[:, 0] = 0.0
    return np.maximum(d, 0.0), e1


def cmnd(d: np.ndarray) -> np.ndarray:
    """Cumulative-mean-normalised difference function."""
    taus = np.arange(d.shape[1])
    csum = np.cumsum(d[:, 1:], axis=1)
    out = np.ones_like(d)
    safe = csum > 1e-10
    ratio = np.ones_like(csum)
    ratio[safe] = (d[:, 1:] * taus[1:])[safe] / csum[safe]
    out[:, 1:] = ratio
    return out


def pick_period(c: np.ndarray, tau_min: int, tau_max: int, thr: float):
    """Return (refined tau, aperiodicity) for one frame's CMND curve."""
    seg = c[tau_min: tau_max + 1]
    below = np.nonzero(seg < thr)[0]
    if below.size:
        t = tau_min + int(below[0])
        while t < tau_max and c[t + 1] < c[t]:
            t += 1
    else:
        t = tau_min + int(np.argmin(seg))
    shift = 0.0
    if 1 <= t < tau_max:
        s0, s1, s2 = c[t - 1], c[t], c[t + 1]
        den = s0 - 2.0 * s1 + s2
        if abs(den) > 1e-12:
            shift = float(np.clip(0.5 * (s0 - s2) / den, -1.0, 1.0))
    return t + shift, float(c[t])


def yin_f0(x: np.ndarray, cfg: Config):
    """Returns (f0_hz, voiced, aperiodicity, rms), one value per hop frame."""
    w = cfg.yin_window
    tau_min = int(cfg.sr // cfg.fmax)
    tau_max = int(np.ceil(cfg.sr / cfg.fmin))
    length = w + tau_max
    f0, aper, rms = [], [], []
    for fb in iter_frames(x, length, cfg.hop, batch=2048):
        d, e1 = difference_function(fb, w, tau_max)
        c = cmnd(d)
        rms.append(np.sqrt(e1 / w))
        for i in range(fb.shape[0]):
            tau, ap = pick_period(c[i], tau_min, tau_max, cfg.yin_threshold)
            f0.append(cfg.sr / tau)
            aper.append(ap)
    f0 = np.asarray(f0)
    aper = np.asarray(aper)
    rms = np.concatenate(rms)
    ref = np.percentile(rms, 95) if rms.size else 0.0
    voiced = (aper < cfg.voicing_threshold) & (rms > cfg.rms_gate_rel * ref)
    return f0, voiced, aper, rms
