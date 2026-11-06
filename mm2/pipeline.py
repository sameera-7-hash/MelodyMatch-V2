"""Glue: audio -> pitch sequence -> ranked matches."""
from dataclasses import dataclass, field
from typing import List, Optional

import numpy as np

from .config import Config
from .dsp.io import prepare
from .dsp.salience import melody_f0
from .dsp.yin import yin_f0
from .match.coarse import CoarseIndex
from .match.dtw import best_transposition_dtw, cost_to_confidence, subsequence_dtw
from .melody.contour import build_pitch_sequence, intervals, segment_notes, time_scale
from .store import SongStore


# ---------------------------------------------------------------- analysis
@dataclass
class QueryAnalysis:
    pitch: np.ndarray
    duration_s: float
    voiced_ratio: float
    pitch_min: Optional[float]      # MIDI, 5th percentile of the voiced pitch sequence
    pitch_max: Optional[float]      # MIDI, 95th percentile


def analyse_query(audio: np.ndarray, cfg: Optional[Config] = None) -> QueryAnalysis:
    """Hum/sing -> pitch sequence with YIN (single voice, so YIN is appropriate)."""
    cfg = cfg or Config()
    x = prepare(audio)
    if x.size < cfg.yin_window * 2:
        return QueryAnalysis(np.array([], dtype=np.float32), x.size / cfg.sr, 0.0, None, None)
    f0, voiced, _, _ = yin_f0(x, cfg)
    pitch = build_pitch_sequence(f0, voiced, cfg.sr / cfg.hop, cfg)
    lo = float(np.percentile(pitch, 5)) if pitch.size else None
    hi = float(np.percentile(pitch, 95)) if pitch.size else None
    return QueryAnalysis(pitch, x.size / cfg.sr, float(voiced.mean()), lo, hi)


def analyse_reference(audio: np.ndarray, cfg: Optional[Config] = None, method: str = "salience") -> np.ndarray:
    """Reference recording -> pitch sequence. 'salience' for full mixes, 'yin' for a solo voice."""
    cfg = cfg or Config()
    x = prepare(audio)
    if method == "yin":
        f0, voiced, _, _ = yin_f0(x, cfg)
        fps = cfg.sr / cfg.hop
    elif method == "salience":
        f0, voiced, fps = melody_f0(x, cfg)
    else:
        raise ValueError("method must be 'salience' or 'yin'")
    return build_pitch_sequence(f0, voiced, fps, cfg)


# ---------------------------------------------------------------- matching
@dataclass
class Hit:
    id: str
    title: str
    artist: str
    youtube_url: str
    cost: float               # stage-2 cost, mean semitone error per query step
    confidence: float         # display score derived from cost, not a probability
    scale: float              # query time-scale that matched best
    shift: float              # semitones the hum had to be moved to match the recording
    score: float = 0.0        # ranking score (cost + tempo prior + stage-1 term); lower is better
    end_step: int = -1        # last aligned step in the song's voiced-melody timeline


@dataclass
class MatchOutcome:
    """accepted:  best stage-2 cost is low enough that the candidates are worth showing.
    ambiguous: accepted, but the 1st and 2nd candidates score too close to call a single winner.
    """
    hits: List[Hit] = field(default_factory=list)
    accepted: bool = False
    ambiguous: bool = False
    reason: str = "ok"
    margin: float = 0.0
    stage1_ids: List[str] = field(default_factory=list)   # all songs, in stage-1 order


class Matcher:
    """Two-stage matcher.

    Stage 1  interval DTW (key-independent, cheap) against every song -> shortlist of rerank_k.
    Stage 2  pitch-level DTW with a transposition search on the shortlist -> final ranking.
    Stage 1 alone is not accurate enough to rank (see eval results); it exists to make
    stage 2, which is about 20x more expensive per song, affordable.
    """

    def __init__(self, store: SongStore, cfg: Optional[Config] = None, use_coarse: bool = False,
                 coarse_k: int = 30):
        self.store = store
        self.cfg = cfg or Config()
        self.use_coarse = use_coarse
        self.coarse_k = coarse_k
        self.coarse = CoarseIndex()
        self._songs: list = []
        self._ref_pitch: list = []
        self._ref_iv: list = []
        self._n = -1

    def refresh(self, force: bool = False):
        n = self.store.count()
        if not force and n == self._n:
            return
        self._songs = self.store.all_songs()
        self._ref_pitch = [s["pitch"].astype(np.float64) for s in self._songs]
        self._ref_iv = [intervals(p, self.cfg.fold_octave, self.cfg.interval_lag)
                        for p in self._ref_pitch]
        if self.use_coarse:
            self.coarse.build([segment_notes(p) for p in self._ref_pitch])
        self._n = n

    def _candidates(self, pitch: np.ndarray) -> np.ndarray:
        if self.use_coarse:
            return self.coarse.query(segment_notes(pitch), self.coarse_k)
        return np.arange(len(self._songs))

    def match(self, pitch: np.ndarray, top_n: int = 5) -> MatchOutcome:
        cfg = self.cfg
        self.refresh()
        if not self._songs:
            return MatchOutcome(reason="empty_catalog")
        if len(pitch) < cfg.min_query_steps:
            return MatchOutcome(reason="too_short")

        pitch = np.asarray(pitch, dtype=np.float64)
        scaled_p = {s: time_scale(pitch, s) for s in cfg.scales}
        scaled_iv = {s: intervals(p, cfg.fold_octave, cfg.interval_lag) for s, p in scaled_p.items()}

        # ---- stage 1: interval DTW against every candidate song
        stage1 = []
        for si in self._candidates(pitch):
            c = min(subsequence_dtw(iq, self._ref_iv[si], cfg.dtw_clip, cfg.dtw_step_penalty).cost
                    for iq in scaled_iv.values())
            stage1.append((c, int(si)))
        stage1.sort()
        shortlist = [si for _, si in stage1[: cfg.rerank_k]]

        # ---- stage 2: pitch-level DTW with transposition search on the shortlist.
        # Ranking score = stage-2 cost + tempo prior + weight * stage-1 cost:
        #   * tempo prior: humans rarely hum at an extreme speed, so a time-scale far from 1
        #     must earn its place with a clearly lower cost;
        #   * stage-1 term: two different views of the melody must agree.
        # Both were added after a short hum was mis-ranked by an extreme scale + edge shift.
        stage1_cost = {si: c for c, si in stage1}
        scored = []
        for si in shortlist:
            ref = self._ref_pitch[si]
            best = None
            for s, qs in scaled_p.items():
                center = float(np.median(ref) - np.median(qs))
                res = best_transposition_dtw(qs, ref, center, cfg.shift_span, cfg.dtw_clip,
                                             cfg.dtw_step_penalty, cfg.shift_refine)
                penalised = res.cost + cfg.scale_prior * abs(np.log(s))
                if best is None or penalised < best[0]:
                    best = (penalised, s, res)
            score = best[0] + cfg.stage1_weight * stage1_cost[si]
            scored.append((score, si, best[1], best[2]))
        scored.sort(key=lambda t: t[0])

        hits = []
        for score, si, s, res in scored[:top_n]:
            song = self._songs[si]
            hits.append(Hit(song["id"], song["title"], song["artist"], song["youtube_url"],
                            float(res.cost), cost_to_confidence(res.cost, cfg.conf_tau), float(s),
                            res.shift, float(score), res.end))
        ids1 = [self._songs[si]["id"] for _, si in stage1]
        second = hits[1].score if len(hits) > 1 else float("inf")
        margin = second - hits[0].score
        if hits[0].cost > cfg.max_cost:
            return MatchOutcome(hits, False, False, "cost_above_max", margin, ids1)
        if margin < cfg.min_margin:
            return MatchOutcome(hits, True, True, "ambiguous", margin, ids1)
        return MatchOutcome(hits, True, False, "ok", margin, ids1)
