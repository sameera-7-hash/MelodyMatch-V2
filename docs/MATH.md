# The mathematics in V2

**Windowing** Hann (periodic form, used for spectra): w[n] = 0.5 - 0.5 cos(2*pi*n/N). Frames of length N, hop H.

**FFT** X[k] = sum_n x[n] e^{-j 2 pi k n / N}; radix-2 splits into even/odd halves (O(N log N)).

**YIN** (single voice)
- difference d(tau) = sum_j (x[j] - x[j+tau])^2, computed via FFT autocorrelation
- normalised d'(tau) = d(tau) * tau / sum_{k<=tau} d(k)
- pick first tau with d'(tau) < threshold (local minimum); refine by parabola; f0 = sr/tau
- d' at the pick = aperiodicity; high value = unvoiced.

**Harmonic salience** (full mixes) S(f) = sum_{h=1..8} 0.8^{h-1} |X(h f)|^0.6 (magnitude compressed); best f per frame,
smoothed with a Viterbi path that penalises large pitch jumps.

**Pitch scale** m = 69 + 12 log2(f / 440) (MIDI semitones). Intervals: m[k+L] - m[k], folded into
[-6, 6) so octave errors cost little. L = 3 (config `interval_lag`).

**Subsequence DTW** D[i,j] = c(q_i, r_j) + min(D[i-1,j-1], D[i-1,j-2]+p, D[i-1,j]+p), with
c = min(|a-b|, clip). The query may start and end anywhere in the song (D[0,j] = c(q_0,r_j)).
Cost = min_j D[n-1,j] / n.

**Matching** Stage 1: interval DTW (key-independent) on all songs -> shortlist of 8.
Stage 2: pitch DTW over transpositions (median offset +-8 semitones, refine +-0.5) and tempo scales
{0.75, 1, 1.33}. Score = cost + 0.2|ln scale| + 0.5 * stage-1 cost.

**Display confidence** 100 exp(-(cost/0.9)^2). Not a probability.
