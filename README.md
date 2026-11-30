# VOICE EXCHANGE

A multimodal AI marketplace for underutilised resources. Speak, type, upload photos or a short video, and AI turns it into listings, matches, bundles and negotiated proposals.

## Run it

```powershell
# Backend (http://127.0.0.1:8000, API docs at /docs)
cd backend
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy ..\.env.example ..\.env        # optional: add GEMINI_API_KEY
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000

# Frontend (http://localhost:5173)
cd frontend
npm install
npm run dev
```

The database seeds itself on first start (65 listings, 11 demo users, 90 days of synthetic demand). Rebuild it any time with `python -m app.seed --reset` from `backend/`.

Use Chrome or Edge for voice input (Web Speech API). Other browsers fall back to typing.

## Run with Docker Compose

Requirements: Docker Desktop (on Windows, with the WSL 2 backend) and git. Start Docker Desktop and wait for "Engine running" first.

```powershell
git clone https://github.com/SouvikMaverick/voice-exchange.git
cd voice-exchange
docker compose up --build -d
# optional: copy .env.example .env, set GEMINI_API_KEY, then run the command again
```

Open http://localhost:8080. The API is served from the same address under `/api` (for example http://localhost:8080/api/health).

Useful commands:

```powershell
docker compose ps                # container status
docker compose logs -f backend   # backend logs
docker compose down              # stop, keep data
docker compose down -v           # stop and delete the database and uploads
```

Notes:

- The app starts without a `.env` file. Without `GEMINI_API_KEY`, it uses rule-based English and Hindi parsing. To enable Gemini, create a `.env` file next to `docker-compose.yml` with your own key, then run `docker compose up --build -d` again:

  ```
  GEMINI_API_KEY=your-key-here
  ```

  Get a key from [Google AI Studio](https://aistudio.google.com/app/apikey). The `.env` file is git-ignored and read at runtime; it is never copied into the images. If a key is ever shared or committed, revoke it and create a new one.
- The first start creates a fresh database and seeds the demo data into the `app-data` volume.
- The Docker setup uses port 8080. Local development uses 5173 (frontend) and 8000 (backend).
- After pulling new code, rebuild with `docker compose up --build -d`.

### Environment variables

Put overrides in `.env` (copied from `.env.example`). Every variable is optional. Defaults come from `backend/app/config.py`. The frontend has no build-time variables.

| Variable | Default | What it does |
|---|---|---|
| `GEMINI_API_KEY` | empty | Enables Gemini. Empty means rule-based parsing only. |
| `GEMINI_MODEL` | `gemini-3.1-flash-lite` | Gemini model name. |
| `AI_TIMEOUT_SECONDS` | `15` | Timeout for each Gemini request. |
| `AI_HEDGE_SECONDS` | `3` | If a Gemini request is still running after this many seconds, a duplicate is sent and the faster reply wins. The threshold is multiplied by 3 when images are attached. |
| `AI_MAX_RETRIES` | `1` | Retries on Gemini responses with status 429, 500, 502, 503 or 504. |
| `USE_GEMINI_LIVE` | `true` | Reported as `gemini_live_enabled` in `/api/health`. Does not change behaviour. |
| `NATURALIZE_REPLIES` | `true` | Gemini rewrites templated replies into natural speech. Numbers are verified. Needs `GEMINI_API_KEY`. |
| `NEGOTIATION_LLM_MESSAGES` | `false` | Gemini phrases each negotiation message. Slower. Needs `GEMINI_API_KEY`. |
| `DEMO_REVEAL_BOUNDS` | `true` | Shows both parties' private price limits in the negotiation room. |
| `MAX_IMAGE_MB` | `8` | Maximum size per photo. |
| `MAX_VIDEO_MB` | `60` | Maximum size per video. |
| `MAX_VIDEO_SECONDS` | `60` | Maximum video length. |
| `MAX_IMAGES_PER_LISTING` | `8` | Maximum photos per listing. |
| `SUPPORTED_LANGUAGES` | `en,hi` | Language codes reported in `/api/health`. |

Docker Compose sets these in `docker-compose.yml`. Compose values take precedence over `.env`, so changing them in `.env` has no effect in Docker:

| Variable | Value in Docker | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:////data/voice_exchange.db` | Lives in the `app-data` volume. |
| `UPLOAD_DIR` | `/data/uploads` | Lives in the `app-data` volume. |
| `CORS_ORIGINS` | `http://localhost:8080` | Allowed browser origin. Local development uses the `.env` default. |

## AI modes

- **With `GEMINI_API_KEY`**: Gemini parses speech/text, describes photos and video frames, and phrases negotiation messages.
- **Without a key**: rule-based English/Hindi parsing still drives listing drafts, search, bundles and negotiation. Photos and video are stored and shown but not analysed, and the UI says so.

Business rules never depend on the LLM: prices, negotiation limits, bundle totals and publishing are enforced in backend code.

## Demo script (≈5 minutes)

The home screen is a single conversation. Tap the mic once for a hands-free voice conversation (it listens, replies aloud, then listens again), or type. Attach photos or a video with the paperclip. Everything else (dashboard and the classic pages) is behind the grid icon in the header. Use the user dropdown to switch between demo users.

1. **Provider listing** (Priya Nair): say "I have a commercial kitchen in Koramangala. It's free after 3 PM, ₹1,500 per day" while attaching kitchen photos and a short video. The assistant describes what it sees, asks for the missing end time, then asks "publish?". Say "yes".
2. **Buyer** (Arjun Mehta): say "I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000". It builds a bundle from real listings (₹38,000 for 10 days) and asks before sending enquiries. Say "yes".
3. **Negotiation**: say "Negotiate the Spice Route kitchen, my max is ₹15,000". The agents settle within the limits (asking ₹18,000, seller minimum ₹14,000) and ask for your approval. Say "approve", then use the "Continue as Spice Route Kitchens" button, ask "anything waiting for my approval?" and say "yes". Only then is it confirmed.
4. **Invisible Inventory** (Priya Nair): ask "what capacity of mine is sitting idle?" The unused 3 PM to 8 PM kitchen window becomes a draft listing you can publish by voice.
5. **Future Demand Radar**: ask "where is demand growing for commercial kitchens?" Data is synthetic and labelled as such.

Hindi works too, for example "मुझे कोरमंगला में रसोई चाहिए". Every binding action (publish, send enquiries, approve) waits for an explicit yes or a button tap.

To interrupt a spoken reply, tap the mic, press Esc, or start typing. With headphones on, enable the headphones toggle in the header to simply talk over the assistant (without headphones the mic would hear the assistant itself).

## Notes and limits

- Seed images are generated placeholders labelled "SAMPLE". No seed video is shipped; upload your own MP4/WebM (max 60 s, 60 MB).
- No FFmpeg is required. Video frames are captured in the browser; MP4 duration is read from the file header.
- Authentication is a demo user switcher (`X-User-Id` header). Not for production.
- Media is stored under `backend/uploads` behind a `LocalStorage` abstraction (`app/services/media.py`) that can be swapped for cloud storage.
- Bundle prices are normalised to per-day rates and multiplied by the rental period.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
```
