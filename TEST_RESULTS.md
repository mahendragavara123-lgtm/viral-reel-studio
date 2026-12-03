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
