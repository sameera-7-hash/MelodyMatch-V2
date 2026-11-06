"""SQLite store for the reference catalogue.

Only metadata and the small derived pitch sequence are stored (a few KB per song).
No audio is ever persisted.
"""
import os
import sqlite3
import threading

import numpy as np


class SongStore:
    def __init__(self, path: str = ":memory:"):
        if path != ":memory:":
            folder = os.path.dirname(os.path.abspath(path))
            os.makedirs(folder, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute(
                """CREATE TABLE IF NOT EXISTS songs (
                       id TEXT PRIMARY KEY,
                       title TEXT NOT NULL,
                       artist TEXT NOT NULL DEFAULT '',
                       youtube_url TEXT NOT NULL DEFAULT '',
                       n_steps INTEGER NOT NULL,
                       pitch BLOB NOT NULL)"""
            )
            self._conn.commit()

    def add_song(self, song_id: str, title: str, artist: str, youtube_url: str, pitch: np.ndarray):
        blob = np.asarray(pitch, dtype=np.float32).tobytes()
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO songs VALUES (?,?,?,?,?,?)",
                (song_id, title, artist, youtube_url, int(len(pitch)), blob),
            )
            self._conn.commit()

    def has(self, song_id: str) -> bool:
        with self._lock:
            row = self._conn.execute("SELECT 1 FROM songs WHERE id=?", (song_id,)).fetchone()
        return row is not None

    def count(self) -> int:
        with self._lock:
            return int(self._conn.execute("SELECT COUNT(*) FROM songs").fetchone()[0])

    def all_songs(self):
        with self._lock:
            rows = self._conn.execute(
                "SELECT id,title,artist,youtube_url,n_steps,pitch FROM songs ORDER BY id"
            ).fetchall()
        return [
            {"id": r[0], "title": r[1], "artist": r[2], "youtube_url": r[3], "n_steps": r[4],
             "pitch": np.frombuffer(r[5], dtype=np.float32).copy()}
            for r in rows
        ]

    def close(self):
        with self._lock:
            self._conn.close()
