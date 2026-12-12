# MelodyMatch V2 - terminal commands

Copy-paste commands to set up, start and test the project. Commands are for **Windows PowerShell**;
a Git Bash / macOS / Linux version follows wherever the syntax differs.

The project has two parts that run in **two terminals**:

| Part | Folder | Port | Open in browser |
|---|---|---|---|
| Backend API (Python, FastAPI) | repository root | 8000 | http://127.0.0.1:8000/docs |
| Web app (V1 design, React + Vite) | `web/` | 5173 | **http://localhost:5173** ← the app |
| Minimal test UI (optional) | `frontend/` | 5174 | http://localhost:5174 |

**Fastest start (demo data):** do step 1 once, then step 3 (Terminal 1) and step 3b (Terminal 2).

---

## 0. Get the code and go to the project folder (every new terminal)

```powershell
git clone https://github.com/sameera-7-hash/MelodyMatch-V2.git   # once
cd MelodyMatch-V2
```
Every command below runs from this folder (the repository root) unless it says `cd web`.

## 1. One-time setup

```powershell
python -m venv .venv                  # optional: isolated environment
.\.venv\Scripts\Activate.ps1          # optional (bash: source .venv/Scripts/activate)
pip install -r requirements.txt
pip install sounddevice               # optional: only for recording hums from the microphone
cd web; npm install; cd ..   # web app dependencies (tested on Node.js 24)
```
ffmpeg is only needed for non-WAV audio (webm/ogg/mp3/m4a). Check with `ffmpeg -version`.
The web app's own microphone recordings are sent as WAV, so they do not need ffmpeg.

## 2. Check that everything works

```powershell
python -m pytest -q
```

---

## 3. Start the server with DEMO data (synthetic songs, no setup needed)

**Terminal 1 - build the demo catalogue (once), then start the server:**
```powershell
python -m scripts.demo_synthetic
$env:MM2_DB = "data/demo.db"
python -m uvicorn mm2.api:create_app --factory --host 127.0.0.1 --port 8000
```
bash: `python -m scripts.demo_synthetic && MM2_DB=data/demo.db python -m uvicorn mm2.api:create_app --factory --host 127.0.0.1 --port 8000`

Leave this terminal open. Stop the server with **Ctrl+C**.

**Terminal 2 - try it:**
```powershell
curl.exe http://127.0.0.1:8000/api/health
curl.exe -F "file=@data/demo/hum_00.wav" http://127.0.0.1:8000/api/match-melody
Get-Content data/demo/answers.json    # which song each demo hum really is
```
(In PowerShell type `curl.exe`, not `curl`: plain `curl` is a different PowerShell command.)

Or open http://127.0.0.1:8000/docs, choose `POST /api/match-melody`, then *Try it out*, and upload a WAV.

## 3b. Start the web app (frontend)

**Terminal 2** (keep the backend from step 3 or 4 running in Terminal 1):
```powershell
cd web
npm run dev
```
Open **http://localhost:5173**. Press the microphone and hum (allow the microphone), or use
*Upload audio* with a clip under 20 seconds, e.g. `data\demo\hum_00.wav`.
The page calls the backend at `http://127.0.0.1:8000` directly; the backend's CORS setting allows
`http://localhost:5173`. Keep the web app on port 5173 (if Vite says the port is busy, see
Troubleshooting) or add the other address to `MM2_CORS_ORIGINS`.
Backend on another address? `$env:VITE_API_URL = "http://127.0.0.1:9000"; npm run dev`

Production build (one self-contained `dist/index.html`):
```powershell
$env:VITE_API_URL = "https://your-backend.example"   # where the built app should call the API
npm run build
```
(The API must then allow the site's origin; see *Allowing a frontend (CORS)* below.)

Optional minimal test UI: `cd frontend; npm install; npm run dev`,
then open http://localhost:5174 (it forwards `/api` to port 8000 itself, so it needs no CORS setting).

---

## 4. Start the server with YOUR songs

1. Put song audio in `data/audio/` (e.g. `data/audio/song_001.wav`). This folder is not in git:
   song audio is copyrighted, so only the pitch lines in `data/melody.db` are committed.
2. Copy the example catalogue and fill in one row per song:
   ```powershell
   Copy-Item data/catalog.example.csv data/catalog.csv
   notepad data/catalog.csv
   ```
   Columns: `id,title,artist,youtube_url,file`. `file` is relative to `--audio-dir`
   (the example row `audio/song_001.wav` works with `--audio-dir data`).
3. Build the catalogue (safe to re-run; songs already ingested are skipped):
   ```powershell
   python -m scripts.ingest --catalog data/catalog.csv --audio-dir data --db data/melody.db
   ```
4. Start the server (`data/melody.db` is the default, so MM2_DB is not needed):
   ```powershell
   Remove-Item Env:MM2_DB -ErrorAction SilentlyContinue   # in case the demo DB was set earlier
   python -m uvicorn mm2.api:create_app --factory --host 127.0.0.1 --port 8000
   ```

### 4b. Songs straight from YouTube (what `data/melody.db` holds now)

`data/catalog_youtube.csv` lists the current 10 songs. To add one, add a row
(`id,title,artist,youtube_url`) and run the same command again; songs already in the database
are skipped. Each song's audio is downloaded, turned into its pitch line, and deleted.
```powershell
pip install "yt-dlp[default]"      # once; needs Node.js installed (YouTube answers 403 without it)
python -m scripts.ingest_youtube --catalog data/catalog_youtube.csv --db data/melody.db
```
Then restart the server as in step 4.

---

## 5. Measure accuracy on REAL hums

```powershell
python -m scripts.record_hums --list-catalog                                   # ids you can label
python -m scripts.record_hums --song-id song_001 --import C:\path\to\hum.m4a --singer me
python -m scripts.record_hums --song-id song_001 --record 12 --singer me        # microphone, 12 s
python -m scripts.record_hums --song-id ooc_birthday --out-of-catalog --import hb.wav   # song NOT in catalogue
python -m eval.run_real_eval                                                   # -> eval/results/real_results.md
```
Hums go to `data/hums/`, labels to `data/hums/labels.csv`. Add `--db data/demo.db` to label against
the demo catalogue instead.

## 6. Synthetic evaluation (simulated hums, NOT real accuracy)

```powershell
python -m eval.run_eval --songs 60 --queries 3 --negatives 15 --seed 42        # -> eval/results/synthetic_results.md
```

---

## Allowing a frontend (CORS)

`http://localhost:5173` and `http://127.0.0.1:5173` (Vite dev server) are allowed by default. To add more:
```powershell
$env:MM2_CORS_ORIGINS = "http://localhost:3000,https://my-site.example"
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Web app says it cannot reach the backend | Start the backend (step 3 or 4) in another terminal, then search again |
| `Port 5173 is already in use` | An old `npm run dev` is still running: close it, or `netstat -ano \| findstr :5173` and `Stop-Process -Id <PID>` |
| Microphone button does nothing / permission denied | Allow the microphone in the browser address bar. It only works on `localhost` or HTTPS |
| `[Errno 10048]` / port 8000 already in use | Another server is running. Stop it with Ctrl+C, or use `--port 8001` |
| Find what is using port 8000 | `netstat -ano \| findstr :8000`, then `Stop-Process -Id <PID>` |
| `/api/health` shows `"songs": 0` | Wrong DB. Check `$env:MM2_DB`, or run step 3 or 4 first |
| `not a WAV file and ffmpeg is not installed` | Upload WAV, or install ffmpeg and add it to PATH |
| `Activate.ps1 cannot be loaded` | `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
