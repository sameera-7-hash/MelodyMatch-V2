"""Create a demo catalogue and some hum WAV files so the whole system can be tried with no data.

    python -m scripts.demo_synthetic                 # writes data/demo.db and data/demo/*.wav
    MM2_DB=data/demo.db uvicorn mm2.api:create_app --factory --port 8000
    curl -F file=@data/demo/hum_00.wav http://127.0.0.1:8000/api/match-melody

data/demo/answers.json lists which song each hum came from. Everything is synthetic.
"""
import argparse
import json
import os

import numpy as np
from scipy.io import wavfile

from mm2.config import Config
from mm2.pipeline import analyse_reference
from mm2.store import SongStore
from mm2.synth import make_song, render_reference, simulate_hum


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--songs", type=int, default=20)
    ap.add_argument("--hums", type=int, default=5)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--db", default="data/demo.db")
    ap.add_argument("--out", default="data/demo")
    args = ap.parse_args(argv)

    cfg = Config()
    rng = np.random.default_rng(args.seed)
    if os.path.exists(args.db):
        os.remove(args.db)
    store = SongStore(args.db)
    os.makedirs(args.out, exist_ok=True)

    songs = [make_song(rng, i) for i in range(args.songs)]
    for s in songs:
        audio = render_reference(s, cfg.sr, accompaniment=True)
        store.add_song(s.id, s.title, "Synthetic", "", analyse_reference(audio, cfg, "salience"))
    print(f"catalogue: {store.count()} songs -> {args.db}")

    answers = {}
    for k in range(args.hums):
        s = songs[int(rng.integers(0, len(songs)))]
        hum, info = simulate_hum(rng, s, cfg.sr)
        name = f"hum_{k:02d}.wav"
        wavfile.write(os.path.join(args.out, name), cfg.sr, (hum * 32000).astype(np.int16))
        answers[name] = {"song_id": s.id, **info}
    with open(os.path.join(args.out, "answers.json"), "w") as fh:
        json.dump(answers, fh, indent=2)
    print(f"{args.hums} hum files + answers.json -> {args.out}")


if __name__ == "__main__":
    main()
