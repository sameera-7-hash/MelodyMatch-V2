# MelodyMatch frontend

Frontend for MelodyMatch: hum, whistle, or sing a melody and find the song.

Built with React + Vite. Originally the V1 frontend; it now runs on the **MelodyMatch V2 engine**
(the repository root, one folder up), which matches melodies with explicit signal processing (YIN pitch tracking
and dynamic time warping). No AI service is called.

## Run

```powershell
# Terminal 1: the V2 backend (see ../README-COMMANDS.md), from the repository root
cd ..
python -m scripts.demo_synthetic            # once: 20-song demo catalogue
$env:MM2_DB = "data/demo.db"
python -m uvicorn mm2.api:create_app --factory --host 127.0.0.1 --port 8000

# Terminal 2: this app, from the repository root
cd web
npm install                                 # once
npm run dev                                 # http://localhost:5173
```

The app calls `VITE_API_URL` (default `http://127.0.0.1:8000`). The backend allows
`http://localhost:5173` through CORS; other origins go in its `MM2_CORS_ORIGINS` setting.

## What it uses from the API

`POST /api/match-melody` (multipart field `file`, sent as a WAV recorded in the browser):

- `status`, `reason`: success / ambiguous / no_match, and why
- `results[]`: id, confidence (a 0–100 match score, not a probability), title, artist, youtube_url
- `details[]`: per result, the alignment `cost`, `key_shift` and `tempo_scale` ("Why this match?")
- `analysis`: duration, pitched time, pitch range and the hum's `pitch_contour` ("Your melody")
- `ai_insights`: the matcher's explanation text (the field keeps its V1 name; it is not AI output)
