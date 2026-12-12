"""Ingest straight from YouTube links, keeping V1's rule: one song's audio on disk at a time,
deleted immediately after its pitch sequence is extracted.

    pip install "yt-dlp[default]"        # includes yt-dlp-ejs; Node.js (or Deno) must be installed
    python -m scripts.ingest_youtube --catalog data/catalog_youtube.csv --db data/melody.db

    # keep each song as data/audio/<id>.mp3 and write data/catalog.csv for scripts/ingest.py
    python -m scripts.ingest_youtube --catalog data/catalog_youtube.csv --db data/melody.db \
        --keep-audio data/audio --catalog-out data/catalog.csv

catalog csv columns:  id,title,artist,youtube_url
STATUS: ran on 2026-12-12 with yt-dlp 2026.12.6 + yt-dlp-ejs 0.9.0 and Node.js: 6 of 6 songs from
data/catalog_youtube.csv ingested in 106 s, data/melody.db 72 KB. With yt-dlp 2026.7.4 and no
JS runtime every download failed with HTTP 403. Check YouTube's terms before using it beyond a
personal/educational project.
"""
import argparse
import csv
import glob
import os
import shutil
import sys
import tempfile
import time

from mm2.config import Config
from mm2.dsp.io import AudioDecodeError, load_audio_file
from mm2.pipeline import analyse_reference
from mm2.store import SongStore


def download_audio(url: str, folder: str, mp3: bool = False) -> str:
    import yt_dlp  # imported lazily so the rest of the project does not need it

    # YouTube serves audio only after a JavaScript challenge is solved; yt-dlp needs a JS runtime
    # for that (Node.js here; Deno is yt-dlp's default) plus the yt-dlp-ejs package. Without them
    # every download fails with HTTP 403.
    opts = {"format": "bestaudio/best", "outtmpl": os.path.join(folder, "audio.%(ext)s"),
            "quiet": True, "noplaylist": True,
            "js_runtimes": {"node": {"path": None}, "deno": {"path": None}}}
    if mp3:  # convert with ffmpeg to a 128 kbit/s MP3 that is kept in the backend
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": "mp3",
                                   "preferredquality": "128"}]
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    files = glob.glob(os.path.join(folder, "audio.mp3" if mp3 else "audio.*"))
    if not files:
        raise RuntimeError("download produced no file")
    return files[0]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--db", default="data/melody.db")
    ap.add_argument("--sleep", type=float, default=2.0, help="pause between songs (seconds)")
    ap.add_argument("--keep-audio", metavar="DIR",
                    help="keep each song as DIR/<id>.mp3 instead of deleting the audio")
    ap.add_argument("--catalog-out", metavar="CSV",
                    help="with --keep-audio: write id,title,artist,youtube_url,file rows here "
                         "(file relative to the CSV's folder) so scripts/ingest.py can rebuild the DB")
    args = ap.parse_args(argv)
    kept_rows = []
    if args.keep_audio:
        os.makedirs(args.keep_audio, exist_ok=True)

    cfg, store = Config(), SongStore(args.db)
    done = skipped = failed = consecutive = 0
    with open(args.catalog, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            sid = row["id"]
            if store.has(sid):
                skipped += 1
                continue
            try:
                with tempfile.TemporaryDirectory() as tmp:      # download lands in a new empty folder
                    path = download_audio(row["youtube_url"], tmp, mp3=bool(args.keep_audio))
                    if args.keep_audio:                          # keep it in the backend as <id>.mp3
                        kept = os.path.join(args.keep_audio, f"{sid}.mp3")
                        shutil.move(path, kept)
                        path = kept
                    audio = load_audio_file(path, cfg.sr)
                    pitch = analyse_reference(audio, cfg, "salience")
                if len(pitch) < cfg.min_query_steps:
                    raise RuntimeError(f"only {len(pitch)} voiced steps")
                store.add_song(sid, row["title"], row.get("artist", ""), row["youtube_url"], pitch)
                if args.keep_audio:
                    kept_rows.append({**{k: row.get(k, "") for k in ("id", "title", "artist", "youtube_url")},
                                      "file": path})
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
    if args.catalog_out and kept_rows:
        base = os.path.dirname(os.path.abspath(args.catalog_out))
        with open(args.catalog_out, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["id", "title", "artist", "youtube_url", "file"])
            w.writeheader()
            for r in kept_rows:
                w.writerow({**r, "file": os.path.relpath(os.path.abspath(r["file"]), base).replace(os.sep, "/")})
        print(f"wrote {args.catalog_out} ({len(kept_rows)} rows)")
    print(f"done={done} skipped={skipped} failed={failed} total_in_db={store.count()}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
