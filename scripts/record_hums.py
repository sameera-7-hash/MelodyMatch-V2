"""Add a labelled REAL hum to the evaluation set.

    # import an existing recording (WAV natively; m4a/webm/ogg/mp3 need ffmpeg)
    python -m scripts.record_hums --song-id song_001 --import phone_hum.m4a --singer alice

    # record from the default microphone (needs `pip install sounddevice`)
    python -m scripts.record_hums --song-id song_001 --record 12 --singer alice

    # a hum of a song that is deliberately NOT in the catalogue (tests rejection)
    python -m scripts.record_hums --song-id ooc_happy_birthday --out-of-catalog --import hb.wav

    # show the catalogue ids you can label against
    python -m scripts.record_hums --list-catalog

The hum is decoded, converted to mono at Config.sr and saved as data/hums/<song_id>__<n>.wav
(n = next free number for that song). One row is appended to data/hums/labels.csv.
eval/run_real_eval.py reads that file.

Guards against mislabelling: a normal hum must use an id that exists in the catalogue DB;
--out-of-catalog must use an id that does NOT exist there.
"""
import argparse
import csv
import datetime as _dt
import os
import re
import sys

import numpy as np
from scipy.io import wavfile

from mm2.config import Config
from mm2.dsp.io import AudioDecodeError, load_audio_file, resample
from mm2.pipeline import analyse_query
from mm2.store import SongStore

LABEL_FIELDS = ["file", "song_id", "in_catalog", "source", "singer", "notes",
                "duration_s", "voiced_steps", "added_utc"]
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


class LabelError(Exception):
    pass


def catalog_ids(db_path: str) -> set:
    """Ids in the catalogue. Does not create a DB file if none exists."""
    if not os.path.exists(db_path):
        raise LabelError(f"catalogue DB not found: {db_path} (ingest songs first, or pass --db)")
    store = SongStore(db_path)
    try:
        return {s["id"] for s in store.all_songs()}
    finally:
        store.close()


def validate_id(song_id: str, out_of_catalog: bool, db_path: str) -> None:
    if not _ID_RE.match(song_id) or "__" in song_id:
        raise LabelError(f"invalid song id {song_id!r}: use letters, digits, '_', '-', '.' and no '__'")
    ids = catalog_ids(db_path)
    if out_of_catalog and song_id in ids:
        raise LabelError(f"{song_id!r} IS in the catalogue; drop --out-of-catalog")
    if not out_of_catalog and song_id not in ids:
        raise LabelError(f"{song_id!r} is not in the catalogue {db_path}. Check the id "
                         f"(--list-catalog) or pass --out-of-catalog if that is intentional")


def next_index(hums_dir: str, song_id: str) -> int:
    pat = re.compile(r"^" + re.escape(song_id) + r"__(\d+)\.wav$")
    used = [int(m.group(1)) for f in (os.listdir(hums_dir) if os.path.isdir(hums_dir) else [])
            if (m := pat.match(f))]
    return max(used, default=0) + 1


def record_microphone(seconds: float, sr: int, countdown: int = 3) -> np.ndarray:
    """Record mono audio from the default input device, returned at `sr`."""
    try:
        import sounddevice as sd
    except ImportError as exc:
        raise LabelError("microphone recording needs `pip install sounddevice`; "
                         "or record elsewhere and use --import") from exc
    dev_sr = int(sd.query_devices(kind="input")["default_samplerate"])
    for k in range(countdown, 0, -1):
        print(f"recording in {k}...", flush=True)
        sd.sleep(1000)
    print(f"RECORDING {seconds:g} s - hum now", flush=True)
    x = sd.rec(int(seconds * dev_sr), samplerate=dev_sr, channels=1, dtype="float32")
    sd.wait()
    print("done", flush=True)
    return resample(x[:, 0].astype(np.float64), dev_sr, sr)


def save_hum(audio: np.ndarray, song_id: str, in_catalog: bool, source: str, hums_dir: str,
             cfg: Config, singer: str = "", notes: str = "") -> dict:
    """Write the WAV and append its label row. Returns the row."""
    audio = np.asarray(audio, dtype=np.float64)
    if audio.size == 0 or not np.any(audio):
        raise LabelError("audio is empty or completely silent; nothing saved")
    os.makedirs(hums_dir, exist_ok=True)
    peak = float(np.max(np.abs(audio)))
    if peak > 1.0:
        audio = audio / peak
    name = f"{song_id}__{next_index(hums_dir, song_id)}.wav"
    wavfile.write(os.path.join(hums_dir, name), cfg.sr, (audio * 32767).astype(np.int16))

    qa = analyse_query(audio, cfg)
    row = {"file": name, "song_id": song_id, "in_catalog": "yes" if in_catalog else "no",
           "source": source, "singer": singer, "notes": notes,
           "duration_s": f"{qa.duration_s:.2f}", "voiced_steps": str(len(qa.pitch)),
           "added_utc": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    labels = os.path.join(hums_dir, "labels.csv")
    new = not os.path.exists(labels) or os.path.getsize(labels) == 0
    with open(labels, "a", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LABEL_FIELDS)
        if new:
            w.writeheader()
        w.writerow(row)
    if len(qa.pitch) < cfg.min_query_steps:
        print(f"WARNING: only {len(qa.pitch)} voiced steps (< {cfg.min_query_steps}); the matcher "
              f"will answer 'too_short' for this hum. Saved anyway; delete it if it was a bad take.")
    return row


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--song-id")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--import", dest="import_path", metavar="FILE", help="existing recording")
    src.add_argument("--record", type=float, metavar="SECONDS", help="record from the microphone")
    ap.add_argument("--out-of-catalog", action="store_true",
                    help="the hummed song is deliberately NOT in the catalogue")
    ap.add_argument("--db", default=os.environ.get("MM2_DB", "data/melody.db"))
    ap.add_argument("--hums-dir", default="data/hums")
    ap.add_argument("--singer", default="")
    ap.add_argument("--notes", default="")
    ap.add_argument("--countdown", type=int, default=3)
    ap.add_argument("--list-catalog", action="store_true")
    args = ap.parse_args(argv)
    cfg = Config()

    try:
        if args.list_catalog:
            for sid in sorted(catalog_ids(args.db)):
                print(sid)
            return 0
        if args.song_id is None or (args.import_path is None and args.record is None):
            ap.error("--song-id and one of --import / --record are required")
        validate_id(args.song_id, args.out_of_catalog, args.db)
        if args.import_path:
            audio = load_audio_file(args.import_path, cfg.sr)
            source = "import:" + os.path.basename(args.import_path)
        else:
            audio = record_microphone(args.record, cfg.sr, args.countdown)
            source = "mic"
        row = save_hum(audio, args.song_id, not args.out_of_catalog, source, args.hums_dir, cfg,
                       args.singer, args.notes)
    except (LabelError, AudioDecodeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"saved {os.path.join(args.hums_dir, row['file'])}  ({row['duration_s']} s, "
          f"{row['voiced_steps']} voiced steps, in_catalog={row['in_catalog']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
