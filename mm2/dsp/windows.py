"""Window functions and signal framing."""
import numpy as np


def hann(n: int, periodic: bool = True) -> np.ndarray:
    """w[k] = 0.5 - 0.5 cos(2 pi k / N), N = n (periodic, for spectral analysis)
    or n - 1 (symmetric)."""
    k = np.arange(n)
    big_n = n if periodic else max(n - 1, 1)
    return 0.5 - 0.5 * np.cos(2.0 * np.pi * k / big_n)


def hamming(n: int, periodic: bool = True) -> np.ndarray:
    """w[k] = 0.54 - 0.46 cos(2 pi k / N)."""
    k = np.arange(n)
    big_n = n if periodic else max(n - 1, 1)
    return 0.54 - 0.46 * np.cos(2.0 * np.pi * k / big_n)


def n_frames_for(n_samples: int, frame_len: int, hop: int) -> int:
    if n_samples <= frame_len:
        return 1
    return 1 + int(np.ceil((n_samples - frame_len) / hop))


def iter_frames(x: np.ndarray, frame_len: int, hop: int, batch: int = 1024):
    """Yield (batch, frame_len) blocks of overlapping frames, zero-padding the end.

    Frame t covers samples [t*hop, t*hop + frame_len). Done in batches so a
    4-minute song never needs its full frame matrix in memory at once.
    """
    x = np.asarray(x, dtype=np.float64)
    n = n_frames_for(len(x), frame_len, hop)
    total = (n - 1) * hop + frame_len
    padded = np.zeros(total)
    padded[: len(x)] = x
    base = np.arange(frame_len)[None, :]
    for s in range(0, n, batch):
        e = min(s + batch, n)
        idx = (np.arange(s, e) * hop)[:, None] + base
        yield padded[idx]


def frame_signal(x: np.ndarray, frame_len: int, hop: int) -> np.ndarray:
    return np.concatenate(list(iter_frames(x, frame_len, hop)), axis=0)
