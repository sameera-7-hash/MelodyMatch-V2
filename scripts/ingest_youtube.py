"""Ingest straight from YouTube links, keeping V1's rule: one song's audio on disk at a time,
deleted immediately after its pitch sequence is extracted.

    pip install yt-dlp
    python -m scripts.ingest_youtube --catalog data/catalog.csv --db data/melody.db

catalog.csv columns:  id,title,artist,youtube_url
STATUS: NOT TESTED. It needs network access to YouTube, which the build environment did not
have. The extraction half is the same code path as scripts/ingest.py (tested); the download
half follows yt-dlp's documented Python API. Check YouTube's terms before using it beyond
a personal/educational project.
"""
import argparse
import csv
import glob
import os
import sys
import tempfile
import time

from mm2.config import Config
from mm2.dsp.io import AudioDecodeError, load_audio_file
from mm2.pipeline import analyse_reference
from mm2.store import SongStore


def download_audio(url: str, folder: str) -> str:
    import yt_dlp  # imported lazily so the rest of the project does not need it

    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(folder, "audio.%(ext)s"),
            "quiet": True, "noplaylist": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    files = glob.glob(os.path.join(folder, "audio.*"))
    if not files:
        raise RuntimeError("download produced no file")
    return files[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--db", default="data/melody.db")
    ap.add_argument("--sleep", type=float, default=2.0, help="pause between songs (seconds)")
    args = ap.parse_args(argv)

    cfg, store = Config(), SongStore(args.db)
    done = skipped = failed = consecutive = 0
    with open(args.catalog, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            sid = row["id"]
            if store.has(sid):
                skipped += 1
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:      # audio is deleted on exit
                    path = download_audio(row["youtube_url"], tmp)
                    audio = load_audio_file(path, cfg.sr)
                    pitch = analyse_reference(audio, cfg, "salience")
                if len(pitch) < cfg.min_query_steps:
                    raise RuntimeError(f"only {len(pitch)} voiced steps")
                store.add_song(sid, row["title"], row.get("artist", ""), row["youtube_url"], pitch)
                done += 1
                consecutive = 0
                print(f"ok {sid}: {len(pitch)} steps")
            except (AudioDecodeError, OSError, RuntimeError, Exception) as exc:  # noqa: BLE001
                failed += 1
                consecutive += 1
                print(f"FAILED {sid}: {exc}")
                if consecutive >= 3:
                    print("3 failures in a row, stopping so hours are not wasted.")
                    break
            time.sleep(args.sleep)
    print(f"done={done} skipped={skipped} failed={failed} total_in_db={store.count()}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
