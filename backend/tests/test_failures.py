"""Failure-path tests: corrupt media, render errors, cancellation, interrupted workers."""
import subprocess
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app import jobs as J
from app.ai.planner import base_plan
from app.engine.ff import CancelledError, FFmpegError, probe, run_ffmpeg
from app.engine.render import RenderInputs, render
from tests.test_unit_planner import ANALYSIS


def test_probe_rejects_non_video(tmp_path):
    bad = tmp_path / "fake.mp4"
    bad.write_bytes(b"definitely not a video" * 50)
    with pytest.raises(Exception):
        probe(bad)


def test_render_with_corrupt_source_fails_loudly(tmp_path):
    bad = tmp_path / "src.mp4"
    bad.write_bytes(b"\x00" * 4096)
    plan = base_plan(ANALYSIS)
    plan.music.enabled = plan.sfx.enabled = plan.outro.enabled = plan.intro.enabled = False
    with pytest.raises((FFmpegError, RuntimeError)):
        render(RenderInputs(source=bad, analysis=ANALYSIS, plan=plan, workdir=tmp_path, on_progress=lambda p, s: None, should_cancel=lambda: False))


def test_ffmpeg_cancel_kills_process(tmp_path):
    out = tmp_path / "o.mp4"
    calls = {"n": 0}

    def cancel():
        calls["n"] += 1
        return calls["n"] > 2

    with pytest.raises(CancelledError):
        run_ffmpeg(["-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30", "-t", "120", "-c:v", "libx264", "-preset", "slow", str(out)],
                   duration=120, on_progress=lambda p: None, should_cancel=cancel)
    assert not subprocess.run(["pgrep", "-f", str(out)], capture_output=True).stdout, "ffmpeg child must be killed"


class FakeDB:
    def __init__(self):
        self.commits = 0

    def get(self, model, pid):
        return SimpleNamespace(status="analyzing", error=None)

    def commit(self):
        self.commits += 1


def test_interrupted_job_marked_failed_and_retryable(monkeypatch):
    monkeypatch.setattr(J, "_cancel_requested", lambda jid: False)
    old = datetime.now(timezone.utc) - timedelta(minutes=10)
    job = SimpleNamespace(id="j1", status="running", heartbeat_at=old, kind="render", project_id="p", error=None, finished_at=None, stage="Rendering")
    fresh = SimpleNamespace(id="j2", status="running", heartbeat_at=datetime.now(timezone.utc), kind="render", project_id="p", error=None, finished_at=None, stage="x")
    db = FakeDB()
    J.mark_stale(db, [job, fresh])
    assert job.status == "failed" and "Interrupted" in job.error and "Retry" in job.error
    assert fresh.status == "running", "healthy jobs must not be touched"


def test_canceled_job_whose_worker_died_becomes_canceled(monkeypatch):
    monkeypatch.setattr(J, "_cancel_requested", lambda jid: True)
    job = SimpleNamespace(id="j1", status="running", heartbeat_at=datetime.now(timezone.utc) - timedelta(seconds=60), kind="render",
                          project_id="p", error=None, finished_at=None, stage="Canceling…")
    J.mark_stale(FakeDB(), [job])
    assert job.status == "canceled"


def test_upload_token_is_not_a_session_token():
    from app.security import create_session_token, create_upload_token, decode_session_token, decode_upload_token
    up, sess = create_upload_token("u1"), create_session_token("u1")
    assert decode_upload_token(up) == "u1" and decode_session_token(up) is None, "upload token must not log you in"
    assert decode_session_token(sess) == "u1" and decode_upload_token(sess) is None
    assert decode_upload_token(up + "x") is None
