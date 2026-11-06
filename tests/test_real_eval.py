"""Tests for the real-hum harness (scripts/record_hums.py, eval/run_real_eval.py).

The end-to-end test feeds SYNTHETIC hums through the harness only to check the plumbing;
its accuracy is not asserted or reported anywhere.
"""
import csv
import io
import json
import os

import numpy as np
import pytest
from scipy.io import wavfile

from eval import run_real_eval as rre
from mm2.config import Config
from mm2.pipeline import analyse_reference
from mm2.store import SongStore
from mm2.synth import make_song, render_reference, simulate_hum
from scripts import record_hums as rh

CFG = Config()


def _write_wav(path, x, sr=CFG.sr):
    wavfile.write(str(path), sr, (np.clip(x, -1, 1) * 30000).astype(np.int16))
    return str(path)


def _labels(hums_dir):
    with open(os.path.join(hums_dir, "labels.csv"), newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


@pytest.fixture(scope="module")
def synth_catalog(tmp_path_factory):
    rng = np.random.default_rng(7)
    songs = [make_song(rng, i) for i in range(4)]
    outsider = make_song(rng, 900)
    db = str(tmp_path_factory.mktemp("db") / "cat.db")
    store = SongStore(db)
    for s in songs:
        store.add_song(s.id, s.title, "Synthetic", "",
                       analyse_reference(render_reference(s, CFG.sr, accompaniment=False), CFG, "yin"))
    store.close()
    return songs, outsider, db


@pytest.fixture
def tiny_db(tmp_path):
    db = str(tmp_path / "tiny.db")
    st = SongStore(db)
    st.add_song("song_a", "A", "X", "", np.linspace(60, 67, 40))
    st.close()
    return db


def _tone(sec=3.0, f=220.0, sr=CFG.sr):
    t = np.arange(int(sec * sr)) / sr
    return 0.5 * np.sin(2 * np.pi * f * t)


# ------------------------------------------------------------------ record_hums
def test_import_saves_numbered_files_and_labels(tmp_path, tiny_db):
    src = _write_wav(tmp_path / "in.wav", _tone(sr=44100), sr=44100)   # checks resampling to cfg.sr
    hums = str(tmp_path / "hums")
    for _ in range(2):
        assert rh.main(["--song-id", "song_a", "--import", src, "--db", tiny_db,
                        "--hums-dir", hums, "--singer", "t"]) == 0
    assert sorted(f for f in os.listdir(hums) if f.endswith(".wav")) == ["song_a__1.wav", "song_a__2.wav"]
    rows = _labels(hums)
    assert [r["file"] for r in rows] == ["song_a__1.wav", "song_a__2.wav"]
    assert all(r["in_catalog"] == "yes" and r["singer"] == "t" for r in rows)
    sr, x = wavfile.read(os.path.join(hums, "song_a__1.wav"))
    assert sr == CFG.sr and x.ndim == 1 and abs(len(x) / sr - 3.0) < 0.01


def test_unknown_id_is_rejected_and_nothing_written(tmp_path, tiny_db):
    src = _write_wav(tmp_path / "in.wav", _tone())
    hums = tmp_path / "hums"
    assert rh.main(["--song-id", "song_typo", "--import", src, "--db", tiny_db, "--hums-dir", str(hums)]) == 1
    assert not hums.exists()


def test_out_of_catalog_guards(tmp_path, tiny_db):
    src = _write_wav(tmp_path / "in.wav", _tone())
    hums = str(tmp_path / "hums")
    # an id that IS in the catalogue cannot be labelled out-of-catalogue
    assert rh.main(["--song-id", "song_a", "--out-of-catalog", "--import", src, "--db", tiny_db,
                    "--hums-dir", hums]) == 1
    assert rh.main(["--song-id", "ooc_tune", "--out-of-catalog", "--import", src, "--db", tiny_db,
                    "--hums-dir", hums]) == 0
    assert _labels(hums)[0]["in_catalog"] == "no"


@pytest.mark.parametrize("bad", ["a__b", "../x", "", "has space"])
def test_bad_ids_rejected(tmp_path, tiny_db, bad):
    src = _write_wav(tmp_path / "in.wav", _tone())
    assert rh.main(["--song-id", bad, "--out-of-catalog", "--import", src, "--db", tiny_db,
                    "--hums-dir", str(tmp_path / "h")]) != 0


def test_missing_db_is_not_created(tmp_path):
    src = _write_wav(tmp_path / "in.wav", _tone())
    db = tmp_path / "nope.db"
    assert rh.main(["--song-id", "x", "--import", src, "--db", str(db), "--hums-dir", str(tmp_path / "h")]) == 1
    assert not db.exists()


def test_silent_audio_rejected(tmp_path, tiny_db):
    src = _write_wav(tmp_path / "in.wav", np.zeros(CFG.sr))
    assert rh.main(["--song-id", "song_a", "--import", src, "--db", tiny_db,
                    "--hums-dir", str(tmp_path / "h")]) == 1


def test_mic_path_with_stubbed_recorder(tmp_path, tiny_db, monkeypatch):
    # no real microphone in tests: replace the recorder, check the save/label path
    monkeypatch.setattr(rh, "record_microphone", lambda sec, sr, countdown=3: _tone(sec))
    hums = str(tmp_path / "h")
    assert rh.main(["--song-id", "song_a", "--record", "2", "--db", tiny_db, "--hums-dir", hums]) == 0
    assert _labels(hums)[0]["source"] == "mic"


# ------------------------------------------------------------------ run_real_eval
@pytest.mark.parametrize("setup", ["no_dir", "no_labels", "header_only"])
def test_no_hums_exits_clearly_without_results(tmp_path, tiny_db, capsys, setup):
    hums = tmp_path / "hums"
    if setup != "no_dir":
        hums.mkdir()
    if setup == "header_only":
        (hums / "labels.csv").write_text(",".join(rh.LABEL_FIELDS) + "\n", encoding="utf-8")
    out = tmp_path / "res"
    code = rre.main(["--db", tiny_db, "--hums-dir", str(hums), "--out", str(out)])
    err = capsys.readouterr().err
    assert code == rre.EXIT_NO_DATA
    assert "NO REAL HUMS" in err and "UNMEASURED" in err
    assert not out.exists()                       # nothing written, no synthetic fallback


def test_missing_db_exits_clearly(tmp_path, tiny_db, capsys):
    hums = str(tmp_path / "hums")
    rh.main(["--song-id", "song_a", "--import", _write_wav(tmp_path / "in.wav", _tone()),
             "--db", tiny_db, "--hums-dir", hums])
    code = rre.main(["--db", str(tmp_path / "none.db"), "--hums-dir", hums, "--out", str(tmp_path / "r")])
    assert code == rre.EXIT_NO_DATA and "not found" in capsys.readouterr().err
    assert not (tmp_path / "none.db").exists()


def test_summarise_hand_computed():
    pos = [{"rank": 1, "stage1_rank": 1, "top_cost": 0.3, "status": "success"},
           {"rank": 2, "stage1_rank": 3, "top_cost": 0.5, "status": "ambiguous"},
           {"rank": 11, "stage1_rank": 11, "top_cost": 0.9, "status": "no_match"},   # not returned
           {"rank": 1, "stage1_rank": 2, "top_cost": 0.7, "status": "no_match"}]
    neg = [{"top_cost": 0.55, "status": "success"}, {"top_cost": float("inf"), "status": "no_match"}]
    m = rre.summarise(pos, neg, [0.4, 0.8], max_cost=0.6, catalog_size=10, rerank_k=8)
    P = m["positives"]
    assert P["top1"] == 0.5 and P["top3"] == 0.75
    assert P["mrr"] == pytest.approx((1 + 0.5 + 1 / 11 + 1) / 4)
    assert P["stage1_top1"] == 0.25 and P["stage1_recall_at_8"] == 0.75 and P["not_returned"] == 1
    lo, hi = P["top1_ci95"]
    assert lo < 0.5 < hi
    sweep = {t["max_cost"]: t for t in m["sweep"]}
    assert sorted(sweep) == [0.4, 0.6, 0.8] and sweep[0.6]["is_current"]
    assert sweep[0.4]["correct_accepted"] == 0.25 and sweep[0.4]["wrong_accepted"] == 0.0
    assert sweep[0.6]["correct_accepted"] == 0.25 and sweep[0.6]["wrong_accepted"] == 0.25
    assert sweep[0.8]["correct_accepted"] == 0.5 and sweep[0.8]["wrong_accepted"] == 0.25
    assert sweep[0.4]["negative_false_accept"] == 0.0 and sweep[0.6]["negative_false_accept"] == 0.5
    assert m["negatives"]["median_top_cost"] == 0.55


def test_end_to_end_plumbing(tmp_path, synth_catalog):
    songs, outsider, db = synth_catalog
    rng = np.random.default_rng(3)
    hums = str(tmp_path / "hums")
    for s in songs[:2]:
        hum, _ = simulate_hum(rng, s, CFG.sr)
        assert rh.main(["--song-id", s.id, "--import", _write_wav(tmp_path / f"{s.id}.wav", hum),
                        "--db", db, "--hums-dir", hums]) == 0
    hum, _ = simulate_hum(rng, outsider, CFG.sr)
    assert rh.main(["--song-id", "ooc_x", "--out-of-catalog", "--import",
                    _write_wav(tmp_path / "o.wav", hum), "--db", db, "--hums-dir", hums]) == 0
    # a label whose file vanished is reported as skipped, not crashed on
    with open(os.path.join(hums, "labels.csv"), "a", newline="", encoding="utf-8") as fh:
        csv.DictWriter(fh, fieldnames=rh.LABEL_FIELDS).writerow(
            {"file": "gone__1.wav", "song_id": songs[0].id, "in_catalog": "yes"})

    out = tmp_path / "res"
    assert rre.main(["--db", db, "--hums-dir", hums, "--out", str(out)]) == 0
    res = json.loads((out / "real_results.json").read_text(encoding="utf-8"))
    assert res["meta"]["n_positive"] == 2 and res["meta"]["n_negative"] == 1
    assert res["meta"]["catalog_size"] == 4 and res["meta"]["data"] == "REAL hums"
    assert [s["file"] for s in res["skipped"]] == ["gone__1.wav"]
    assert 0.0 <= res["metrics"]["positives"]["top1"] <= 1.0
    assert any(t["is_current"] for t in res["metrics"]["sweep"])
    md = (out / "real_results.md").read_text(encoding="utf-8")
    assert "Small sample" in md and "Out-of-catalogue hums" in md and "gone__1.wav" in md
