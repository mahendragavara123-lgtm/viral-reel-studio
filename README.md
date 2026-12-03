# Viral Reel Studio — AI Video Editing Automation

Upload raw footage, describe the edit in plain language, review the AI's editing plan and storyboard, then click **Generate Reel**. A background worker cuts, captions, scores and renders a real MP4 with FFmpeg. Follow-up chat ("make the captions bigger and yellow", "make it 30 seconds", "add my logo") edits the existing plan and renders a new version, and every earlier version is kept.

```
Browser ──► Next.js 15 (web)  ──/api proxy──►  FastAPI (api) ──► PostgreSQL (projects, plans, jobs, chat)
                                                   │    └──────► Redis (RQ queue, cancel flags, rate limits)
                                                   ▼
                                     RQ worker: ffprobe / Whisper / FFmpeg / HyperFrames / TTS
                                                   ▼
                                     Storage: local disk or S3/R2 (signed, expiring, Range-capable URLs)
```

## What it does

| Area | Implemented |
|---|---|
| **Upload** | Drag & drop with real XHR progress + cancel, client and server validation (MP4/MOV/WebM/MKV/M4V/AVI/3GP; 1 GB; 20 min), ffprobe-verified duration/resolution/rotation |
| **Analysis** (worker) | Scene cuts (FFmpeg scene score), pauses at 4 loudness levels, speech transcription with word timestamps (faster-whisper), scene segmentation, highlight scoring, hook detection, thumbnails, browser-safe preview proxy |
| **AI planner** | Natural language → *validated edit operations* (20 ops, pydantic-checked). Providers: Anthropic (default `claude-opus-5-5`), OpenAI-compatible, Ollama, or a deterministic built-in rule parser when no key is set. The AI never produces shell commands or FFmpeg arguments. |
| **Storyboard** | Per scene: thumbnail, source/output times, description, keep/drop, effect, transition, caption override, sound effect, speed, audio suggestion. Fully editable, saved as plan versions with revert. |
| **Render engine** | Trim, cuts, pause removal, target length (snaps to word ends), speed, crop / blurred-background / letterbox (never stretched), zoom-in/out, punch-in (alternating on jump cuts), pans, shake, 9 transitions (xfade + audio crossfade), 8 colour grades, word-level animated ASS captions (pop, karaoke, word-by-word, fade), logo overlay, progress bar, HyperFrames intro/outro cards (FFmpeg fallback), generated royalty-free music with sidechain ducking, synthesized SFX timed to cuts, voiceover (Edge TTS → espeak-ng fallback), loudness normalisation to −14 LUFS, H.264/AAC + faststart |
| **Formats** | Instagram Reel, YouTube Shorts, TikTok (1080×1920), YouTube (1920×1080), Square (1080×1080) |
| **Jobs** | Real progress from FFmpeg `-progress` + stage weights, cancel (kills FFmpeg), retry, heartbeat + automatic recovery of jobs interrupted by a worker crash, per-user concurrency limit, render history |
| **Brand styles** | Multiple saved styles (colours, caption look, transitions, effects intensity, grade, logo, intro/outro, music, SFX, pace, your own reference files); one default auto-applied to new projects; "use my brand style" in chat |
| **Templates** | 6 templates (operation bundles) — start a project from one or apply to an existing plan |
| **Security** | bcrypt passwords, httpOnly JWT session cookie, CSRF header check on unsafe methods, per-user authorization on every object, HMAC-signed expiring file URLs, upload type/size/content validation, path-traversal guard, rate limits (auth, upload, chat, render), security headers, secrets only on the server |

**Not included (on purpose):** imitating a specific creator's style. Brand styles are your own saved settings plus your own reference files. Music is generated procedurally, so it's royalty-free. Uploaded music is assumed to be licensed by you.

## Repository layout

```
backend/   FastAPI app (app/), Alembic migrations, RQ worker, engine, tests, Dockerfile
  app/ai/        ops.py (operation schema), providers.py, planner.py, rules.py, templates.py
  app/engine/    analyze.py, transcribe.py, timeline.py, render.py, captions.py, motion.py, audio_synth.py, tts.py, ff.py
  app/routers/   auth, media, projects, jobs, brand, files, system
  motion/        HyperFrames + GSAP (Node) for intro/outro cards
frontend/  Next.js 15 app router + Tailwind v4 (dashboard, editor, brand, templates, media, renders, settings)
docker-compose.yml · render.yaml · .env.example
```

## Running locally

### Option A — Docker Compose (everything)

```bash
cp .env.example .env
```

Set `SECRET_KEY` in `.env` (and optionally `ANTHROPIC_API_KEY`), then:

```bash
docker compose up --build
```

Then open http://localhost:3000. Interactive API docs are at http://localhost:8000/api/docs. The first analysis downloads the Whisper `small` model (~460 MB) into the media volume.

### Option B — Dev processes

Requires Python 3.12+, Node 22.19+, FFmpeg 6+ (with libass), PostgreSQL 14+ and Redis 6+. Optional: espeak-ng, and Chrome/Chromium for HyperFrames.

```bash
cd backend && python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt -r requirements-dev.txt
```

```bash
cd backend/motion && npm ci
```

```bash
cp .env.example backend/.env
```

Edit `backend/.env`: set `ENV=development`, `DATABASE_URL`, `REDIS_URL` and `SECRET_KEY`. Then:

```bash
cd backend && alembic upgrade head
```

```bash
cd backend && uvicorn app.main:app --reload --port 8000
```

```bash
cd backend && python -m app.worker
```

```bash
cd frontend && npm ci && BACKEND_URL=http://localhost:8000 npm run dev
```

## Configuration

Every setting is in [`.env.example`](.env.example). The important ones:

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs sessions and file URLs. **Required in production** (the app refuses to start with the default). |
| `DATABASE_URL`, `REDIS_URL` | Postgres + Redis. `postgres://` URLs from Render/Heroku/Railway are accepted. |
| `ANTHROPIC_API_KEY` *or* `OPENAI_API_KEY` *or* `OLLAMA_BASE_URL` | Natural-language planner. Without one, the built-in rule parser is used and the UI says so. |
| `STORAGE_BACKEND=s3` + `S3_*` | Required when API and worker run on different machines (S3, Cloudflare R2, MinIO). |
| `WHISPER_MODEL` | `tiny` / `base` / `small` (default) / `medium`, or a local CTranslate2 model dir. |
| `COOKIE_SECURE=true` | Behind HTTPS. |
| `BACKEND_URL` (web, **build time**) | Where the Next.js `/api` rewrite points. |

API keys are read only by the backend. The browser never receives them. `.env` files are git-ignored.

## Deploying

### Recommended: Vercel (website) + Render (API, worker, Postgres, Redis) + Cloudflare R2 (media)

Vercel only runs short serverless functions, so it hosts the **website**. The video engine (long FFmpeg/Whisper jobs, an always-on queue worker) runs on Render.

```
Browser ── pages, /api/* (small JSON) ──► Vercel (Next.js) ──rewrite──► Render: vrs-api ──► Postgres, Redis
   └──── video uploads & playback go DIRECT to vrs-api (upload-only token, signed URLs) ───┘      │
                                                                       Render: vrs-worker ◄── RQ jobs
                                                                       Cloudflare R2 ◄── all media files
```

Large files never pass through Vercel. The website asks the API for a 30-minute **upload-only token** (`POST /api/media/upload-token`), and the browser posts the file straight to the API host. That token can't be used for anything else. Playback and downloads use signed URLs on the API host.

1. **Cloudflare R2:** create a bucket and an R2 API token with Object Read & Write access. Note the bucket name, the S3 endpoint, the Access Key ID and the Secret Access Key.
2. **Render:** choose New → Blueprint and pick this repo. [`render.yaml`](render.yaml) creates `vrs-api`, `vrs-worker`, `vrs-db` and `vrs-redis`. Fill in:
   - the four `S3_*` values on both `vrs-api` and `vrs-worker`
   - optionally `ANTHROPIC_API_KEY` on both
   - `CORS_ORIGINS` on `vrs-api` (your Vercel URL; you can set it after step 3)
3. **Vercel:** choose Add New → Project and import this repo. Then:
   - set **Root Directory** to `frontend`
   - add the environment variable `BACKEND_URL` = the `vrs-api` URL (e.g. `https://vrs-api.onrender.com`)
   - click Deploy
4. Set `CORS_ORIGINS` on `vrs-api` to the exact Vercel URL (e.g. `https://viral-reel-studio.vercel.app`) and redeploy `vrs-api`.
5. Open the Vercel URL and run one full upload → render to confirm it works.

`PUBLIC_API_BASE` (the API's public URL, used for direct uploads and media links) defaults to Render's `RENDER_EXTERNAL_URL`. Set it yourself on other hosts. `BACKEND_URL` is read when Vercel **builds**, so redeploy the website after changing it.

### Free option: Vercel (website) + your own computer (engine) through a Cloudflare quick tunnel

Everything except the website runs on your computer in Docker (`deploy/laptop/`): Postgres, Redis, API, worker and a
free Cloudflare quick tunnel. A helper container reads the tunnel's (changing) address, gives it to the engine and sets
`BACKEND_URL` on Vercel + redeploys automatically. No database or storage accounts needed. Step-by-step guide:
**[deploy/laptop/LAPTOP_SETUP.md](deploy/laptop/LAPTOP_SETUP.md)**. Limits: online only while the computer is on;
95 MB per upload (Cloudflare tunnel request limit).

### Hugging Face Space (PRO, $9/month) + Neon (Postgres) + Cloudflare R2 (media)

The engine (API, render worker and its Redis queue) runs in **one** Docker container on a Hugging Face Space
(2 vCPU, 16 GB RAM). Note: Hugging Face now requires a PRO subscription for Docker Spaces on cpu-basic. Files in `deploy/huggingface/`:

| File | Purpose |
|---|---|
| `Dockerfile` | Backend image + `redis-server`, runs as uid 1000 on port 7860, bakes the Whisper model in |
| `start.sh` | Starts Redis (refuses to run if port 6379 is someone else's), migrates the DB, runs the worker in a restart loop, then the API |
| `README.md` | Space card (`sdk: docker`, `app_port: 7860`) |
| `assemble.sh` | Builds the Space repo contents from `backend/` + the files above |

Space **secrets**: `DATABASE_URL` (Neon connection string, `postgresql://…?sslmode=require` is accepted as-is),
`SECRET_KEY`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, optional `ANTHROPIC_API_KEY`.
Space **variables**: `S3_BUCKET`, `S3_ENDPOINT_URL` (`https://<account-id>.r2.cloudflarestorage.com`),
`PUBLIC_API_BASE` (`https://<user>-<space>.hf.space`), `CORS_ORIGINS` (the Vercel URL).
On Vercel set `BACKEND_URL` to the Space URL and redeploy.

Notes: the Space's disk is temporary — that's fine, all media lives in R2 and all state in Neon. The queue lives in the
container's Redis; on restart, jobs still marked *queued* are re-queued and jobs that were mid-render are marked
failed with a Retry button. Free Spaces sleep after 48 h without visits; the first request wakes them (≈1 min).

### Alternative: one Docker host

`docker compose up -d` on a single VM behind Caddy/Nginx for HTTPS runs everything, including the website. The worker needs at least **2 vCPU and 2 GB RAM**: the measured peak was about 1.3 GB, for Whisper `small` plus a 1080p render with HyperFrames cards. More CPU means faster renders.

## API

OpenAPI docs are served at `/api/docs` (Swagger) and `/api/openapi.json`. Cookie-authenticated `POST/PUT/PATCH/DELETE` requests must send `X-VRS-Client: web`. Alternatively, send `Authorization: Bearer <token>`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/auth/signup` · `/login` · `/logout` | Session cookie auth |
| GET/PATCH/DELETE | `/api/auth/me` | Profile, defaults (preset, auto-render), delete account + all data |
| POST | `/api/auth/password` | Change password |
| POST | `/api/media/upload-token` | Where to send an upload + a 30-min upload-only token (for direct-to-API uploads) |
| POST | `/api/media/upload` | multipart `file` + `kind` (video, logo, music, style_ref, image); session or upload token |
| GET/DELETE | `/api/media`, `/api/media/{id}` | Library (filter `?kind=`) |
| GET/POST | `/api/projects` | List / create (`source_asset_id`, `instruction`, `output_preset`, `brand_style_id`, `template_id`) → enqueues analysis |
| GET/PATCH/DELETE | `/api/projects/{id}` | Full project (analysis, plan, timeline, chat, jobs) / rename / delete |
| POST | `/api/projects/{id}/chat` | `{message, render}` → planner → new plan version (+ render job) |
| PUT | `/api/projects/{id}/plan` | Save an edited plan (validated) |
| POST | `/api/projects/{id}/render` | Start a render of the current plan |
| POST | `/api/projects/{id}/reanalyze` | Re-run analysis |
| GET/POST | `/api/projects/{id}/plan-versions`, `/plan-versions/revert` | Plan history |
| POST | `/api/projects/{id}/apply-template`, `/apply-brand` | Apply a template / brand style |
| GET | `/api/jobs` (`kind`, `status`, `project_id`), `/api/jobs/{id}` | Job status + progress |
| POST/DELETE | `/api/jobs/{id}/cancel`, `/retry`, `/api/jobs/{id}` | Job control |
| GET/POST/PUT/DELETE | `/api/brand-styles[/{id}]` | Brand styles |
| GET | `/api/files/{id}?exp=&sig=` | Signed media delivery with HTTP Range (S3: presigned redirect) |
| GET | `/api/health`, `/api/capabilities`, `/api/templates`, `/api/dashboard` | Status & metadata |

### Edit operations (the only thing the AI may output)

`set_output, set_trim, remove_range, clear_cuts, set_target_duration, set_silence_removal, set_captions, set_segment, set_segments_bulk, set_music, set_sfx, set_voiceover, set_logo, set_intro, set_outro, set_color_grade, set_progress_bar, set_speed, set_accent_color, apply_brand_style` (plus template bundles). Each op is parsed against a pydantic model, then applied to a copy of the plan, and the resulting plan is re-validated. Unknown ops and bad arguments are rejected and reported back to the user in chat.

## Tests

```bash
cd backend && pytest tests/test_unit_planner.py tests/test_failures.py -q
```

That's 22 offline tests: operation schema, rule parser, LLM fallback, missing key, timeline maths, corrupt media, render errors, FFmpeg cancel, interrupted jobs.

```bash
cd backend && API_URL=http://localhost:3000 E2E_VIDEO=/path/to/speech.mp4 pytest tests/test_e2e_api.py -v
```

That's 12 end-to-end tests against a running stack: upload → instruction → plan → transcription → render → Range preview → download → follow-up version → persistence, plus direct upload with an upload-only token, invalid files, auth/CSRF/isolation, and cancel → retry.

See [TEST_RESULTS.md](TEST_RESULTS.md) for the latest recorded run.

## External services, costs and limitations

| Service | Needed? | Cost |
|---|---|---|
| Anthropic API (`claude-opus-5-5`) | Optional; recommended for natural-language edits | $4 / M input tokens, $20 / M output tokens. A planning request is roughly 4–8 K input + 1–3 K output (including thinking), so about **$0.04–0.10 per instruction**. A cheaper model can be set via `ANTHROPIC_MODEL`. |
| OpenAI / Ollama | Optional alternatives | OpenAI per their pricing; Ollama is free (self-hosted) |
| Whisper (faster-whisper) | Bundled, runs on the worker CPU | Free; ~0.5–1× realtime on 2 vCPU with `small` |
| Edge TTS | Optional (voiceover) | Free, unofficial Microsoft endpoint with no SLA. Falls back to espeak-ng (robotic but offline). |
| HyperFrames + headless Chrome | Bundled | Free; falls back to FFmpeg-drawn cards if unavailable |
| Postgres / Redis / S3 / hosting | Required in production | Vercel Hobby (website): free. Render: ≈ $25 API + $25 worker (standard; $85 pro) + $7 Postgres + $10 Redis per month; R2 storage ≈ $0.015/GB-month with free egress |

**Limitations:**
- Rendering runs on CPU. A 60-second 1080×1920 reel takes roughly 1–3 minutes on 2 vCPU.
- Without an LLM key, the rule parser understands common phrasings only. It says so when it can't map a request.
- Music is procedurally generated: good beds, not chart music. You can upload your own licensed track instead.
- Captions use the speech transcript. Silent footage can use per-scene caption overrides.
- The Bebas Neue caption font is not in Debian/Ubuntu font packages. In the Docker image it falls back to the closest installed bold sans.
- One analysis per project runs at a time, and each user can have at most 3 renders in progress.
