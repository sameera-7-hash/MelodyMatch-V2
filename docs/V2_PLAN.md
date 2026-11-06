# MelodyMatch V2 - plan

## What V2 is
V1 matched hums by sending audio through ready-made libraries (librosa features -> a 288-dim
vector -> Pinecone similarity search). That is a black box, and it was never measured on real hums.

V2 replaces the black box with explicit, testable mathematics:

| Step | V1 | V2 (this folder) |
|---|---|---|
| Frame + window | librosa | `dsp/windows.py` (Hann/Hamming) |
| Spectrum | librosa | `dsp/fft.py` (own radix-2 FFT, checked against numpy) |
| Hum pitch | feature vector | `dsp/yin.py` (YIN: difference function, CMND, threshold, parabolic interpolation) |
| Song melody | feature vector | `dsp/salience.py` (harmonic summation + Viterbi path) |
| Pitch -> notes | - | `melody/contour.py` (Hz->MIDI, median filter, voicing clean-up, intervals) |
| Matching | Pinecone cosine | `match/dtw.py` (subsequence DTW, transposition + tempo search) |
| Storage | Pinecone | SQLite, metadata + pitch contour only (no audio kept) |
| API | FastAPI | FastAPI, same `/api/match-melody` response shape |

Why this fits humming: a hum has the right *tune* but the wrong key, tempo and timbre. So we
compare melody *shape* (pitch over time), allowing shift in pitch and stretch in time. Shazam-style
fingerprinting needs the original recording and fails on hums.

## Phases
1. **Done here:** DSP core, matcher, SQLite store, API, ingest tools, synthetic evaluation, tests.
2. **You provide:** catalogue audio (or run `scripts/ingest_youtube.py`, untested) and ~50-200 *real* labelled hums.
3. **Then:** run `eval` on real hums, re-tune values marked `[SYNTHETIC]` in `mm2/config.py`.
4. **Then:** point the React client at V2 (contract unchanged), remove V1 leftovers.
5. **Later, only if real data demands:** vocal separation before melody extraction; learned embeddings.

## Acceptance criteria for calling V2 "working"
- Top-1/top-3 on *real* hums reported by `eval` (not synthetic) and quoted as measured.
- Latency on real 4-minute songs measured (synthetic songs are short; expect slower).
- Out-of-catalogue hums rejected at a chosen false-accept rate.

## Known limits (honest)
- All numbers in `eval/results` are from simulated hums. Real accuracy is **unmeasured**.
- The melody extractor does not separate vocals; busy mixes may extract the wrong line.
- Confidence is a display score from alignment cost, not a probability.
- Results are ranked by cost plus small priors, so the shown confidences are not always descending.
- `scripts/ingest_youtube.py` has not been run.
