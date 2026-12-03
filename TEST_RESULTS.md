# Test results

Recorded 2026-12-03 on the development container (Linux x86_64, 4 vCPU, CPU-only, FFmpeg 6.1, Python 3.13 / Node 22).
Test video: 20.3 s, 1280×720, spoken English with pauses.

## 1. End-to-end — production Docker images behind the Next.js proxy

`vrs-backend` image (API + separate worker container) + `vrs-web` image, PostgreSQL 16, Redis 7.
Run through the web container's `/api` proxy, the same path the browser uses:
`API_URL=http://localhost:3100 pytest tests/test_e2e_api.py -v` → **11 passed in 111 s**

| # | Test | Covers |
|---|---|---|
| 1 | test_01_upload_mp4 | Upload, ffprobe validation, duration/resolution detection |
| 2–3 | test_02_03_instruction_and_plan | Instruction → analysis job → plan (captions, music, SFX, pause removal, zooms, transitions), thumbnails, assistant reply |
| 4 | test_04_subtitles_from_speech | Whisper transcription with word timestamps |
| 5–6 | test_05_06_render_with_effects | Render job, stepped real progress, 1080×1920 output, captions/music/SFX engines |
| 7 | test_07_preview_supports_range | HTTP 206 Range preview; tampered signature → 403 |
| 8 | test_08_download_mp4 | Attachment download, ffprobe of the file (1080×1920, audio) |
| 9–10 | test_09_10_followup_new_version | "Bigger yellow captions, 8 seconds" → plan v2, new render v2, v1 kept |
| 11 | test_11_persistence_after_reload | New login sees project, plan versions, chat and renders |
| — | test_invalid_files_rejected | .exe → 415, fake .mp4 → 422, empty → 400 |
| — | test_auth_and_csrf | Anonymous 401, cookie mutation without client header 403, cross-user 404 |
| — | test_cancel_and_retry_render | Cancel mid-render (FFmpeg killed, status `canceled`) → retry → succeeded |

Also run against the dev processes (uvicorn + worker): 11 passed.
Extra: a 60 MB / 1080p upload through the web proxy → 200, probed 25.0 s 1920×1080.

## 2. Unit + failure-path tests (offline)

`pytest tests/test_unit_planner.py tests/test_failures.py -v`

```
tests/test_unit_planner.py::test_unknown_operation_rejected PASSED
tests/test_unit_planner.py::test_invalid_args_rejected PASSED
tests/test_unit_planner.py::test_apply_captions_and_target PASSED
tests/test_unit_planner.py::test_trim_outside_video_is_clamped PASSED
tests/test_unit_planner.py::test_rules_followups PASSED
tests/test_unit_planner.py::test_rules_full_reel_request PASSED
tests/test_unit_planner.py::test_rules_unknown_request_is_reported_not_faked PASSED
tests/test_unit_planner.py::test_brand_request_without_brand_is_explained PASSED
tests/test_unit_planner.py::test_llm_ops_validated_and_bad_ones_dropped PASSED
tests/test_unit_planner.py::test_llm_failure_falls_back_to_rules_and_says_so PASSED
tests/test_unit_planner.py::test_missing_api_key_reports_rules PASSED
tests/test_unit_planner.py::test_timeline_silence_removal_and_target PASSED
tests/test_unit_planner.py::test_timeline_frame_quantised PASSED
tests/test_unit_planner.py::test_everything_trimmed_raises_clear_error PASSED
tests/test_unit_planner.py::test_captions_follow_cuts PASSED
tests/test_unit_planner.py::test_plan_schema_rejects_bad_values PASSED
tests/test_failures.py::test_probe_rejects_non_video PASSED
tests/test_failures.py::test_render_with_corrupt_source_fails_loudly PASSED
tests/test_failures.py::test_ffmpeg_cancel_kills_process PASSED
tests/test_failures.py::test_interrupted_job_marked_failed_and_retryable PASSED
tests/test_failures.py::test_canceled_job_whose_worker_died_becomes_canceled PASSED
============================== 21 passed in 3.61s ==============================
```

Includes: unknown/injected AI operations rejected, invalid args rejected, LLM error → rule fallback with a visible note, missing API key reported, corrupt media and corrupt render source fail loudly, FFmpeg cancel kills the process, worker crash → job marked failed and retryable.

Anthropic provider exercised against a local Messages-API stand-in (no key available): request uses `claude-opus-5-5` with JSON-schema structured output, falls back cleanly when the fallback beta is rejected, valid ops applied, `rm_rf` op rejected.

## 3. Render feature matrix (engine, real FFmpeg output)

| Variant | Output | Duration | Verified |
|---|---|---|---|
| v1 | 1080×1920 | 13.27 s | fade/dissolve/whip/zoom/slide/light-leak transitions, zoom-in/out/punch-in/pan/shake, karaoke captions, progress bar, pause removal |
| v1b | 1080×1920 | 18.80 s | wipe/circle/blur transitions, word-by-word captions, middle position, background box |
| v2 | 1920×1080 | 18.27 s | YouTube landscape, blur-pad fit, logo overlay, HyperFrames "kinetic" intro, warm grade, 1.25× speed |
| v3 | 1080×1080 | 17.30 s | Square letterbox, voiceover (espeak-ng fallback, reported in notes), uploaded music, B&W grade, fade captions, trim + cut range |
| v4 | 1080×1920 | 10.47 s | Target length 10 s, generated energetic score, 5 SFX kinds (impact, pop, riser, swoosh, whoosh), HyperFrames "step" outro, vintage grade |
| v5 | 1080×1920 | 20.30 s | TikTok preset, lo-fi score, cool grade, mixed-case captions |

Plus the full reel run inside the production image with **network disabled**: analysis 11 s, render 55 s → 17.2 s 1080×1920, HyperFrames intro + outro, 33 caption events, 5 SFX, cinematic score.
All five generated music styles (cinematic, upbeat, lofi, ambient, energetic) render.

## 4. Browser (Playwright, Chromium, production Next.js build)

Sign-up → dashboard → upload (real progress) → instruction → live analysis progress → storyboard → Generate Reel → live render progress → playback → chat follow-up → auto-render v2 → every dashboard section at 1440 px and mobile 390 px. **0 console errors.**

Bugs found and fixed by these runs: cancel left jobs stuck in `running` (RQ killed the work-horse before bookkeeping); editor crashed when analysis finished (newer Chromium returns a Promise from `scrollIntoView`, which React treated as an effect cleanup); mobile logo gradient blank (duplicate SVG id inside hidden sidebar).

## Not verified here

- **Edge TTS** (Microsoft endpoint blocked by this sandbox's network policy) — the espeak-ng fallback was verified.
- **Live LLM calls** — no API key available; the rule parser was used for e2e, and the Anthropic path was verified against a stand-in.
- **S3/R2 storage** — code path present; tested with local storage only (no bucket credentials).
- **A public deployment** — no hosting account access (see README → Deploying).

## 5. Vercel-style split deployment (added later)

Website and API on different origins, as on Vercel + Render: website `http://localhost:3000` (production Next.js build, `/api` rewrite), API `http://localhost:8000` with `PUBLIC_API_BASE=http://localhost:8000` and `CORS_ORIGINS=http://localhost:3000`.

- `pytest tests/test_e2e_api.py` through the website → **12 passed** (the 11 above + `test_direct_upload_with_upload_token`: an upload-only token, no cookies → 200; the same token → 401 on `/api/projects` and on `/api/media/upload-token`; a bad token → rejected).
- `pytest tests/test_unit_planner.py tests/test_failures.py` → **22 passed** (adds: an upload token is not accepted as a session, and vice versa).
- CORS preflight: allowed origin → 200, unknown origin → 400.
- Browser (Playwright): full flow, 0 console errors. Network log: `POST :3000/api/media/upload-token` → **`POST :8000/api/media/upload`** (the file went directly to the API) → video playback `GET :8000/api/files/…`.
- Worker memory, measured: the largest process peaked at about **1.3 GB** during analysis + a 1080p render with HyperFrames cards → Render `standard` (2 GB) is sufficient.

## 6. Hugging Face Space container (free deployment option) — S3 storage

Built `deploy/huggingface/Dockerfile` and ran it like Hugging Face does (uid 1000, port 7860, Redis + worker + API in one
container) against a fresh empty Postgres database and an S3-compatible server (moto) standing in for Cloudflare R2.

| Check | Result |
|---|---|
| Every `S3Storage` method (put, size, exists, Range read → 206, download, presigned URL with filename, delete) | pass |
| Full e2e suite against the backend in S3 mode (dev processes) | 12/12 pass; 23 objects in S3, 0 files on local disk |
| Full e2e suite against the Hugging Face container | 12/12 pass, 0 errors in logs |
| Job queued during a container restart (queue wiped) | re-queued at worker start and succeeded |
| Port 6379 already taken by another Redis | container refuses to start with a clear FATAL message |
| Unit + failure tests | 22/22 pass |

Bug found and fixed by this run: the RQ worker forks per job and the child reused the parent's pooled Postgres
connection (`prepared statement "_pg3_0" already exists`). `app/db.py` now disposes inherited connections after fork.

## 7. Laptop deployment (`deploy/laptop`) — engine on your own computer + Cloudflare quick tunnel

Ran `deploy/laptop/docker-compose.yml` (init, postgres, redis, api, worker) from empty volumes. The tunnel itself can't
connect from the build sandbox, so it is verified on the user's computer.

| Check | Result |
|---|---|
| Full e2e suite against the stack | 12/12 pass, 0 errors in logs |
| Secret key generated on first start, sessions survive an API restart | pass |
| Engine picks up a new tunnel address from `/shared/public_url` without restarting | pass |
| Shared folder is read-only inside the API container | pass |
| `tunnel_sync.py` loop: syncs the first address, re-syncs when it changes, never re-syncs an unchanged one | pass (fake tunnel) |
| Vercel project fields the helper uses (name, GitHub `repoId`, `productionBranch`) | read from the real API: present |
| Writing `BACKEND_URL` + triggering the redeploy on Vercel | not run from the sandbox; runs on the user's computer, and the sync log reports success or the exact error |

Change from this run: the backend image now bakes in the Whisper model (`/app/models/whisper-small`), so the first
job never waits for or fails on a 500 MB download.
