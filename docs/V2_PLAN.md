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
1. **Done:** DSP core, matcher, SQLite store, API, ingest tools, synthetic evaluation, tests.
2. **Done:** real-hum evaluation harness: `scripts/record_hums.py` (label hums) and
   `eval/run_real_eval.py` (top-1/top-3/MRR, max_cost sweep, out-of-catalogue false accepts;
   exits with code 2 and never uses synthetic data when no hums exist). The V1 frontend design
   (`../melodymatch-frontend`) now runs on V2: `/api/chat` and all invented data removed, WAV
   recording, real numbers from two additive API fields (`details[]`, `analysis.pitch_contour`).
   `frontend/` is a minimal test UI.
3. **You provide:** catalogue audio (or run `scripts/ingest_youtube.py`) and ~50-200 *real*
   labelled hums recorded with `scripts/record_hums.py`.
4. **Then:** run `eval/run_real_eval.py` on real hums, re-tune values marked `[SYNTHETIC]` in `mm2/config.py`
   (tune on one set of hums, report on a different one).
5. **Then:** latency at 100/500/2000 songs; displayed score consistent with ranking; Docker;
   retire the V1 backend in `D:\Projects\MelodyMatch`.
6. **Later, only if real data demands:** vocal separation before melody extraction; learned embeddings.

## Acceptance criteria for calling V2 "working"
- Top-1/top-3 on *real* hums reported by `eval` (not synthetic) and quoted as measured.
- Latency on real 4-minute songs measured (synthetic songs are short; expect slower).
- Out-of-catalogue hums rejected at a chosen false-accept rate.

## Known limits (honest)
- All numbers in `eval/results` are from simulated hums. Real accuracy is **unmeasured**.
- The melody extractor does not separate vocals; busy mixes may extract the wrong line.
- Confidence is a display score from alignment cost, not a probability.
- Results are ranked by cost plus small priors, so the shown confidences are not always descending.
- `scripts/ingest_youtube.py` ran on 6 songs (data/catalog_youtube.csv); real hums against them are not tested yet.
- The web app has been tested in headless Edge with a fake test microphone only, not a real one.
