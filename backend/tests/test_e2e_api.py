"""End-to-end API tests against a running stack (API + worker + Postgres + Redis).

Run:  API_URL=http://localhost:8000 E2E_VIDEO=/path/to/talking.mp4 pytest tests/test_e2e_api.py -v -s
The video should contain speech (captions are verified against the transcript).
"""
import os
import subprocess
import tempfile
import time
import uuid
from pathlib import Path

import httpx
import pytest

API = os.environ.get("API_URL", "http://localhost:8000")
VIDEO = os.environ.get("E2E_VIDEO")
pytestmark = pytest.mark.skipif(not VIDEO, reason="set E2E_VIDEO to a speech video to run e2e tests")
H = {"X-VRS-Client": "web"}
STATE: dict = {}


def client() -> httpx.Client:
    if "client" not in STATE:
        c = httpx.Client(base_url=API, headers=H, timeout=120)
        email = f"e2e-{uuid.uuid4().hex[:8]}@example.com"
        r = c.post("/api/auth/signup", json={"email": email, "password": "correct-horse-1", "name": "E2E"})
        assert r.status_code == 200, r.text
        STATE["client"], STATE["email"] = c, email
    return STATE["client"]


def wait_job(c: httpx.Client, jid: str, timeout: float = 900) -> dict:
    t0, seen = time.time(), set()
    while time.time() - t0 < timeout:
        j = c.get(f"/api/jobs/{jid}").json()
        seen.add(round(j["progress"], 1))
        if j["status"] in ("succeeded", "failed", "canceled"):
            j["_progress_seen"] = sorted(seen)
            return j
        time.sleep(1.5)
    raise TimeoutError(jid)


def ffprobe(path: Path) -> str:
    return subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "compact", str(path)],
                          capture_output=True, text=True).stdout


def test_01_upload_mp4():
    c = client()
    with open(VIDEO, "rb") as f:
        r = c.post("/api/media/upload", files={"file": ("talk.mp4", f, "video/mp4")}, data={"kind": "video"})
    assert r.status_code == 200, r.text
    a = r.json()
    assert a["duration"] > 1 and a["width"] and a["height"]
    STATE["asset"] = a


def test_02_03_instruction_and_plan():
    c = client()
    r = c.post("/api/projects", json={"source_asset_id": STATE["asset"]["id"], "name": "E2E reel",
                                      "instruction": "Make this video into a professional Instagram Reel. Add animated captions, cinematic transitions, "
                                                     "background music, sound effects, zoom effects, remove unnecessary pauses, improve pacing, and make the final result engaging."})
    assert r.status_code == 200, r.text
    p = r.json()
    STATE["pid"] = p["id"]
    analyze = next(j for j in p["jobs"] if j["kind"] == "analyze")
    j = wait_job(c, analyze["id"])
    assert j["status"] == "succeeded", j
    p = c.get(f"/api/projects/{p['id']}").json()
    assert p["status"] == "ready"
    plan = p["plan"]
    assert plan["output_preset"] == "instagram_reel"
    assert plan["captions"]["enabled"] and plan["music"]["enabled"] and plan["sfx"]["enabled"] and plan["remove_silence"]
    assert any(s["effect"] != "none" for s in plan["segments"]) and any(s["transition_in"] != "none" for s in plan["segments"])
    assert len(p["analysis"]["segments"]) >= 1 and all(s.get("thumbnail_asset_id") for s in p["analysis"]["segments"])
    assert p["messages"][-1]["role"] == "assistant"
    STATE["project"] = p


def test_04_subtitles_from_speech():
    p = STATE["project"]
    a = p["analysis"]
    assert a["transcription_status"] == "ok", a.get("transcription_error")
    assert a["has_speech"] and len(a["transcript_text"].split()) >= 5


def test_05_06_render_with_effects():
    c = client()
    r = c.post(f"/api/projects/{STATE['pid']}/render", json={})
    assert r.status_code == 200, r.text
    j = wait_job(c, r.json()["id"])
    assert j["status"] == "succeeded", j.get("error")
    assert len(j["_progress_seen"]) >= 3, "progress should advance in steps"
    out = j["output"]
    assert out["width"] == 1080 and out["height"] == 1920 and out["duration"] > 2
    engines = out["meta"]["engines"]
    assert "captions" in engines and "music" in engines and "sfx" in engines
    STATE["render1"] = j


def test_07_preview_supports_range():
    url = STATE["render1"]["output"]["url"]
    r = httpx.get(API + url if url.startswith("/") else url, headers={"Range": "bytes=0-1023"})
    assert r.status_code == 206 and len(r.content) == 1024
    assert r.headers["content-type"].startswith("video/mp4")
    if "sig=" in url:  # our own HMAC-signed link (local storage); S3/R2 presigned links are verified by the provider
        bad = url.replace("sig=", "sig=0")
        assert httpx.get(API + bad if bad.startswith("/") else bad).status_code == 403


def test_08_download_mp4():
    url = STATE["render1"]["output"]["download_url"]
    with httpx.stream("GET", API + url if url.startswith("/") else url) as r:
        assert r.status_code == 200
        assert "attachment" in r.headers["content-disposition"]
        f = Path(tempfile.mkdtemp()) / "out.mp4"
        with open(f, "wb") as fh:
            for chunk in r.iter_bytes():
                fh.write(chunk)
    info = ffprobe(f)
    assert "width=1080|height=1920" in info and "codec_type=audio" in info


def test_09_10_followup_new_version():
    c = client()
    r = c.post(f"/api/projects/{STATE['pid']}/chat", json={"message": "Make the captions bigger and change caption colour to yellow. Make it 8 seconds.", "render": True})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["plan"]["captions"]["primary_color"] == "#FFE14D"
    assert body["plan"]["captions"]["size"] > STATE["project"]["plan"]["captions"]["size"]
    assert body["plan"]["target_duration"] == 8
    assert body["job"], body["message"]
    j = wait_job(c, body["job"]["id"])
    assert j["status"] == "succeeded", j.get("error")
    assert j["version"] == STATE["render1"]["version"] + 1
    assert j["output"]["duration"] <= 8 + 2.6 + 0.5  # body ≤ target, plus outro card
    renders = c.get("/api/jobs", params={"project_id": STATE["pid"]}).json()
    assert {x["version"] for x in renders if x["status"] == "succeeded"} >= {1, 2}, "earlier version must be kept"


def test_11_persistence_after_reload():
    c2 = httpx.Client(base_url=API, headers=H, timeout=60)
    r = c2.post("/api/auth/login", json={"email": STATE["email"], "password": "correct-horse-1"})
    assert r.status_code == 200
    p = c2.get(f"/api/projects/{STATE['pid']}").json()
    assert p["name"] == "E2E reel" and p["plan_version"] >= 2
    assert len([m for m in p["messages"] if m["role"] == "user"]) >= 2
    assert p["renders"] >= 2


def test_direct_upload_with_upload_token():
    """Frontend-on-another-host path (e.g. Vercel): browser gets an upload-only token, then posts the file
    straight to the API with no cookies. The token must not work for anything else."""
    c = client()
    t = c.post("/api/media/upload-token").json()
    url = t["upload_url"] if t["upload_url"].startswith("http") else API + t["upload_url"]
    bare = httpx.Client(timeout=120)  # no cookies, no client header
    with open(VIDEO, "rb") as f:
        r = bare.post(url, files={"file": ("direct.mp4", f, "video/mp4")}, data={"kind": "video"}, headers={"Authorization": f"Bearer {t['token']}"})
    assert r.status_code == 200, r.text
    assert r.json()["duration"] > 1
    auth = {"Authorization": f"Bearer {t['token']}"}
    assert bare.get(API + "/api/projects", headers=auth).status_code == 401
    assert bare.post(API + "/api/media/upload-token", headers=auth).status_code == 401
    r = bare.post(url, files={"file": ("x.mp4", b"0", "video/mp4")}, data={"kind": "video"}, headers={"Authorization": "Bearer nope"})
    assert r.status_code in (401, 403)


def test_invalid_files_rejected():
    c = client()
    r = c.post("/api/media/upload", files={"file": ("x.exe", b"MZ....", "application/octet-stream")}, data={"kind": "video"})
    assert r.status_code == 415
    r = c.post("/api/media/upload", files={"file": ("fake.mp4", b"this is not a video" * 100, "video/mp4")}, data={"kind": "video"})
    assert r.status_code == 422
    r = c.post("/api/media/upload", files={"file": ("empty.mp4", b"", "video/mp4")}, data={"kind": "video"})
    assert r.status_code == 400


def test_auth_and_csrf():
    anon = httpx.Client(base_url=API, timeout=30)
    assert anon.get("/api/projects").status_code == 401
    c = client()
    # cookie-authenticated mutation without the client header is rejected (CSRF protection)
    r = httpx.post(API + "/api/projects", json={}, cookies=c.cookies)
    assert r.status_code == 403
    other = httpx.Client(base_url=API, headers=H, timeout=30)
    other.post("/api/auth/signup", json={"email": f"o-{uuid.uuid4().hex[:6]}@example.com", "password": "another-pass-1"})
    assert other.get(f"/api/projects/{STATE['pid']}").status_code == 404, "users must not see each other's projects"


def test_cancel_and_retry_render():
    c = client()
    j = c.post(f"/api/projects/{STATE['pid']}/render", json={}).json()
    for _ in range(40):
        s = c.get(f"/api/jobs/{j['id']}").json()
        if s["status"] == "running" and s["progress"] > 0.02:
            break
        time.sleep(0.5)
    r = c.post(f"/api/jobs/{j['id']}/cancel")
    assert r.status_code == 200
    s = wait_job(c, j["id"], 120)
    assert s["status"] == "canceled"
    r = c.post(f"/api/jobs/{j['id']}/retry")
    assert r.status_code == 200
    s = wait_job(c, j["id"])
    assert s["status"] == "succeeded", s.get("error")
