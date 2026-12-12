# 🎵 MelodyMatch V2

**Hum a tune, find the song.** You hum or sing a few seconds of a melody, in any key and at
any speed, and MelodyMatch tells you which song in its catalogue it is.

V2 does this with **explicit, readable signal processing** (pitch tracking, harmonic analysis
and dynamic time warping, written out in NumPy/SciPy) instead of an opaque machine-learning
model. Every step can be read in the code, has a formula below, and has tests.

> **Honesty note.** Every number in this README was produced by a command run on this project.
> So far, accuracy has only been measured on **simulated** hums. Accuracy on **real human
> humming has not been measured yet** (see [What is measured and what is not](#10-what-is-measured-and-what-is-not)).

---

## Highlights

- **Pitch detection written from scratch (YIN), with contour cleanup.** Frames that are
  silent or breathy are dropped: a frame counts only if it is periodic enough (YIN
  aperiodicity) and loud enough (RMS gate). Short gaps are filled, short blips are removed,
  and pitch intervals are folded into one octave, so an octave jump costs almost nothing.
  [mm2/dsp/yin.py](mm2/dsp/yin.py), [mm2/melody/contour.py](mm2/melody/contour.py) ·
  [§6.3](#63-your-hum--pitch-the-yin-algorithm), [§6.5](#65-pitch--a-clean-note-line)
- **Matching that ignores key and tempo (relative pitch + subsequence DTW).** The melody is
  stored as pitch *changes* instead of absolute notes, and subsequence DTW lets a short hum
  line up with **any part** of a song. You can hum in any key, at any speed, and from any
  section. [mm2/match/dtw.py](mm2/match/dtw.py) ·
  [§6.6](#66-comparing-two-note-lines-dynamic-time-warping-dtw),
  [§6.7](#67-handling-a-different-key-and-a-different-speed)

---

## Contents
1. [What it does, in plain words](#1-what-it-does-in-plain-words)
2. [Core concepts](#2-core-concepts)
3. [Quick start](#3-quick-start)
4. [Tech stack](#4-tech-stack)
5. [The big picture](#5-the-big-picture-how-the-pieces-connect)
6. [How matching works, step by step (with the maths)](#6-how-matching-works-step-by-step)
7. [The web app](#7-the-web-app)
8. [The API](#8-the-api)
9. [Evaluation tools](#9-evaluation-tools)
10. [What is measured and what is not](#10-what-is-measured-and-what-is-not)
11. [Progress so far](#11-progress-so-far)
12. [Project layout](#12-project-layout)
13. [Settings you can tune](#13-settings-you-can-tune)
14. [Known limits and next steps](#14-known-limits-and-next-steps)

---

## 1. What it does, in plain words

When you hum a song, you almost never hit the same notes as the singer. You might be
higher or lower, faster or slower, and your voice sounds nothing like the record. What you
*do* keep is the **shape** of the tune: up two steps, down one, hold, up again…

MelodyMatch therefore ignores the sound itself and compares **shapes**:

1. It listens to your hum and writes down **which note you are on, ten times per second**.
2. It has already done the same for every song in its catalogue (only this note line is
   stored, never the audio).
3. It slides your note line along each song's note line, allowing it to be **shifted up or
   down** (a different key) and **stretched or squeezed** (a different speed), and measures how
   far apart they are.
4. The song with the smallest difference wins. If even the best one is too different, it
   says **"no confident match"** instead of guessing.

This is also why the "Shazam" approach does not work here. Shazam matches the exact
recording; a hum is a completely different recording of the same tune.

---

## 2. Core concepts

The ideas you need to follow the rest of this README and the code, in the order the system uses
them. Each row says what the idea is, why MelodyMatch needs it, and where to find it.

### Sound and pitch

| Concept | In plain words | Why it matters here | Where |
|---|---|---|---|
| **Digital audio, sample rate** | Sound stored as a list of numbers (*samples*), each one the air pressure at one instant. The sample rate is how many per second. | Every input is converted to **16,000 samples/s, mono**, so all later steps see the same format. | [mm2/dsp/io.py](mm2/dsp/io.py) |
| **WAV / PCM** | The simplest audio file: raw samples (here 16-bit integers) with a small header. MP3, M4A and WebM are compressed and need a decoder. | WAV is read directly; anything else needs ffmpeg. The web app records WAV in the browser for that reason. | [mm2/dsp/io.py](mm2/dsp/io.py), [web/src/lib/wavRecorder.js](web/src/lib/wavRecorder.js) |
| **Frequency, pitch, f0** | A note is a wave that repeats. How many times per second it repeats is its frequency in hertz (Hz); we hear it as pitch. The lowest repeating rate is the *fundamental frequency* (f0). | f0 is what we track to know which note you are humming. | §6.3 |
| **Harmonics** | A real note also contains weaker copies at 2×, 3×, 4×… its f0. | In a full song many instruments overlap; adding up a note's harmonics is how the melody is found inside the mix. | §6.4 |
| **Semitones, octaves, MIDI numbers** | Pitch is heard on a log scale: doubling the frequency is one **octave** (12 **semitones**). MIDI numbers count semitones (69 = A4 = 440 Hz). | All melodies are stored in semitones, so "4 semitones higher" is just **+4**, whatever the note. | §6.5, [mm2/melody/contour.py](mm2/melody/contour.py) |

### Signal processing

| Concept | In plain words | Why it matters here | Where |
|---|---|---|---|
| **Frames, hop, window** | Audio is cut into short overlapping slices (*frames*), one every *hop*. Each slice is faded in and out (*window*) so its cut edges do not add fake frequencies. | Pitch changes over time, so it is measured frame by frame: one hum frame every 10 ms. | §6.2, [mm2/dsp/windows.py](mm2/dsp/windows.py) |
| **Fourier transform / FFT** | Rewrites a frame as a sum of sine waves and reports how strong each frequency is (the *spectrum*). The FFT is the fast way to compute it. | Used for harmonic salience (songs) and to speed up YIN. A from-scratch FFT is included for learning and tested against NumPy; the web app has the same FFT in JavaScript for its Melody lab. | §6.2, [mm2/dsp/fft.py](mm2/dsp/fft.py), [web/src/lib/dsp.js](web/src/lib/dsp.js) |
| **Spectrum, spectrogram (STFT)** | A *spectrum* shows how strong each frequency is in one moment; a *spectrogram* stacks spectra over time (the *short-time Fourier transform*), so time runs left to right, frequency bottom to top, and loudness is colour. A hummed note shows as a stack of horizontal lines: its f0 and its harmonics. | The Melody lab draws both from your own recording, so you can see the harmonics that salience relies on. | §7, [web/src/components/LabView.jsx](web/src/components/LabView.jsx) |
| **Autocorrelation and YIN** | Compare a sound with a delayed copy of itself; the delay where they match best is one period of the note. YIN is a refined, more reliable version of this. | Turns your hum into a pitch per frame. | §6.3, [mm2/dsp/yin.py](mm2/dsp/yin.py) |
| **Voiced / unvoiced, RMS** | A frame is *voiced* if it has a clear pitch; breath, silence and noise are *unvoiced*. RMS is the frame's average loudness. | Only voiced frames become notes, so pauses and breaths do not count as melody. | §6.3 |
| **Melody extraction (salience)** | For every candidate note, add up the energy at its harmonics; the best-supported note is probably the melody. | YIN expects one voice; a song mixes many. This is how a song's tune is read. | §6.4, [mm2/dsp/salience.py](mm2/dsp/salience.py) |
| **Dynamic programming, Viterbi** | Solve a big "best path" problem by building it from small steps, remembering only the best way to reach each point. Viterbi picks the best path through per-frame guesses while penalising big jumps. | Keeps a song's melody line smooth instead of hopping between instruments. DTW below uses the same idea. | §6.4 |
| **Median filter** | Replace each value by the middle value of its neighbours. Removes single-frame spikes without blurring real note changes. | Cleans the pitch line before matching. | §6.5 |

### Melody matching

| Concept | In plain words | Why it matters here | Where |
|---|---|---|---|
| **Query by humming** | Find a song from a sung or hummed tune, not from the recording itself. | The problem this project solves. Unlike audio fingerprinting (Shazam), the hum shares only the *tune* with the song. | §1 |
| **Note line (pitch contour)** | The melody written as one pitch value (in semitones) every 0.1 s, with silences removed. | The only thing stored per song, and the only thing compared. | §6.5 |
| **Transposition invariance** | You may hum in a different key. Comparing **intervals** (how much the pitch changes) instead of absolute notes ignores the key; *octave folding* also forgives octave slips. | Stage 1 uses intervals; stage 2 tries every key shift instead. | §6.7 |
| **Tempo invariance** | You may hum faster or slower. The hum is tried at 0.75×, 1× and 1.33× speed. | Handles overall speed; DTW handles local speed changes. | §6.7 |
| **Dynamic time warping (DTW)** | Lines up two sequences that move at different speeds by letting one stretch or skip, and reports the total mismatch. | Measures how close your hum is to a song in **semitones per step**: the *cost*. | §6.6, [mm2/match/dtw.py](mm2/match/dtw.py) |
| **Subsequence DTW** | DTW where the short sequence may start and end anywhere inside the long one. | You can hum any part of a song, not just its opening. | §6.6 |
| **Two-stage retrieval (shortlist + rerank)** | A cheap test on every song keeps a short list; an expensive, more exact test runs only on that list. | Keeps queries fast as the catalogue grows. | §6.8, [mm2/pipeline.py](mm2/pipeline.py) |
| **Rejection (open-set matching)** | The hummed song may not be in the catalogue at all. If even the best match is too far (cost above `max_cost`), answer "no confident match" instead of guessing. If the top two are too close, say "ambiguous". | Prevents confident wrong answers. The closest songs are still listed separately as low-confidence `candidates`. | §6.9, §8 |
| **Score vs probability** | The 0–100 match score is the cost on a friendlier scale. It ranks songs; it is **not** a probability that the song is right. | Read the shown numbers with that in mind. | §6.10 |

### Measuring quality

| Concept | In plain words | Where |
|---|---|---|
| **Top-1 / Top-3 accuracy** | How often the right song is ranked first / in the first three. | §10 |
| **MRR (mean reciprocal rank)** | Average of 1 ÷ (rank of the right song): 1.0 if always first, 0.5 if always second. | §10 |
| **False accept** | A wrong song (or a hum of a song not in the catalogue) passes the rejection test and is shown as a match. | §10 |
| **Threshold trade-off** | A stricter `max_cost` rejects more wrong answers but also more right ones. There is no setting that wins both. | §10 |
| **Synthetic vs real evaluation** | Simulated hums are cheap and have exact answers but are cleaner than real voices. Only real hums tell you real accuracy. | §9, §10 |
| **95 % confidence interval** | The range the true accuracy probably lies in, given how few test hums there are. | §9 |

### The running system

| Concept | In plain words | Where |
|---|---|---|
| **REST API, JSON** | The backend answers web requests at fixed addresses (`/api/...`) with JSON data. | §8, [mm2/api.py](mm2/api.py) |
| **FastAPI, Uvicorn (ASGI)** | FastAPI defines the API in Python; Uvicorn is the server process that runs it. `/docs` is generated automatically. | §8 |
| **Multipart upload** | The standard way a browser sends a file in a form; the hum travels in the field `file`. | §8 |
| **CORS** | Browsers block a page on one address (port 5173) from calling another (port 8000) unless the server allows it. The backend lists the allowed addresses. | §8, `MM2_CORS_ORIGINS` |
| **SQLite, BLOB** | A database in a single file; each song's note line is stored as a block of raw bytes (32-bit floats). | [mm2/store.py](mm2/store.py) |
| **Environment variables** | Settings passed to a program from the shell: `MM2_DB` (which database), `MM2_CORS_ORIGINS`, `VITE_API_URL` (where the web app finds the API). | [README-COMMANDS.md](README-COMMANDS.md) |
| **Web Audio API** | The browser's built-in audio toolkit: microphone access, live waveform and level. | [web/src/](web/src/) |
| **Vite dev server** | Serves the React web app during development and reloads it on every edit; `npm run build` makes the production files. | §7 |

**Further reading**
- A. de Cheveigné and H. Kawahara, *YIN, a fundamental frequency estimator for speech and music*,
  JASA 111(4), 2002. The pitch tracker.
- M. Müller, *Fundamentals of Music Processing*, Springer, 2015 (2nd ed. 2021). Fourier analysis,
  DTW and music retrieval.
- A. Ghias, J. Logan, D. Chamberlin and B. C. Smith, *Query by humming: musical information
  retrieval in an audio database*, ACM Multimedia, 1995. The original query-by-humming idea.

---

## 3. Quick start

Two terminals: one for the Python backend, one for the web app. Full copy-paste commands for
Windows PowerShell (and bash) are in **[README-COMMANDS.md](README-COMMANDS.md)**.

```powershell
# once
git clone https://github.com/sameera-7-hash/MelodyMatch-V2.git
cd MelodyMatch-V2
pip install -r requirements.txt
cd web; npm install; cd ..

# Terminal 1: backend with a small demo catalogue (20 synthetic songs)
python -m scripts.demo_synthetic
$env:MM2_DB = "data/demo.db"
python -m uvicorn mm2.api:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: web app (the V1 design, now running on the V2 engine)
cd web; npm run dev     # open http://localhost:5173
```

In the web app, upload `data/demo/hum_00.wav` (the right answers are in `data/demo/answers.json`)
or record your own hum. To use the 10 real songs already in `data/melody.db`, start the server
without `MM2_DB` (that database is the default). To add your own songs, see *Start the server with
YOUR songs* in [README-COMMANDS.md](README-COMMANDS.md).

Run the tests: `python -m pytest -q` (69 tests).

---

## 4. Tech stack

Versions are the ones installed and tested on the development machine.

| Layer | Technology | Version | What it is used for |
|---|---|---|---|
| Language | Python | 3.13.9 | Everything on the backend |
| Signal processing | NumPy | 2.3.5 | FFTs, YIN, salience, DTW, all vectorised maths |
| | SciPy | 1.16.3 | Reading WAV files, resampling (`resample_poly`) |
| Web API | FastAPI | 0.141.1 | `/api/match-melody`, `/api/health`, `/api/catalog` and auto-generated docs at `/docs` |
| | Uvicorn | 0.52.1 | ASGI server that runs FastAPI |
| | python-multipart | 0.0.32 | Receiving uploaded audio files |
| Storage | SQLite (Python standard library) | - | Song metadata and pitch lines, a few KB per song, no audio |
| Audio decoding (optional) | ffmpeg | any recent build | Only for non-WAV uploads (MP3, M4A, OGG, WebM) |
| Microphone CLI (optional) | sounddevice | 0.5.5 | `scripts/record_hums.py --record` only |
| Song download (optional) | yt-dlp + yt-dlp-ejs, Node.js | 2026.12.6, 0.9.0, 24.18.0 | `scripts/ingest_youtube.py`: downloads a song, keeps only its pitch line, deletes the audio |
| Web app (`web/`, the V1 design) | React | 19.2.8 | User interface |
| | Vite | 8.3.6 | Dev server (port 5173) and production build |
| | Hand-written CSS | - | All styling (`src/App.css`): DM Sans + DM Mono, warm light/dark themes. Tailwind 4.3.3 is still installed and imported but no utility classes are used |
| | lucide-react | 1.32.0 | Icons |
| | Web Audio API (browser) | - | Microphone capture encoded to WAV in the browser; live waveform and pitch readout; decoding the take for the Melody lab |
| | Canvas 2D + hand-written FFT | - | Melody lab: waveform, spectrum, spectrogram and pitch line of your own audio (`src/lib/dsp.js`, `src/components/LabView.jsx`) |
| Minimal test UI (`frontend/`) | React / Vite | 18.3.1 / 6.4.5 | Small plain-CSS page used to test the API (port 5174) |
| Testing | pytest | 8.4.2 | 69 backend tests |
| | httpx | 0.28.1 | FastAPI test client |

**What V2 deliberately does *not* use:** no librosa, no neural networks, no vector database.
V1 sent audio through librosa into a 288-number feature vector and searched it in Pinecone;
V2 replaces that with the explicit steps below so that every decision can be inspected.

---

## 5. The big picture: how the pieces connect

There are two flows. **Adding songs** happens once per song, offline. **Matching a hum**
happens every time a user asks.

```mermaid
flowchart TB
    subgraph ADD["① Adding songs to the catalogue (once per song)"]
        direction LR
        A1["🎼 Song audio<br/>(WAV / MP3 file)"] --> A2["Find the melody<br/>inside the full mix<br/><i>harmonic salience + Viterbi</i>"]
        A2 --> A3["Clean it up<br/>→ note line, 10 steps/s"]
        A3 --> A4[("🗄 SQLite<br/>title, artist, link,<br/>note line only")]
    end

    subgraph MATCH["② Matching a hum (every request)"]
        direction LR
        B1["🎙 Your hum<br/>(browser mic or file)"] --> B2["Track your pitch<br/><i>YIN</i>"]
        B2 --> B3["Clean it up<br/>→ note line, 10 steps/s"]
        B3 --> B4["Stage 1: quick shape check<br/>against EVERY song"]
        B4 --> B5["Stage 2: careful check<br/>on the best 8"]
        B5 --> B6{"Good enough?"}
        B6 -- "yes, clear winner" --> R1["✅ success"]
        B6 -- "yes, but top 2 too close" --> R2["⚠️ ambiguous"]
        B6 -- "no" --> R3["❌ no_match"]
    end

    A4 -. "note lines loaded into memory" .-> B4
```

And this is how a request travels through the running system:

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant B as Web app (React, port 5173)
    participant API as FastAPI (port 8000)
    participant P as DSP pipeline (mm2/)
    participant DB as SQLite

    U->>B: Record a hum or choose a file
    B->>B: Encode microphone audio as 16-bit WAV
    B->>API: POST /api/match-melody (multipart "file"), allowed by CORS
    API->>P: decode audio (WAV natively, others via ffmpeg) → 16 kHz mono
    P->>P: YIN pitch track → note line
    P->>DB: load every song's note line (cached until the song count changes)
    P->>P: Stage 1 (all songs) → Stage 2 (top 8) → decision
    P-->>API: ranked hits + status
    API-->>B: JSON: status, results[], details[], candidates[], ai_insights, analysis (with pitch line)
    B-->>U: Ranked songs, "why this match", your pitch line and numbers
```

---

## 6. How matching works, step by step

Each step has a **plain-words** explanation, then **the maths** exactly as the code computes
it. Default values come from [mm2/config.py](mm2/config.py); a shorter maths summary is in
[docs/MATH.md](docs/MATH.md).

### 6.1 Getting the audio ready
*Plain words:* every input is converted to the same format: one channel, 16,000 samples per
second, centred on zero and scaled so the loudest point is 1.

*Code:* [mm2/dsp/io.py](mm2/dsp/io.py). WAV is read with SciPy; anything else goes through
ffmpeg. Resampling uses polyphase filtering with ratio `16000/gcd(sr,16000) : sr/gcd(sr,16000)`.
Normalisation: $x \leftarrow (x - \bar{x}) / \max|x - \bar{x}|$.

### 6.2 Cutting sound into short frames
*Plain words:* pitch changes over time, so the audio is cut into short overlapping slices, and
each slice is faded in and out so its edges do not create fake frequencies.

*The maths:* Hann window (periodic form) [mm2/dsp/windows.py](mm2/dsp/windows.py)

$$w[k] = 0.5 - 0.5\cos\left(\frac{2\pi k}{N}\right),\quad k = 0,\dots,N-1$$

The spectrum of a frame is the discrete Fourier transform

$$X[k] = \sum_{n=0}^{N-1} x[n]\, e^{-2\pi i k n / N}$$

A from-scratch radix-2 Cooley–Tukey FFT is in [mm2/dsp/fft.py](mm2/dsp/fft.py) and is tested
against NumPy's FFT. The hot paths call `numpy.fft`, which computes the same transform faster.
The web app's Melody lab uses the same algorithm, written in JavaScript
([web/src/lib/dsp.js](web/src/lib/dsp.js)), to draw your recording's spectrum and spectrogram.

### 6.3 Your hum → pitch: the YIN algorithm
*Plain words:* a hummed note is a wave that repeats. YIN slides the sound against a delayed
copy of itself and finds the smallest delay at which the two line up. That delay is one
period of the note, and $\text{frequency} = 1/\text{period}$. If nothing lines up well, the frame is
marked "unvoiced" (breath, silence, noise).

*The maths:* [mm2/dsp/yin.py](mm2/dsp/yin.py) (de Cheveigné & Kawahara, 2002). Window
$W = 640$ samples (40 ms), one frame every 10 ms, pitch searched between 70 and 1000 Hz.

1. **Difference function** (computed with FFT cross-correlation):
   $$d(\tau) = \sum_{j=0}^{W-1} \bigl(x[j] - x[j+\tau]\bigr)^2$$
2. **Cumulative-mean normalisation**, so small delays are not unfairly favoured:
   $$d'(\tau) = \frac{d(\tau)}{\frac{1}{\tau}\sum_{k=1}^{\tau} d(k)},\qquad d'(0) = 1$$
3. **Pick** the first $\tau$ where $d'(\tau) < 0.15$, then walk down to the bottom of that dip
   (if no value is below 0.15, take the global minimum).
4. **Refine** between samples with a parabola through the three points around the dip
   ($s_0, s_1, s_2$):
   $$\delta = \frac{1}{2}\cdot\frac{s_0 - s_2}{s_0 - 2s_1 + s_2},\qquad f_0 = \frac{16000}{\tau + \delta}$$
5. **Voiced or not:** a frame counts as a note only if $d'(\tau) < 0.35$ (clearly periodic)
   **and** its loudness (RMS) is above 5% of the recording's 95th-percentile loudness.

### 6.4 A full song → melody: harmonic salience + Viterbi
*Plain words:* YIN expects **one** voice, but a song has a singer, guitar, drums and bass all at
once. A real note does not produce one frequency. It also produces echoes at 2×, 3×, 4×… that
frequency (harmonics). So for every possible note, we add up the energy found at all of
its harmonics. The note with the most support is probably the melody. A "path-finder"
(Viterbi) then picks a smooth line through those guesses, so the melody does not jump around
wildly from frame to frame.

*The maths:* [mm2/dsp/salience.py](mm2/dsp/salience.py). Frames of 2048 samples (128 ms),
zero-padded FFT of 8192, one frame every 20 ms. Candidate pitches from 80 to 800 Hz on a grid
of 4 steps per semitone (25 cents).

**Salience** of candidate frequency $f$ (magnitude compressed by a power 0.6, harmonic
magnitudes linearly interpolated between FFT bins):

$$S(f) = \sum_{h=1}^{8} 0.8^{\,h-1}\,\bigl|X(h f)\bigr|^{0.6}$$

Each frame's salience is divided by its own maximum. **Viterbi** then finds the path $b_1,\dots,b_T$
(candidate bin per frame) that maximises

$$\sum_{t} S_t(b_t) \;-\; 0.02\sum_{t}\lvert b_t - b_{t-1}\rvert,\qquad \lvert b_t - b_{t-1}\rvert \le 12 \text{ bins (3 semitones)}$$

A frame is voiced if its peak salience is above 25% of the song's 95th-percentile peak and its
RMS is above 5% of the 95th-percentile RMS.

> **Limit:** this picks the *most prominent* pitched line. That is the melody only when the
> melody is the loudest harmonic part of the mix. There is no vocal separation yet.

### 6.5 Pitch → a clean note line
*Plain words:* frequencies are converted to the musical note scale, small wobbles are smoothed
out, tiny gaps are filled, tiny blips are dropped, and everything is resampled to **10 values
per second**. Silent parts are removed so only the tune remains.

*The maths:* [mm2/melody/contour.py](mm2/melody/contour.py)

- **Hz → semitones** (MIDI scale; 69 = A4 = 440 Hz; +1 = one semitone; +12 = one octave):
  $$m = 69 + 12\log_2\!\left(\frac{f}{440}\right)$$
- **Median filter** over 50 ms (ignores unvoiced frames).
- **Voicing clean-up:** unvoiced gaps ≤ 80 ms are filled; voiced runs < 60 ms are dropped.
- **Pooling to 10 steps per second:** a 0.1 s step is voiced if at least half of its frames
  are; its value is the median pitch of those frames. Unvoiced steps are discarded.

The result is the **note line**, e.g. `[62.1, 62.0, 64.1, 64.0, 65.9, …]`. For a song this is
the only thing stored in SQLite (as 32-bit floats).

### 6.6 Comparing two note lines: Dynamic Time Warping (DTW)
*Plain words:* imagine laying your hum's note line on top of a song's note line, then letting
your line slide to any starting point in the song, and letting it locally stretch (you held a
note longer) or skip (you rushed). DTW finds the best way to lay it down and reports the
**average distance in semitones** per step. 0 means a perfect fit.

*The maths:* **subsequence DTW** [mm2/match/dtw.py](mm2/match/dtw.py). Query $q$ (your hum,
length $n$) against reference $r$ (the song):

$$c(i,j) = \min\bigl(|q_i - r_j|,\ 3\bigr)\qquad\text{(one bad note can cost at most 3)}$$

$$D[0,j] = c(0,j)\qquad\text{(the hum may start anywhere in the song)}$$

$$D[i,j] = c(i,j) + \min\begin{cases} D[i-1,\,j-1] & \text{both move on}\\ D[i-1,\,j-2] + 0.4 & \text{hum was faster}\\ D[i-1,\,j] + 0.4 & \text{hum was slower} \end{cases}$$

$$\text{cost} = \frac{1}{n}\min_j D[n-1,\,j]\qquad\text{(the hum may end anywhere)}$$

Each row depends only on the row before, so every row is computed in one vectorised NumPy
operation. A slow, obviously-correct loop version exists only to test the fast one.

### 6.7 Handling a different key and a different speed
**Different key: two tricks.**

- *Intervals (stage 1):* instead of absolute notes, compare **how much the pitch changes**
  over 3 steps (0.3 s). Singing everything 4 semitones higher does not change these differences
  at all. Differences are also **folded into one octave** so an octave slip costs little:
  $$\Delta_k = m_{k+3} - m_k,\qquad \Delta_k \leftarrow \bigl((\Delta_k + 6) \bmod 12\bigr) - 6 \;\in [-6, 6)$$
- *Transposition search (stage 2):* compare absolute notes, but first try shifting the hum by
  every whole semitone in $t_0 - 8,\dots,t_0 + 8$, where
  $t_0 = \operatorname{median}(r) - \operatorname{median}(q)$. Then refine by $\pm 0.5$ semitone
  around the best one. The local cost becomes $\min(|q_i + t - r_j|, 3)$. All shifts are
  computed together as one array.

**Different speed:** the hum is resampled to **0.75×, 1×, and 1.33×** its length (linear
interpolation), and each version is tried. DTW handles the remaining small speed changes.

### 6.8 Two-stage matching and the ranking score

```mermaid
flowchart LR
    Q["Hum note line"] --> S["Make 3 speed versions<br/>0.75× · 1× · 1.33×"]
    S --> ST1["<b>Stage 1</b> — every song<br/>interval DTW (key-free)<br/>keep best of 3 speeds"]
    ST1 --> SL["Shortlist:<br/>8 lowest costs"]
    SL --> ST2["<b>Stage 2</b> — 8 songs only<br/>pitch DTW × 17 shifts × 3 speeds<br/>+ fine ±0.5 shift"]
    ST2 --> SC["Ranking score<br/>cost₂ + 0.2·|ln speed| + 0.5·cost₁"]
    SC --> RK["Sort, lowest first<br/>→ top 5 returned"]
```

*Plain words:* stage 1 is a cheap first pass over **all** songs. Stage 2 does 20× more
alignment work per song (3 speeds × (17 + 3) shifts = 60 alignments instead of 3), so it only
looks at the 8 best candidates. The final ranking also slightly
prefers normal speeds (people rarely hum at an extreme tempo) and songs that both stages agree on.

*The maths:* [mm2/pipeline.py](mm2/pipeline.py)

$$\text{score} = \text{cost}_2 + 0.2\,\lvert\ln s\rvert + 0.5\,\text{cost}_1$$

where $s$ is the speed factor that fit best, $\text{cost}_1$ is the stage-1 interval cost and
$\text{cost}_2$ the stage-2 pitch cost. Lower is better.

An optional **coarse filter** ([mm2/match/coarse.py](mm2/match/coarse.py)) can shrink the
stage-1 list for large catalogues. It describes 20-note windows by up/down/repeat patterns
(27 values) plus an interval histogram (13 values), compares them by cosine similarity, and keeps
30 songs. It is **off by default** and has not been benchmarked on a large catalogue yet.

### 6.9 The decision: success, ambiguous or no match

```mermaid
flowchart TD
    A["Hum analysed"] --> E{"Catalogue empty?"}
    E -- yes --> EC["no_match<br/>reason: empty_catalog"]
    E -- no --> B{"At least 15 voiced steps?<br/>(1.5 s of melody)"}
    B -- no --> T["no_match<br/>reason: too_short"]
    B -- yes --> M["Two-stage matching"]
    M --> C{"Stage-2 cost of the<br/>top-ranked song<br/>≤ 0.6 semitones/step?"}
    C -- no --> N["no_match<br/>reason: cost_above_max<br/>(results empty; closest songs<br/>listed in candidates)"]
    C -- yes --> G{"Score gap between<br/>1st and 2nd ≥ 0.1?"}
    G -- no --> AM["ambiguous<br/>(candidates shown)"]
    G -- yes --> OK["success<br/>(candidates shown)"]
```

### 6.10 The displayed score
*Plain words:* the 0–100 number shown next to each song is just the alignment cost turned
into a friendlier scale. 100 is a perfect fit, and it drops quickly as the pitch error grows.
**It is not a probability.**

$$\text{confidence} = 100\cdot\exp\!\left(-\left(\frac{\text{cost}_2}{0.9}\right)^{2}\right)$$

> Because the list is **sorted by the ranking score** but the confidence comes from
> **cost₂ alone**, the shown numbers are not always in descending order. This was seen in the web
> app test: ranks 3 and 4 showed 27.6 and 27.7. Fixing this is planned (Phase 3).

---

## 7. The web app

The web app is the **V1 frontend design** (in [web/](web/), copied into this repository so V2
runs on its own), now running on the V2 engine. Its look, animations and sections are kept;
everything it says is now backed by numbers from V2. It calls no AI service.

**What was changed so V1's design tells the truth about V2**

| V1 piece | Problem | Now |
|---|---|---|
| "Ask the melody guide" chat + automatic AI insight | Called `/api/chat`, an AI endpoint V2 does not have | Removed. "Matcher notes" shows V2's own text. |
| Recording with `MediaRecorder` (webm) | V2 can decode webm only through ffmpeg | Records raw samples and encodes **WAV in the browser**; echo cancellation, noise suppression and auto-gain are off (they distort pitch) |
| Demo songs (Bekhayali 92.4 %, …) when there was no result | A *no match* answer still showed four invented songs | "No search yet" / "No confident match" / "Not enough melody heard". When the hum was rejected only for being too far from every song, the **closest real songs** (`candidates[]`) are shown, clearly marked *low confidence*, with their pitch error against the 0.60 limit (a score of about 64) |
| "DEMO" stats (18.4 s, 184–392 Hz, 94 BPM) | Invented numbers | Real duration, pitch range, melody steps and pitched time from `analysis` |
| Pitch-contour chart | A fixed drawing | Plots **your hum's real pitch line** (`analysis.pitch_contour`); the example shape is labelled as an example |
| Pipeline text: "pYIN", "Pinecone retrieval" | V1's stack | V2's real steps: YIN → intervals → stage 1 → stage 2 (17 key shifts × 3 speeds) → 0.6 filter → ranking |
| "Why this match?": pitch 91 %, contour 94 %, tempo 87 % | Identical for every song | Each song's real key shift, tempo factor and average pitch error (from `details[]`) |
| "% similarity" | The score is not a percentage or probability | "match score … / 100", with the formula shown under the list |
| Lab readout: 22050 Hz, FFT 2048, hop 512 | V1's librosa settings | V2's settings: 16000 Hz, YIN window 640 (40 ms), hop 160 (10 ms), harmonic salience, subsequence DTW. These are copied from `mm2/config.py` and must be updated by hand if the config changes (shown with *Show engine settings*). |
| Lab pictures (waveform, spectrum, spectrogram, pitch) | Fixed illustrations, the same for everyone | Drawn from **your own audio**: live from the microphone while recording, then the whole take after recording or uploading. Spectrum and spectrogram are computed in the page with a hand-written FFT (`src/lib/dsp.js`, same maths as `mm2/dsp/fft.py`); the pitch view shows the line the backend's YIN extracted |
| "Your melody taste": Bollywood 42 %, … | Entirely invented | Removed |

`npm audit fix` updated Vite 8.2.1 → 8.3.6 inside the existing version range (`npm audit`: 0
vulnerabilities afterwards).

**Design pass ([unslop](https://github.com/heydamir/unslop) by Damir Sokolovsky, CC BY 4.0).**
After an audit and an agreed direction (*attentive, exact, a little warm*; a practice room with
manuscript paper), the visual layer was redone. Sections, their order and all features stayed.

| Before | After |
|---|---|
| Two headers on top of each other (the logo was cut to "melody") | One sticky top bar: logo, five section links, theme switch |
| Orange plus purple, pink, amber, teal and blue; brown and teal blocks; glows; 22 gradients | One warm neutral ramp per theme, three text colours, brand orange only on the record button, the pitch line, the top match's bar and the key score |
| Uppercase tracked mono labels, three font families, 9 px text | Sentence case; DM Sans + DM Mono at weights 400/500; nothing under 12 px |
| Sparkle icon, heart and play icons that did nothing, "?" icon | Search icon; the dead icons removed |
| Glowing wave band, abstract "fingerprint", random-coloured "MM" album squares | Removed. *Every melody has a shape* now shows your hum as notes with the semitone steps between them |
| Pitch chart on dashed lines | Your pitch line on a five-line staff, highest and lowest notes as note tags (the signature detail) |
| Seven looping animations, sound ticks during matching | No looping motion; only hover/press feedback and the live microphone-level ring |
| Scores rounded by the count-up animation (87.9 shown as 88.0, 35.5 as 36.0) | Scores shown exactly as the API returns them |
| Web fonts never loaded (their `@import` came after Tailwind's layers and was dropped) | Fonts loaded with `<link>` tags in `index.html`; DM Sans, DM Mono, Instrument Serif (large headlines) and the G-clef glyph of Noto Music |

**Music visuals** (all vector SVG drawn in code; no image service is connected):
- *Hero score*: a hummed orange line drifts onto a staff and becomes engraved notes with their names
  (G4 B4 D5 C5 B4 G4 A4). The staff lines run the full width of the page, behind the recorder.
- *Piano keyboard C3–C5* in the recorder: the key you are humming lights up live; after a search
  the range you hummed is shaded.
- *Recorder waveform*: after recording or uploading, the real peak envelope of that audio.
- *Your melody as sheet music*: treble clef, staff, your pitch line, and a note head on every note
  you held at least 0.2 s (hollow when held 0.8 s or longer).
- *Vinyl record* beside the best match (faded before the first search).
- *Piano roll* in "Every melody has a shape": one row per semitone, one bar per held note, bar
  length = how long it was held.

**How it was checked** (headless Microsoft Edge driven by Playwright, demo catalogue):
- before any search the page shows "No search yet" and none of the old placeholder words
  (DEMO, Bekhayali, Pinecone, pYIN, melody guide, Bollywood, 94 BPM, similarity) appear;
- uploading `data/demo/hum_04.wav` showed **Synthetic Song 005**, the correct answer according
  to `answers.json`; "Your melody" showed 5.31 s, 235–473 Hz and a 53-point pitch line; opening the
  song showed a key shift of +5.3 semitones, tempo ×1.00 and a pitch error of 0.32 semitones/step;
- recording 4 s from the browser's fake test microphone (beeps, not a melody) sent a WAV that the
  server analysed; the page showed *Not enough melody heard* instead of any songs;
- the page only calls `GET /api/health` (catalogue size in the hero) and `POST /api/match-melody`;
  no browser errors; no horizontal scroll at 390 px width; dark and light themes both checked;
- after the design pass, a scan of the rendered page found no uppercase text, no weights above 600,
  no text under 12 px, no gradients and no emoji, and every shown score equals the API value.

Recording with a **real** microphone has not been tested yet. The checks above were made before
the low-confidence candidates and the Melody lab on your own audio were added; those two have been
built (`npm run build`) and linted but not yet checked in a browser.

**Minimal test UI.** `frontend/` in this folder is a small plain-CSS React page (record or
upload, results, catalogue list) used to test the API. It runs on port 5174 and reaches the
backend through Vite's proxy.

---

## 8. The API

Run the backend and open **http://127.0.0.1:8000/docs** for interactive documentation.

| Method | Path | Returns |
|---|---|---|
| `GET` | `/api/health` | `{"status": "ok", "songs": 20}` |
| `GET` | `/api/catalog` | `{"songs": [{"id", "title", "artist", "youtube_url"}, …]}` |
| `POST` | `/api/match-melody` | multipart form field **`file`** (audio) → match result below |

Real response for `data/demo/hum_00.wav` (lists shortened to 2 of 5 entries, pitch line to its
first 4 of 59 values):

```json
{
  "status": "success",
  "reason": "ok",
  "results": [
    {"id": "synth_019", "confidence": 83.9, "title": "Synthetic Song 019", "artist": "Synthetic", "youtube_url": ""},
    {"id": "synth_018", "confidence": 50.1, "title": "Synthetic Song 018", "artist": "Synthetic", "youtube_url": ""}
  ],
  "details": [
    {"id": "synth_019", "cost": 0.377, "key_shift": 4.02, "tempo_scale": 1.0},
    {"id": "synth_018", "cost": 0.748, "key_shift": 3.02, "tempo_scale": 1.0}
  ],
  "candidates": [],
  "ai_insights": "Best alignment: 'Synthetic Song 019', cost 0.38 semitones/step, query tempo scale x1.00. Runner-up cost 0.75.",
  "analysis": {"duration_s": 5.9, "voiced_ratio": 0.988, "pitch_min_midi": 56.55, "pitch_max_midi": 74.04,
               "voiced_steps": 59, "pitch_contour": [73.38, 73.46, 73.46, 73.38]}
}
```

This demo hum was generated 4.14 semitones *below* its song (`answers.json`); the matcher's
`key_shift` of +4.02 is the transposition it found to line the two up.

- `results[]` keeps exactly the five V1 fields (a test pins this). The extra data is in separate fields:
- `details[]`: same order as `results`; `cost` = average pitch error in semitones per step,
  `key_shift` = semitones added to the hum, `tempo_scale` = speed factor tried (0.75, 1 or 1.33).
- `analysis.pitch_contour`: the hum's voiced pitch line in MIDI semitones, 10 values per second.
- `candidates[]`: filled **only** when a hum was rejected for being too far from every song
  (`reason: cost_above_max`). It lists the closest songs in ranking order with the five `results`
  fields plus `cost`, `key_shift` and `tempo_scale`, so a page can show them as *low-confidence*
  guesses. `results` stays `[]` in that case, so older clients still see "no match". It is `[]` on
  every other answer, including `too_short` and `empty_catalog`. (2 tests pin this.)
- `status`: `success` | `ambiguous` | `no_match`. On `no_match`, `results` is `[]`.
- `reason`: `ok` | `ambiguous` | `too_short` | `empty_catalog` | `cost_above_max`.
- `ai_insights`: kept under this name for compatibility with the V1 frontend. It is
  **template text built from the numbers**, not an AI model.
- Status **400** with a `detail` message if the audio cannot be decoded.
- CORS allows `http://localhost:5173` and `http://127.0.0.1:5173` (the web app's dev server; checked:
  the backend answers that origin with `access-control-allow-origin`); add more with the
  `MM2_CORS_ORIGINS` environment variable (comma-separated).

---

## 9. Evaluation tools

| Tool | Data | What it reports |
|---|---|---|
| `python -m eval.run_eval` | **Simulated** hums of synthetic songs | top-1/top-3/MRR, stage-1 accuracy, max_cost trade-off, timing → `eval/results/synthetic_results.*` |
| `python -m scripts.record_hums` | Your **real** hums | Saves `data/hums/<song_id>__<n>.wav` and a row in `data/hums/labels.csv`. Rejects ids not in the catalogue (unless `--out-of-catalog`) to prevent mislabelling. Import a file or record with `--record SECONDS`. |
| `python -m eval.run_real_eval` | Real labelled hums | top-1 with a 95% confidence interval, top-3, MRR, stage-1 accuracy, max_cost sweep (correct/wrong accepted), false-accept rate on out-of-catalogue hums, per-hum table, timing → `eval/results/real_results.*`. **If there are no labelled hums it says so and exits (code 2); it never falls back to synthetic data.** |

**How the simulated hums are made** ([mm2/synth.py](mm2/synth.py)): random 8–12 note excerpts
of a synthetic song, transposed by a random −6…+6 semitones, tempo 0.8–1.25×, random pitch
drift, ±0.25 semitone note jitter, 5% chance of a wrong note per note, vibrato, and noise at
20 dB SNR. These are idealised; real voices are messier.

---

## 10. What is measured and what is not

### Measured: accuracy on simulated hums
Command: `python -m eval.run_eval --songs 60 --queries 3 --negatives 15 --seed 42`. It was re-run
during this work and gave exactly the same accuracy numbers as the stored
[eval/results/synthetic_results.md](eval/results/synthetic_results.md). Two kinds of catalogue were
tested: songs rendered as a solo voice (pitch read with YIN), and songs rendered as melody plus a
chord pad (pitch read with harmonic salience, as for real songs).

| 60 songs · 180 hums · 45 hums of songs not in the catalogue | Solo-voice songs | Melody + chords songs |
|---|---|---|
| **Top-1** (right song ranked first) | **91.7 %** | **92.2 %** |
| **Top-3** (right song in the first three) | 95.6 % | 95.6 % |
| MRR (mean of 1 / rank) | 0.939 | 0.946 |
| Stage 1 alone, top-1 | 93.9 % | 94.4 % |
| Right song inside the stage-1 shortlist of 8 | 99.4 % | 100.0 % |
| Median cost: right song / best song for out-of-catalogue hums | 0.35 / 0.83 | 0.36 / 0.76 |

**The rejection trade-off** (`max_cost`; current setting 0.6). Each cell gives solo-voice / melody + chords:

| max_cost | Right song, accepted | Wrong song, accepted | Out-of-catalogue hum wrongly accepted |
|---|---|---|---|
| 0.4 | 69.4 % / 60.6 % | 1.7 % / 1.1 % | 2.2 % / 2.2 % |
| **0.6** | **90.6 % / 88.9 %** | **2.2 % / 2.2 %** | **20.0 % / 17.8 %** |
| 0.8 | 91.7 % / 92.2 % | 3.9 % / 3.9 % | 46.7 % / 53.3 % |
| 1.0 | 91.7 % / 92.2 % | 6.1 % / 6.7 % | 88.9 % / 95.6 % |

*In plain words:* at the current setting about 9 in 10 simulated hums get the right song, and
about 2 in 100 get a confidently wrong one. But about **1 in 5 hums of songs that are not in the
catalogue are wrongly accepted**. A stricter threshold (0.4) cuts that to about 2 in 100, at the
price of rejecting many correct answers. Stage 1 alone ranked slightly better than the full
two-stage ranking on this seed; why is planned for investigation (Phase 3).

### Measured: speed
| What | Result | Conditions |
|---|---|---|
| Query time (analysis + matching, no HTTP), 20-song demo catalogue, 5 demo hums × 5 repeats | median **1.16 s**, p95 2.15 s, max 2.58 s; all 5 hums ranked their correct song first | Development laptop: Intel Core 3 100U, on battery, other apps running (36 % CPU load before the test) |
| One upload through the web app, end to end | 1.49 s | Same laptop, headless Edge test |

The stored synthetic-evaluation file records a median of about 0.3 s per query from the
environment where V2 was first built; that was not reproduced on this laptop. Timings from the
re-run of the full evaluation are not quoted because other heavy jobs ran at the same time.
Speed on real 4-minute songs and large catalogues is **not measured** (Phase 2).

### Not measured yet
| Item | Status |
|---|---|
| Accuracy on **real human hums** | ❌ No labelled real hums exist yet (`data/hums/` is empty). The harness is ready. |
| False-accept rate for real out-of-catalogue hums | ❌ Needs real hums recorded with `--out-of-catalog`. |
| Melody extraction on **real commercial songs** | ⚠️ 10 real songs are now in `data/melody.db` (listed in `data/catalog.csv` and `data/catalog_youtube.csv`). Earlier, with 6 of them ingested, a 12 s clip of one, read with the song extractor, matched it at cost 0.01–0.02; the same clip read as a hum (YIN on the full mix) ranked it first but was rejected (cost 0.93 and 1.54). Real hums against these songs are not tested. |
| Speed with **real 4-minute songs** and large catalogues (100–2000 songs) | ❌ Planned (Phase 2). |
| Coarse filter recall on a large catalogue | ❌ Filter exists, off by default. |
| `scripts/ingest_youtube.py` | ✅ Ran: 6 of 6 songs in 106 s on its first run (needs yt-dlp-ejs and a JS runtime, otherwise HTTP 403). The catalogue has since grown to 10 songs. |
| Web app with a **real** microphone | ❌ Only the browser's fake test microphone was used. |
| Docker deployment | ❌ No Dockerfile for V2 yet (Phase 5). |

---

## 11. Progress so far

```mermaid
flowchart LR
    P0["✅ V2 core<br/>DSP · matcher · SQLite<br/>API · synthetic eval"] --> P1["✅ Phase 1<br/>Real-hum harness"]
    P1 --> FE["✅ Web app<br/>V1 design on<br/>the V2 engine"]
    FE --> P2["⏳ Phase 2<br/>Scale & latency"]
    P2 --> P3["⏳ Phase 3<br/>Ranking clean-up"]
    P3 --> P4["⏳ Phase 4<br/>Vocal separation<br/>(only if needed)"]
    P4 --> P5["⏳ Phase 5<br/>Docker · deployment"]
```

| Stage | What was done |
|---|---|
| **V2 core** (before this work) | YIN, harmonic salience, contour cleaning, subsequence DTW with transposition and tempo search, two-stage matcher, SQLite store, FastAPI service, local-file ingest, synthetic evaluation, 49 tests. |
| **Phase 1: real-hum evaluation harness** | `scripts/record_hums.py` (import or record, label guards), `eval/run_real_eval.py` (metrics + max_cost sweep + out-of-catalogue report, no synthetic fallback), 16 new tests (65 total, all passing). |
| **Minimal test UI** | `frontend/` React + Vite page used to test the API, checked in headless Edge. Vite pinned to 6.4.5 because `npm audit` flagged dev-server file-access advisories in 6.3.5; 0 vulnerabilities after the upgrade. |
| **V1 frontend on the V2 engine** | `web/` (V1 design) connected to V2: `/api/chat` and all invented data removed, WAV recording, real numbers in every section (table in section 7). The API gained two **additive** fields, `details[]` and `analysis.pitch_contour`, with 2 new tests (67 total, all passing); `results[]` is unchanged. Checked in headless Edge. |
| **Docs and fixes** | `README-COMMANDS.md` (copy-paste terminal commands); fixed the README's broken ingest command (it was missing `--catalog`/`--audio-dir`); corrected two formulas in `docs/MATH.md` to match the code (periodic Hann window; `^0.6` compression in salience). |
| **One self-contained repository** | Published at [github.com/sameera-7-hash/MelodyMatch-V2](https://github.com/sameera-7-hash/MelodyMatch-V2). The web app moved in as `web/` (it was a separate folder next to the backend), so one clone runs the whole system; all docs use repository-relative paths. Checked on a fresh clone: `npm ci` + `npm run build` for both UIs and the full test suite. Song audio stays out of git (copyrighted); only pitch lines are committed. |
| **Low-confidence candidates** | When a hum is rejected (`cost_above_max`), the API now also returns the closest songs in `candidates[]` (section 8); `results[]` and the V1 contract are unchanged. 2 new tests (69 total, all passing). The web app shows them in the hero and the results list, marked *low confidence*. |
| **Melody lab on your own audio** | The lab's four views (waveform, frequency spectrum, spectrogram, pitch contour) now draw the user's recording instead of fixed illustrations, live while recording and for the whole take afterwards. New `web/src/lib/dsp.js` (FFT, Hann window, spectrum, STFT) and `web/src/components/LabView.jsx`. |
| **Core concepts** | Section 2 of this README: the sound, signal-processing, matching, evaluation and web ideas the project relies on, each linked to its code. |

---

## 12. Project layout

```
MelodyMatch-V2/               ← repository root (backend + web app)
├── mm2/                      ← backend package
│   ├── config.py             all tunable numbers (one place)
│   ├── api.py                FastAPI app: /api/health, /api/catalog, /api/match-melody
│   ├── pipeline.py           analyse_query, analyse_reference, two-stage Matcher
│   ├── store.py              SQLite: songs table (metadata + pitch blob)
│   ├── synth.py              synthetic songs and simulated hums (tests, demo, eval)
│   ├── dsp/
│   │   ├── io.py             decode (WAV / ffmpeg), resample, normalise
│   │   ├── windows.py        Hann/Hamming windows, framing
│   │   ├── fft.py            from-scratch radix-2 FFT (reference implementation)
│   │   ├── yin.py            YIN pitch tracker (hums)
│   │   └── salience.py       harmonic salience + Viterbi (full songs)
│   ├── melody/contour.py     Hz→MIDI, smoothing, voicing clean-up, intervals, time scaling
│   └── match/
│       ├── dtw.py            subsequence DTW, transposition search, confidence
│       └── coarse.py         optional coarse candidate filter
├── frontend/                 ← minimal test UI (port 5174, proxies /api → 8000)
├── scripts/
│   ├── demo_synthetic.py     builds data/demo.db + sample hums
│   ├── ingest.py             add songs from local audio files
│   ├── ingest_youtube.py     add songs from YouTube links
│   └── record_hums.py        label real hums for evaluation
├── eval/
│   ├── run_eval.py           synthetic evaluation
│   ├── run_real_eval.py      real-hum evaluation
│   └── results/              generated reports
├── tests/                    69 pytest tests
├── data/
│   ├── catalog.example.csv   template for your own catalogue
│   ├── catalog.csv           the 10 real songs, with local audio file names (for scripts/ingest.py)
│   ├── catalog_youtube.csv   the same 10 songs as YouTube links (for scripts/ingest_youtube.py)
│   ├── melody.db             real-song catalogue: metadata + pitch lines only (default MM2_DB)
│   ├── demo.db, demo/        20-song synthetic catalogue, 5 demo hums, answers.json
│   ├── audio/                song audio for ingest.py; NOT in git (copyrighted)
│   └── hums/                 your labelled real hums (created by record_hums.py)
├── docs/                     V2_PLAN.md (roadmap), MATH.md (formula summary)
├── web/                      ← the web app (V1 design on the V2 engine)
│   ├── vite.config.js        dev server on port 5173
│   └── src/
│       ├── App.jsx               page shell; recording, upload and search state
│       ├── App.css               all styling: tokens for both themes, layout, components
│       ├── lib/melodyApi.js      GET /api/health, POST /api/match-melody (VITE_API_URL, default http://127.0.0.1:8000)
│       ├── lib/wavRecorder.js    microphone → 16-bit WAV in the browser
│       ├── lib/pitchDetection.js live pitch readout while recording (autocorrelation, display only)
│       ├── lib/notes.js          MIDI number → note name (A♯4)
│       ├── lib/dsp.js            FFT, Hann window, spectrum, spectrogram (STFT) for the Melody lab
│       └── components/           HeroRecorder, StorySections (your melody, pipeline, matches,
│                                 melody DNA, lab), LabView (the lab's four views of your audio),
│                                 MelodyVisuals (pitch staff, illustrations),
│                                 MusicArt, MelodyNav (WaveHero.jsx and MatchReasoningBoard.jsx
│                                 are no longer shown)
├── README-COMMANDS.md        copy-paste terminal commands
└── requirements.txt
```

---

## 13. Settings you can tune

All in [mm2/config.py](mm2/config.py). Values tagged **[SYNTHETIC]** were chosen on simulated
hums and must be re-checked once real hums exist.

| Setting | Default | Meaning |
|---|---|---|
| `sr`, `hop` | 16000, 160 | Working sample rate; 10 ms between pitch frames |
| `yin_threshold` | 0.15 | YIN dip threshold |
| `voicing_threshold` | 0.35 | Frame is unvoiced if aperiodicity ≥ this |
| `sal_harmonics`, `sal_decay` | 8, 0.8 | Harmonics summed in salience and their weight decay |
| `match_fps` | 10 | Note-line steps per second |
| `interval_lag` | 3 | Interval span in steps **[SYNTHETIC]** |
| `dtw_clip`, `dtw_step_penalty` | 3.0, 0.4 | Max cost per step; cost of a stretch/skip |
| `scales` | 0.75, 1.0, 1.33 | Tempo factors tried |
| `rerank_k` | 8 | Shortlist size for stage 2 |
| `shift_span`, `shift_refine` | 8, 0.5 | Transposition search range and fine step (semitones) |
| `scale_prior`, `stage1_weight` | 0.2, 0.5 | Ranking-score terms **[SYNTHETIC]** |
| `max_cost` | 0.6 | Reject above this cost **[SYNTHETIC]** |
| `min_margin` | 0.1 | "Ambiguous" below this score gap **[SYNTHETIC]** |
| `conf_tau` | 0.9 | Width of the 0–100 display score |
| `min_query_steps` | 15 | Minimum voiced steps (1.5 s) |

---

## 14. Known limits and next steps

**Known limits**
- Real-hum accuracy is unmeasured; all accuracy numbers come from simulated hums.
- Melody extraction picks the most prominent pitched line and does no vocal separation, so busy
  mixes may give the wrong line.
- The displayed score is not a probability and is not always in descending order (see 6.10).
- On simulated hums, stage 1 alone scored a higher top-1 than the full two-stage ranking (see
  section 10), so stage 2's benefit is not proven yet.
- Matching loops over songs in plain Python/NumPy with no parallelism; speed on large catalogues
  of real songs has not been measured.
- The web app's lab readout copies engine settings from `mm2/config.py` by hand; change both together.
- The web app's live "current pitch" readout uses its own simple autocorrelation in the browser,
  and the Melody lab's spectrum and spectrogram use its own FFT; both are for display only.
  Matching always uses the server's YIN result.

**Next steps** (detailed in [docs/V2_PLAN.md](docs/V2_PLAN.md))
1. Record 50–200 real hums with `scripts/record_hums.py` and run `eval/run_real_eval.py`.
2. **Phase 2:** benchmark query time at 100 / 500 / 2000 songs; enable the coarse filter,
   caching or a faster DTW only if measurements show they help.
3. **Phase 3:** make the displayed score consistent with the ranking; investigate why stage 1
   alone can beat stage 2 (on tuning seeds, confirmed on a fresh seed).
4. **Phase 4:** optional vocal separation, only if real songs show the accompaniment being tracked.
5. **Phase 5:** Dockerfile + docker-compose and deployment settings for the web app
   (`VITE_API_URL`, CORS). V1 is a separate project with its own backend and is not part of
   this repository.
