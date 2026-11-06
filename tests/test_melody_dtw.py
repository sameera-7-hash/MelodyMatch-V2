import numpy as np
import pytest

from mm2.melody.contour import (clean_voicing, hz_to_midi, intervals, median_filter_nan,
                                midi_to_hz, runs, segment_notes, time_scale, to_steps)
from mm2.match.dtw import (best_transposition_dtw, cost_to_confidence, subsequence_dtw,
                           subsequence_dtw_loops, subsequence_dtw_shifts)


# ---------------------------------------------------------------- melody maths
def test_hz_midi_known_values():
    assert np.isclose(hz_to_midi(440.0), 69.0)
    assert np.isclose(hz_to_midi(261.6256), 60.0, atol=1e-3)
    assert np.isclose(midi_to_hz(hz_to_midi(333.3)), 333.3)


def test_intervals_are_transposition_invariant():
    p = np.array([60, 62, 64, 62, 67, 60], dtype=float)
    assert np.allclose(intervals(p + 5.3), intervals(p))


def test_interval_lag():
    p = np.array([60, 60, 60, 64, 64, 64, 64], dtype=float)
    assert np.allclose(intervals(p, fold=False, lag=1), [0, 0, 4, 0, 0, 0])
    assert np.allclose(intervals(p, fold=False, lag=3), [4, 4, 4, 0])     # the jump is spread over 3 values
    assert intervals(np.array([60.0, 61.0]), lag=3).size == 0


def test_octave_folding():
    assert np.allclose(intervals(np.array([60, 67]), fold=True), [-5.0])   # +7 folds to -5
    assert np.allclose(intervals(np.array([60, 72]), fold=True), [0.0])    # octave jump vanishes
    assert np.allclose(intervals(np.array([60, 67]), fold=False), [7.0])


def test_median_filter_removes_spike():
    x = np.array([60.0, 60.0, 72.0, 60.0, 60.0])
    assert np.allclose(median_filter_nan(x, 3), 60.0)


def test_runs_and_clean_voicing():
    v = np.array([1, 1, 0, 1, 1, 0, 0, 0, 0, 1, 0], dtype=bool)
    assert runs(v) == [(0, 2), (3, 5), (9, 10)]
    out = clean_voicing(v, max_gap=1, min_run=2)
    assert out.tolist() == [True] * 5 + [False] * 6     # gap of 1 filled, 1-long run dropped


def test_to_steps_pools_frames():
    midi = np.array([60.0] * 10 + [64.0] * 10)
    steps = to_steps(midi, np.ones(20, dtype=bool), src_fps=20, dst_fps=10)
    assert np.allclose(steps, [60, 60, 60, 60, 60, 64, 64, 64, 64, 64])


def test_time_scale_length():
    assert len(time_scale(np.arange(30.0), 1.5)) == 45


def test_segment_notes():
    p = np.array([60, 60.1, 59.9, 60, 62, 62.1, 61.9, 62, 65, 65, 65.1], dtype=float)
    assert np.allclose(segment_notes(p), [60.0, 62.0, 65.0], atol=0.2)


# ---------------------------------------------------------------- DTW
def test_embedded_subsequence_costs_zero():
    rng = np.random.default_rng(1)
    r = rng.integers(-4, 5, 200).astype(float)
    q = r[80:110].copy()
    res = subsequence_dtw(q, r, return_path=True)
    assert res.cost == pytest.approx(0.0, abs=1e-9)
    assert res.start == 80 and res.end == 109


def test_unrelated_query_costs_more():
    rng = np.random.default_rng(2)
    r = rng.integers(-4, 5, 300).astype(float)
    same = subsequence_dtw(r[50:90], r).cost
    other = subsequence_dtw(rng.integers(-4, 5, 40).astype(float), r).cost
    assert other > same + 0.5


@pytest.mark.parametrize("seed", range(6))
def test_fast_dtw_equals_loop_version(seed):
    rng = np.random.default_rng(seed)
    q = rng.normal(0, 2, int(rng.integers(3, 12)))
    r = rng.normal(0, 2, int(rng.integers(12, 40)))
    assert subsequence_dtw(q, r).cost == pytest.approx(subsequence_dtw_loops(q, r), abs=1e-9)


def test_path_is_monotone_and_consumes_each_query_step_once():
    rng = np.random.default_rng(3)
    r, q = rng.normal(size=60), rng.normal(size=10)
    path = subsequence_dtw(q, r, return_path=True).path
    assert [i for i, _ in path] == list(range(10))
    assert all(b[1] - a[1] in (0, 1, 2) for a, b in zip(path, path[1:]))


def test_tempo_scaling_helps_a_stretched_query():
    rng = np.random.default_rng(4)
    ref_p = np.cumsum(rng.integers(-2, 3, 160)).astype(float)
    base = ref_p[40:100]
    stretched = time_scale(base, 1.33)                      # query hummed 33% slower
    r_iv = intervals(ref_p)
    plain = subsequence_dtw(intervals(stretched), r_iv).cost
    rescaled = subsequence_dtw(intervals(time_scale(stretched, 0.75)), r_iv).cost
    assert rescaled < plain


def test_shift_dtw_equals_plain_dtw_for_one_shift():
    rng = np.random.default_rng(5)
    q, r = rng.normal(0, 2, 9), rng.normal(0, 2, 40)
    res = subsequence_dtw_shifts(q, r, [1.5])
    assert res.cost == pytest.approx(subsequence_dtw(q + 1.5, r).cost, abs=1e-9)


def test_transposition_search_recovers_the_key_offset():
    rng = np.random.default_rng(6)
    r = 60 + np.cumsum(rng.integers(-2, 3, 200)).astype(float)
    q = r[70:120] - 5.3                                    # same tune, 5.3 semitones lower
    res = best_transposition_dtw(q, r, center=float(np.median(r) - np.median(q)), span=8)
    assert abs(res.shift - 5.3) <= 0.5
    assert res.cost < 0.3
    assert 115 <= res.end <= 125


def test_shift_dtw_ranks_true_song_above_random_ones():
    rng = np.random.default_rng(7)
    songs = [60 + np.cumsum(rng.integers(-2, 3, 150)).astype(float) for _ in range(6)]
    q = songs[3][40:80] + 2.0
    costs = [best_transposition_dtw(q, s, float(np.median(s) - np.median(q)), 8).cost for s in songs]
    assert int(np.argmin(costs)) == 3 and sorted(costs)[1] > costs[3] + 0.5


def test_confidence_is_monotone_and_bounded():
    c = [cost_to_confidence(x, 0.9) for x in (0.0, 0.3, 0.9, 2.0)]
    assert c[0] == pytest.approx(100.0)
    assert c == sorted(c, reverse=True) and c[-1] > 0
