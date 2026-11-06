"""Every tunable number lives here, so nothing is hidden inside the algorithms.

Values marked [SYNTHETIC] were chosen by looking at the synthetic evaluation in
eval/run_eval.py. They have NOT been validated on real human humming and should be
re-tuned once a labelled set of real hums exists.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # ---- audio / framing -------------------------------------------------
    sr: int = 16000                  # working sample rate (Hz)
    hop: int = 160                   # 10 ms -> 100 pitch frames per second

    # ---- YIN pitch tracker (query side) ------------------------------------
    yin_window: int = 640            # integration window W (40 ms)
    fmin: float = 70.0               # lowest f0 searched (Hz)
    fmax: float = 1000.0             # highest f0 searched (Hz)
    yin_threshold: float = 0.15      # absolute threshold on the CMND function
    voicing_threshold: float = 0.35  # frame is unvoiced if aperiodicity >= this
    rms_gate_rel: float = 0.05       # unvoiced if frame RMS < this * (95th pct RMS)

    # ---- melody salience (reference side, polyphonic audio) ------------------
    sal_win: int = 2048              # analysis window (128 ms)
    sal_nfft: int = 8192             # zero-padded FFT size
    sal_hop: int = 320               # 20 ms -> 50 frames per second
    sal_fmin: float = 80.0
    sal_fmax: float = 800.0
    sal_bins_per_semitone: int = 4   # candidate pitch resolution (25 cents)
    sal_harmonics: int = 8           # harmonics summed per candidate
    sal_decay: float = 0.8           # weight of harmonic h is decay**(h-1)
    sal_jump_bins: int = 12          # max pitch jump between frames (bins)
    sal_jump_penalty: float = 0.02   # Viterbi penalty per bin jumped
    sal_voicing_rel: float = 0.25    # voiced if peak salience > this * (95th pct peak)

    # ---- contour cleaning ----------------------------------------------------
    median_sec: float = 0.05         # median filter length
    max_gap_sec: float = 0.08        # unvoiced gaps shorter than this are filled
    min_run_sec: float = 0.06        # voiced runs shorter than this are dropped
    match_fps: int = 10              # pitch steps per second used for matching
    fold_octave: bool = True         # fold semitone intervals into [-6, +6)
    interval_lag: int = 3            # intervals are p[k+lag]-p[k]  [SYNTHETIC: lags 2-6 all work]

    # ---- DTW ---------------------------------------------------------------
    dtw_clip: float = 3.0            # local cost is min(|a-b|, clip) semitones
    dtw_step_penalty: float = 0.4    # extra cost for a non-diagonal step
    scales: tuple = (0.75, 1.0, 1.33)  # query time-scale factors tried
    min_query_steps: int = 15        # fewer voiced steps than this = too short (1.5 s)

    # ---- two-stage matching -----------------------------------------------------
    # Stage 1: cheap key-independent interval DTW against every song -> shortlist.
    # Stage 2: accurate pitch-level DTW with transposition search on the shortlist only.
    rerank_k: int = 8                # shortlist size passed to stage 2
    shift_span: int = 8              # stage 2 tries +-this many semitones around the median offset
    shift_refine: float = 0.5        # then refines by +-this many semitones
    scale_prior: float = 0.2         # ranking penalty = scale_prior * |ln(time_scale)|  [SYNTHETIC]
    stage1_weight: float = 0.5       # ranking adds stage1_weight * stage-1 cost          [SYNTHETIC]

    # ---- decision -------------------------------------------------------------
    conf_tau: float = 0.9            # confidence = 100 * exp(-(cost / conf_tau)^2)
    max_cost: float = 0.6            # reject if best stage-2 cost is above this  [SYNTHETIC]
    min_margin: float = 0.1          # flag "ambiguous" if (2nd - 1st) score is below this [SYNTHETIC]
