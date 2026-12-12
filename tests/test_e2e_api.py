"""End-to-end tests on synthetic audio: audio bytes in, ranked songs out."""
import io
import shutil
import subprocess

import numpy as np
import pytest
from fastapi.testclient import TestClient
from scipy.io import wavfile

from mm2.api import create_app
from mm2.config import Config
from mm2.pipeline import Matcher, analyse_query, analyse_reference
from mm2.store import SongStore
from mm2.synth import make_song, render_reference, simulate_hum

CFG = Config()


def wav_bytes(x, sr=CFG.sr):
    buf = io.BytesIO()
    wavfile.write(buf, sr, (np.clip(x, -1, 1) * 30000).astype(np.int16))
    return buf.getvalue()


@pytest.fixture(scope="module")
def catalog(tmp_path_factory):
    rng = np.random.default_rng(11)
    songs = [make_song(rng, i) for i in range(10)]
    outsiders = [make_song(rng, 500 + i) for i in range(8)]
    db = str(tmp_path_factory.mktemp("db") / "test.db")
    store = SongStore(db)
    for s in songs:
        pitch = analyse_reference(render_reference(s, CFG.sr, accompaniment=False), CFG, "yin")
        store.add_song(s.id, s.title, "Synthetic", f"https://example.invalid/{s.id}", pitch)
    store.close()
    return songs, outsiders, db


def test_store_roundtrip(tmp_path):
    st = SongStore(str(tmp_path / "x.db"))
    st.add_song("a", "A", "art", "url", np.array([60.0, 61.5, 62.0]))
    assert st.has("a") and not st.has("b") and st.count() == 1
    assert np.allclose(st.all_songs()[0]["pitch"], [60.0, 61.5, 62.0])


def test_pipeline_finds_the_right_song(catalog):
    songs, _, db = catalog
    matcher = Matcher(SongStore(db), CFG)
    rng = np.random.default_rng(5)
    correct = total = 0
    for s in songs:
        for _ in range(2):
            hum, _ = simulate_hum(rng, s, CFG.sr)
            out = matcher.match(analyse_query(hum, CFG).pitch)
            total += 1
            correct += bool(out.hits) and out.hits[0].id == s.id
    assert correct / total >= 0.8, f"{correct}/{total}"


def test_api_match_contract(catalog):
    songs, _, db = catalog
    client = TestClient(create_app(db_path=db))
    rng = np.random.default_rng(22)
    for k in (1, 3, 6):
        hum, _ = simulate_hum(rng, songs[k], CFG.sr)
        r = client.post("/api/match-melody", files={"file": ("hum.wav", wav_bytes(hum), "audio/wav")})
        assert r.status_code == 200
        body = r.json()
        assert body["status"] in ("success", "ambiguous")
        assert songs[k].id in [x["id"] for x in body["results"]]          # right song is in the list
        first = body["results"][0]
        assert set(first) == {"id", "confidence", "title", "artist", "youtube_url"}   # V1 contract
        assert 0 < first["confidence"] <= 100
        assert isinstance(body["ai_insights"], str) and body["ai_insights"]
        assert body["analysis"]["voiced_steps"] > 15 and body["analysis"]["duration_s"] > 2


def test_api_extra_fields_are_additive_and_consistent(catalog):
    """`details` and `analysis.pitch_contour` are extra fields for the web UI. They must not change
    `results` (pinned by test_api_match_contract) and must agree with it."""
    songs, _, db = catalog
    hum, _ = simulate_hum(np.random.default_rng(5), songs[2], CFG.sr)
    body = TestClient(create_app(db_path=db)).post(
        "/api/match-melody", files={"file": ("hum.wav", wav_bytes(hum), "audio/wav")}).json()
    assert [d["id"] for d in body["details"]] == [r["id"] for r in body["results"]]
    for d, r in zip(body["details"], body["results"]):
        assert set(d) == {"id", "cost", "key_shift", "tempo_scale"}
        assert d["cost"] >= 0 and d["tempo_scale"] in CFG.scales
        # confidence is derived from cost, so the two must agree
        assert r["confidence"] == pytest.approx(100 * np.exp(-(d["cost"] / CFG.conf_tau) ** 2), abs=0.06)
    a = body["analysis"]
    assert len(a["pitch_contour"]) == a["voiced_steps"]
    assert a["pitch_min_midi"] - 1 <= np.median(a["pitch_contour"]) <= a["pitch_max_midi"] + 1


def test_api_rejected_hum_lists_low_confidence_candidates(catalog):
    """When the best cost is above max_cost, `results` stays [] (V1 no-match contract) and the
    closest songs are listed in `candidates`, ranked as the matcher ranked them, with their numbers."""
    songs, _, db = catalog
    strict = Config(max_cost=0.0)                     # every hum is rejected
    hum, _ = simulate_hum(np.random.default_rng(5), songs[2], CFG.sr)
    body = TestClient(create_app(db_path=db, cfg=strict)).post(
        "/api/match-melody", files={"file": ("hum.wav", wav_bytes(hum), "audio/wav")}).json()
    assert body["status"] == "no_match" and body["reason"] == "cost_above_max"
    assert body["results"] == [] and body["details"] == []
    cands = body["candidates"]
    assert 1 <= len(cands) <= 5
    for c in cands:
        assert set(c) == {"id", "confidence", "title", "artist", "youtube_url", "cost", "key_shift", "tempo_scale"}
        assert c["confidence"] == pytest.approx(100 * np.exp(-(c["cost"] / CFG.conf_tau) ** 2), abs=0.06)
    assert songs[2].id in [c["id"] for c in cands]


def test_api_confident_match_has_no_candidates(catalog):
    songs, _, db = catalog
    hum, _ = simulate_hum(np.random.default_rng(5), songs[2], CFG.sr)
    body = TestClient(create_app(db_path=db)).post(
        "/api/match-melody", files={"file": ("hum.wav", wav_bytes(hum), "audio/wav")}).json()
    assert body["results"] and body["candidates"] == []


def test_api_no_match_has_empty_details(catalog):
    _, _, db = catalog
    body = TestClient(create_app(db_path=db)).post(
        "/api/match-melody", files={"file": ("x.wav", wav_bytes(np.zeros(CFG.sr * 4)), "audio/wav")}).json()
    assert body["status"] == "no_match" and body["results"] == [] and body["details"] == []
    assert body["candidates"] == []                   # silence: nothing to rank at all
    assert body["analysis"]["pitch_contour"] == []


def test_information_poor_hum_is_flagged_ambiguous(catalog):
    """Regression: this 9-note hum ends in six repeats of one note. Several songs fit it almost
    equally, so the API must say 'ambiguous' and still list the right song, not claim a winner."""
    songs, _, db = catalog
    hum, _ = simulate_hum(np.random.default_rng(21), songs[4], CFG.sr)
    client = TestClient(create_app(db_path=db))
    r = client.post("/api/match-melody", files={"file": ("hum.wav", wav_bytes(hum), "audio/wav")})
    body = r.json()
    assert body["status"] == "ambiguous"
    assert songs[4].id in [x["id"] for x in body["results"][:3]]
    assert "equally well" in body["ai_insights"]


def test_api_rejects_silence_and_noise(catalog):
    _, _, db = catalog
    client = TestClient(create_app(db_path=db))
    for sig in (np.zeros(CFG.sr * 4), np.random.default_rng(0).normal(0, 0.3, CFG.sr * 4)):
        r = client.post("/api/match-melody", files={"file": ("x.wav", wav_bytes(sig), "audio/wav")})
        assert r.status_code == 200
        assert r.json()["results"] == [] and r.json()["status"] == "no_match"


def test_api_bad_upload_is_400(catalog):
    _, _, db = catalog
    client = TestClient(create_app(db_path=db))
    r = client.post("/api/match-melody", files={"file": ("x.bin", b"not audio at all", "audio/wav")})
    assert r.status_code == 400


def test_api_health_and_catalog(catalog):
    _, _, db = catalog
    client = TestClient(create_app(db_path=db))
    assert client.get("/api/health").json() == {"status": "ok", "songs": 10}
    assert len(client.get("/api/catalog").json()["songs"]) == 10


def test_out_of_catalogue_hums_are_mostly_rejected(catalog):
    _, outsiders, db = catalog
    matcher = Matcher(SongStore(db), CFG)
    rng = np.random.default_rng(8)
    accepted = 0
    for s in outsiders:
        hum, _ = simulate_hum(rng, s, CFG.sr)
        accepted += matcher.match(analyse_query(hum, CFG).pitch).accepted
    assert accepted <= 3, f"{accepted}/8 out-of-catalogue hums were accepted"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
def test_api_decodes_compressed_browser_style_audio(catalog, tmp_path):
    songs, _, db = catalog
    hum, _ = simulate_hum(np.random.default_rng(21), songs[4], CFG.sr)
    wav_path, out_path = tmp_path / "h.wav", tmp_path / "h.webm"
    wav_path.write_bytes(wav_bytes(hum))
    enc = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav_path), "-c:a", "libopus",
                          str(out_path)], capture_output=True)
    if enc.returncode != 0:
        pytest.skip("this ffmpeg cannot encode webm/opus")
    client = TestClient(create_app(db_path=db))
    plain = client.post("/api/match-melody", files={"file": ("h.wav", wav_bytes(hum), "audio/wav")}).json()
    comp = client.post("/api/match-melody", files={"file": ("rec.webm", out_path.read_bytes(), "audio/webm")})
    assert comp.status_code == 200
    comp = comp.json()
    assert songs[4].id in [x["id"] for x in comp["results"]]
    # lossy compression must not change the extracted melody much
    assert abs(comp["analysis"]["voiced_steps"] - plain["analysis"]["voiced_steps"]) <= 5
