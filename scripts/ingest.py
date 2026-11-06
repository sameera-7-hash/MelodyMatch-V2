"""Build the reference catalogue from local audio files.

    python -m scripts.ingest --catalog data/catalog.csv --audio-dir data/audio --db data/melody.db

catalog.csv columns:  id,title,artist,youtube_url,file
`file` is relative to --audio-dir. Songs already in the DB are skipped, so it is safe to
re-run. Only the derived pitch sequence is stored, never the audio.
"""
import argparse
import csv
import os
import sys

from mm2.config import Config
from mm2.dsp.io import AudioDecodeError, load_audio_file
from mm2.pipeline import analyse_reference
from mm2.store import SongStore


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--audio-dir", required=True)
    ap.add_argument("--db", default="data/melody.db")
    ap.add_argument("--method", choices=["salience", "yin"], default="salience",
                    help="salience for full songs, yin for solo-voice recordings")
    args = ap.parse_args(argv)

    cfg, store = Config(), SongStore(args.db)
    done = skipped = failed = 0
    with open(args.catalog, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            sid = row["id"]
            if store.has(sid):
                skipped += 1
                continue
            try:
                audio = load_audio_file(os.path.join(args.audio_dir, row["file"]), cfg.sr)
                pitch = analyse_reference(audio, cfg, args.method)
            except (AudioDecodeError, OSError) as exc:
                print(f"FAILED {sid}: {exc}")
                failed += 1
                continue
            if len(pitch) < cfg.min_query_steps:
                print(f"FAILED {sid}: only {len(pitch)} voiced steps extracted")
                failed += 1
                continue
            store.add_song(sid, row["title"], row.get("artist", ""), row.get("youtube_url", ""), pitch)
            done += 1
            print(f"ok {sid}: {len(pitch)} steps")
    print(f"done={done} skipped={skipped} failed={failed} total_in_db={store.count()}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
