"""Subsequence Dynamic Time Warping.

Find the stretch of a long reference sequence r that best aligns with a short query q.
    D[0, j] = c(0, j)                       (the alignment may START anywhere in r)
    D[i, j] = c(i, j) + min( D[i-1, j-1],            diagonal: both advance
                             D[i-1, j-2] + pen,      reference advances 2 (query faster)
                             D[i-1, j]   + pen )     reference waits (query slower)
    cost    = min_j D[N-1, j] / N                    (the alignment may END anywhere)
with local cost c(i, j) = min(|q[i] - r[j]|, clip). The clip stops a single wrong note
dominating the score.

Every step consumes one query element, so row i depends only on row i-1 and each row is
computed with vectorised NumPy over all j.
"""
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np


@dataclass
class DTWResult:
    cost: float                       # mean local cost per query step (semitones)
    start: int = -1                   # first aligned reference index
    end: int = -1                     # last aligned reference index
    path: Optional[List[Tuple[int, int]]] = None


def subsequence_dtw(q, r, clip: float = 3.0, pen: float = 0.4, return_path: bool = False) -> DTWResult:
    q = np.asarray(q, dtype=np.float64)
    r = np.asarray(r, dtype=np.float64)
    n, m = len(q), len(r)
    if n == 0 or m == 0:
        return DTWResult(float("inf"))
    prev = np.minimum(np.abs(q[0] - r), clip)
    back = np.zeros((n, m), dtype=np.int8) if return_path else None
    cols = np.arange(m)
    for i in range(1, n):
        diag = np.full(m, np.inf)
        diag[1:] = prev[:-1]
        skip = np.full(m, np.inf)
        skip[2:] = prev[:-2] + pen
        stay = prev + pen
        stack = np.vstack((diag, skip, stay))
        choice = stack.argmin(axis=0)
        cur = np.minimum(np.abs(q[i] - r), clip) + stack[choice, cols]
        if return_path:
            back[i] = choice
        prev = cur
    end = int(np.argmin(prev))
    res = DTWResult(cost=float(prev[end] / n), end=end)
    if return_path:
        i, j = n - 1, end
        path = [(i, j)]
        while i > 0:
            c = back[i, j]
            j -= 1 if c == 0 else (2 if c == 1 else 0)
            i -= 1
            path.append((i, j))
        path.reverse()
        res.start = path[0][1]
        res.path = path
    return res


@dataclass
class ShiftResult:
    cost: float
    shift: float     # semitones added to the query so that it lines up with the reference
    end: int


def subsequence_dtw_shifts(q, r, shifts, clip: float = 3.0, pen: float = 0.4) -> ShiftResult:
    """Pitch-level subsequence DTW, minimised over a set of transpositions.

    Same recursion as `subsequence_dtw`, but the local cost is min(|q[i] + t - r[j]|, clip)
    and all transpositions t in `shifts` are processed together as an (S, M) array, so the
    Python loop still runs only over query steps.
    """
    q = np.asarray(q, dtype=np.float64)
    r = np.asarray(r, dtype=np.float64)
    shifts = np.asarray(shifts, dtype=np.float64)
    n, m, s = len(q), len(r), len(shifts)
    if n == 0 or m == 0 or s == 0:
        return ShiftResult(float("inf"), 0.0, -1)
    prev = np.minimum(np.abs((q[0] + shifts)[:, None] - r[None, :]), clip)
    diag = np.full((s, m), np.inf)
    skip = np.full((s, m), np.inf)
    for i in range(1, n):
        diag[:, 1:] = prev[:, :-1]
        np.add(prev[:, :-2], pen, out=skip[:, 2:])
        best = np.minimum(diag, skip)
        np.minimum(best, prev + pen, out=best)
        prev = np.minimum(np.abs((q[i] + shifts)[:, None] - r[None, :]), clip) + best
    si, j = np.unravel_index(int(np.argmin(prev)), prev.shape)
    return ShiftResult(float(prev[si, j] / n), float(shifts[si]), int(j))


def best_transposition_dtw(q, r, center: float, span: int, clip: float = 3.0, pen: float = 0.4,
                           refine: float = 0.5) -> ShiftResult:
    """Coarse search over integer transpositions center-span..center+span, then a fine search
    at +-`refine` semitones around the best one (hums are rarely exactly in tune)."""
    coarse = center + np.arange(-span, span + 1)
    first = subsequence_dtw_shifts(q, r, coarse, clip, pen)
    fine = first.shift + np.array([-refine, 0.0, refine])
    return subsequence_dtw_shifts(q, r, fine, clip, pen)


def subsequence_dtw_loops(q, r, clip: float = 3.0, pen: float = 0.4) -> float:
    """Slow, obviously-correct version of the same recursion. Used only to test the fast one."""
    n, m = len(q), len(r)
    big = float("inf")
    d = [[big] * m for _ in range(n)]
    for j in range(m):
        d[0][j] = min(abs(q[0] - r[j]), clip)
    for i in range(1, n):
        for j in range(m):
            best = big
            if j >= 1:
                best = min(best, d[i - 1][j - 1])
            if j >= 2:
                best = min(best, d[i - 1][j - 2] + pen)
            best = min(best, d[i - 1][j] + pen)
            d[i][j] = min(abs(q[i] - r[j]), clip) + best
    return min(d[n - 1]) / n


def cost_to_confidence(cost: float, tau: float) -> float:
    """0-100 display score: 100 * exp(-(cost / tau)^2). A monotone relabelling of the cost
    (0 semitones/step -> 100). It is NOT a calibrated probability."""
    return float(100.0 * np.exp(-((cost / tau) ** 2)))
