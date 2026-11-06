"""Optional coarse candidate filter: a small, local stand-in for the vector index.

Each song is cut into sliding windows of `win_notes` notes. A window becomes a vector:
  * 27-bin histogram of Parsons-contour trigrams (up / down / repeat over 3 steps), and
  * 13-bin histogram of folded semitone intervals (-6..+6).
Both are key- and tempo-independent. A query is scored against every window of every song
by cosine similarity; a song's score is its best window. This is exact brute-force search
in NumPy. For a very large catalogue the same vectors can go into Pinecone or FAISS; the
Matcher only needs `query(notes, k) -> song indices`.

At the catalogue size of the V1 project (~90 songs) running DTW against every song is
cheap, so this filter is OFF by default. Measure recall@k (eval/run_eval.py) before using it.
"""
import numpy as np


def _features(notes: np.ndarray) -> np.ndarray:
    d = np.diff(notes)
    sym = np.where(d > 0.5, 0, np.where(d < -0.5, 1, 2))
    tri = np.zeros(27)
    if len(sym) >= 3:
        idx = sym[:-2] * 9 + sym[1:-1] * 3 + sym[2:]
        tri = np.bincount(idx, minlength=27).astype(float)
    folded = np.mod(np.round(d) + 6, 12) - 6
    ivh = np.bincount((folded + 6).astype(int), minlength=13)[:13].astype(float)
    parts = [tri / (tri.sum() + 1e-9), ivh / (ivh.sum() + 1e-9)]
    v = np.concatenate(parts)
    return v / (np.linalg.norm(v) + 1e-9)


def _windows(notes: np.ndarray, win: int, hop: int):
    if len(notes) <= win:
        return [notes]
    return [notes[s: s + win] for s in range(0, len(notes) - win + 1, hop)]


class CoarseIndex:
    def __init__(self, win_notes: int = 20, hop_notes: int = 5):
        self.win, self.hop = win_notes, hop_notes
        self.matrix = np.zeros((0, 40))
        self.owner = np.zeros(0, dtype=int)
        self.n_songs = 0

    def build(self, note_seqs):
        rows, owner = [], []
        for si, notes in enumerate(note_seqs):
            for w in _windows(np.asarray(notes, float), self.win, self.hop):
                rows.append(_features(w))
                owner.append(si)
        self.matrix = np.vstack(rows) if rows else np.zeros((0, 40))
        self.owner = np.asarray(owner, dtype=int)
        self.n_songs = len(note_seqs)

    def query(self, notes: np.ndarray, k: int) -> np.ndarray:
        notes = np.asarray(notes, float)
        qv = np.mean([_features(w) for w in _windows(notes, self.win, self.hop)], axis=0)
        qv /= np.linalg.norm(qv) + 1e-9
        sims = self.matrix @ qv
        best = np.full(self.n_songs, -np.inf)
        np.maximum.at(best, self.owner, sims)
        return np.argsort(-best)[:k]
