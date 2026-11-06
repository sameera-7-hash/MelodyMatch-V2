"""Fourier transform.

`fft_radix2` is a from-scratch iterative Cooley-Tukey implementation:
    X[k] = sum_n x[n] exp(-2 pi i k n / N),  N a power of two.
It is tested against numpy.fft and kept as the verified reference for the maths.
The hot paths (YIN, salience) call numpy.fft, which computes the same transform faster.
"""
import numpy as np


def fft_radix2(x) -> np.ndarray:
    a = np.asarray(x, dtype=complex)
    n = a.shape[0]
    if n == 0 or (n & (n - 1)) != 0:
        raise ValueError("length must be a power of two")
    if n == 1:
        return a.copy()
    bits = n.bit_length() - 1
    rev = np.array([int(format(i, f"0{bits}b")[::-1], 2) for i in range(n)])
    a = a[rev]
    size = 2
    while size <= n:
        half = size // 2
        w = np.exp(-2j * np.pi * np.arange(half) / size)      # twiddle factors
        a = a.reshape(-1, size)
        even = a[:, :half]
        odd = a[:, half:] * w
        a = np.concatenate([even + odd, even - odd], axis=1).reshape(-1)
        size *= 2
    return a


def ifft_radix2(X) -> np.ndarray:
    """x[n] = (1/N) sum_k X[k] exp(+2 pi i k n / N), via conj(FFT(conj(X)))/N."""
    X = np.asarray(X, dtype=complex)
    return np.conj(fft_radix2(np.conj(X))) / X.shape[0]


def stft_magnitude(x, n_fft: int, win: np.ndarray, hop: int) -> np.ndarray:
    """|STFT| with shape (frames, n_fft//2 + 1). Uses numpy.fft for speed."""
    from .windows import frame_signal

    frames = frame_signal(x, len(win), hop) * win[None, :]
    return np.abs(np.fft.rfft(frames, n_fft, axis=1))
