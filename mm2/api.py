"""FastAPI service. Run with:   uvicorn mm2.api:create_app --factory --port 8000

POST /api/match-melody keeps the V1 response contract the React client already reads
(`results[]` with id/confidence/title/artist/youtube_url, and `ai_insights`), and adds
`status`, `reason` and a real `analysis` block (duration, voiced ratio, pitch range, and the
hum's pitch line `pitch_contour`) that replaces the DEMO placeholders in the V1 UI.
`details[]` (same order as `results[]`) gives the measured numbers behind each result:
alignment `cost` (semitones/step), `key_shift` (semitones) and `tempo_scale`.
`candidates[]` is filled only when the hum was rejected (cost above max_cost): the closest songs,
ranked, with the same fields plus those numbers, for the UI to show as low-confidence matches.
`ai_insights` keeps its V1 name but is template text built from those numbers, not an AI model.

status = "success"   : candidates returned, one clear winner
         "ambiguous" : candidates returned, but the top two are too close to call
         "no_match"  : results == [] (the UI already treats an empty list as "no match")
"""
import os
from typing import Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from .config import Config
from .dsp.io import AudioDecodeError, load_audio_bytes
from .pipeline import Matcher, analyse_query
from .store import SongStore


def _insight(outcome) -> str:
    if not outcome.hits:
        return {"empty_catalog": "The catalogue is empty.",
                "too_short": "The recording has too little voiced melody. Hum for at least 3 seconds."
                }.get(outcome.reason, "")
    best = outcome.hits[0]
    if not outcome.accepted:
        return (f"No confident match. Closest was '{best.title}' with alignment cost "
                f"{best.cost:.2f} semitones/step (limit {Config().max_cost:.2f}).")
    if outcome.ambiguous:
        return (f"Several songs fit about equally well (top two scores differ by only "
                f"{outcome.margin:.2f}). Try humming a longer or more distinctive part.")
    text = (f"Best alignment: '{best.title}', cost {best.cost:.2f} semitones/step, "
            f"query tempo scale x{best.scale:.2f}.")
    if len(outcome.hits) > 1:
        text += f" Runner-up cost {outcome.hits[1].cost:.2f}."
    return text


def create_app(db_path: Optional[str] = None, cfg: Optional[Config] = None,
               use_coarse: bool = False) -> FastAPI:
    cfg = cfg or Config()
    store = SongStore(db_path or os.environ.get("MM2_DB", "data/melody.db"))
    matcher = Matcher(store, cfg, use_coarse=use_coarse)

    app = FastAPI(title="MelodyMatch V2")
    origins = ["http://localhost:5173", "http://127.0.0.1:5173"]
    extra = os.environ.get("MM2_CORS_ORIGINS", "")
    origins += [o.strip() for o in extra.split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"])

    @app.get("/api/health")
    def health():
        return {"status": "ok", "songs": store.count()}

    @app.get("/api/catalog")
    def catalog():
        return {"songs": [{"id": s["id"], "title": s["title"], "artist": s["artist"],
                           "youtube_url": s["youtube_url"]} for s in store.all_songs()]}

    @app.post("/api/match-melody")
    def match_melody(file: UploadFile = File(...)):
        data = file.file.read()
        try:
            audio = load_audio_bytes(data, cfg.sr)
        except AudioDecodeError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
        analysis = analyse_query(audio, cfg)
        outcome = matcher.match(analysis.pitch)
        results, details, candidates = [], [], []
        if outcome.accepted:
            results = [{"id": h.id, "confidence": round(h.confidence, 1), "title": h.title,
                        "artist": h.artist, "youtube_url": h.youtube_url} for h in outcome.hits]
            # Extra, additive: the measured numbers behind each result, same order as `results`.
            details = [{"id": h.id, "cost": round(h.cost, 3), "key_shift": round(h.shift, 2),
                        "tempo_scale": h.scale} for h in outcome.hits]
        elif outcome.hits:
            # Rejected (cost above max_cost): `results` stays [] so V1 clients still see "no match",
            # but the closest songs are listed, in ranking order, for the UI to show as low confidence.
            candidates = [{"id": h.id, "confidence": round(h.confidence, 1), "title": h.title,
                           "artist": h.artist, "youtube_url": h.youtube_url, "cost": round(h.cost, 3),
                           "key_shift": round(h.shift, 2), "tempo_scale": h.scale} for h in outcome.hits]
        status = "no_match" if not outcome.accepted else ("ambiguous" if outcome.ambiguous else "success")
        return {
            "status": status,
            "reason": outcome.reason,
            "results": results,
            "details": details,
            "candidates": candidates,
            "ai_insights": _insight(outcome),
            "analysis": {"duration_s": round(analysis.duration_s, 2),
                         "voiced_ratio": round(analysis.voiced_ratio, 3),
                         "pitch_min_midi": analysis.pitch_min, "pitch_max_midi": analysis.pitch_max,
                         "voiced_steps": int(len(analysis.pitch)),
                         # voiced pitch line, MIDI semitones, cfg.match_fps values per second
                         "pitch_contour": [round(float(p), 2) for p in analysis.pitch]},
        }

    return app
