# MelodyMatch V2 - hum-to-song matching with explicit signal processing

Stack: Python, NumPy/SciPy, FastAPI, SQLite. ffmpeg optional (browser webm/ogg uploads).

## Quick start
    pip install -r requirements.txt
    python -m pytest -q                      # 49 tests
    python -m scripts.demo_synthetic         # builds data/demo.db + sample hums
    MM2_DB=data/demo.db uvicorn mm2.api:create_app --factory --port 8000
    curl -F "file=@data/demo/hum_00.wav" localhost:8000/api/match-melody

## Add your own songs
Fill a CSV like `data/catalog.example.csv` (id,title,artist,youtube_url,file) with local audio, then
    MM2_DB=data/melody.db python -m scripts.ingest data/catalog.csv
(`scripts/ingest_youtube.py` downloads via yt-dlp; NOT TESTED.) Only the pitch contour is stored, no audio.

## Evaluate
    python -m eval.run_eval --songs 60 --queries 3 --negatives 15 --seed 42      # SYNTHETIC hums
    python -m scripts.record_hums --song-id song_001 --import my_hum.m4a          # label a REAL hum
    python -m eval.run_real_eval                                                  # REAL hums -> eval/results/real_results.*
`record_hums` also takes `--record SECONDS` (microphone, needs `sounddevice`) and `--out-of-catalog`
for hums of songs deliberately left out. `run_real_eval` exits with code 2 if there are no labelled hums.

## Read docs/V2_PLAN.md first, then docs/MATH.md.

## Measured results (SYNTHETIC hums only; real-hum accuracy is unmeasured)
Seed 42, 60 songs, 180 simulated hums: top-1 91.7%, top-3 95.6% (solo-voice reference);
92.2% / 95.6% (melody + chord pad). At max_cost 0.6: ~90% correct accepted, 2% wrong accepted,
18-20% of out-of-catalogue hums falsely accepted. Median query ~0.3 s on short synthetic songs.
Note: stage 1 alone scored slightly higher top-1 (93.9%) than the two-stage ranking here, so the
stage-2 rerank is not proven to help; test on real hums before relying on it.
Full output: eval/results/.
