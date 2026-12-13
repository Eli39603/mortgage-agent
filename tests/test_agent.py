"""Tests for the agent loop (agent.py) with a fake model — no API key, no network.

These test OUR code (the loop), not the model (lesson 8: tests vs. evaluation set).
The fake returns scripted responses in the OpenAI chat-completions shape.
"""

import json
from types import SimpleNamespace

import openai
import pytest

import agent
import tools


def tool_call(name, args, call_id="c1", raw_args=None):
    return SimpleNamespace(
        id=call_id, type="function",
        function=SimpleNamespace(name=name, arguments=raw_args if raw_args is not None else json.dumps(args)),
    )


def reply(content=None, calls=None):
    msg = SimpleNamespace(role="assistant", content=content, tool_calls=calls or None)
    return SimpleNamespace(choices=[SimpleNamespace(message=msg, finish_reason="stop")])


class FakeClient:
    """Spy + stub: returns scripted replies in order and records every request."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.requests.append(kwargs)
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def history(text="שאלה"):
    return [{"role": "user", "content": text}]


def make_error(cls):
    err = cls.__new__(cls)
    Exception.__init__(err, "simulated")
    return err


# ---------- normal ----------

def test_answer_without_tools():
    fake = FakeClient([reply("שלום")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert r["answer"] == "שלום"
    assert r["steps"] == []
    assert r["error"] is None


def test_tool_call_then_answer_records_step():
    fake = FakeClient([reply(calls=[tool_call("get_client_profile", {"client_id": 104})]),
                       reply("הלקוח נמצא")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert r["answer"] == "הלקוח נמצא"
    assert r["model_calls"] == 2
    assert r["steps"][0]["tool"] == "get_client_profile"
    assert r["steps"][0]["args"] == {"client_id": 104}
    assert r["steps"][0]["result"]["net_income"] == 14000


def test_tool_result_is_sent_back_to_model():
    fake = FakeClient([reply(calls=[tool_call("get_client_profile", {"client_id": 104}, "abc")]),
                       reply("ok")])
    agent.run_agent(history(), client=fake, model="m")
    second = fake.requests[1]["messages"]
    tool_msg = next(m for m in second if m.get("role") == "tool")
    assert tool_msg["tool_call_id"] == "abc"
    assert json.loads(tool_msg["content"])["client_id"] == 104


def test_gemini_thought_signature_is_sent_back():
    call = tool_call("get_client_profile", {"client_id": 104}, "abc")
    call.extra_content = {"google": {"thought_signature": "sig"}}
    fake = FakeClient([reply(calls=[call]), reply("ok")])
    agent.run_agent(history(), client=fake, model="m")
    sent = next(m for m in fake.requests[1]["messages"] if m.get("tool_calls"))
    assert sent["tool_calls"][0]["extra_content"] == {"google": {"thought_signature": "sig"}}


def test_request_has_system_prompt_tools_and_model():
    fake = FakeClient([reply("x")])
    agent.run_agent(history(), client=fake, model="my-model")
    req = fake.requests[0]
    assert req["model"] == "my-model"
    assert req["messages"][0]["role"] == "system"
    assert {t["function"]["name"] for t in req["tools"]} == {
        "get_client_profile", "project_income", "build_mix", "save_proposal"}


# ---------- boundary ----------

def test_max_steps_stops_the_loop():
    calls = [reply(calls=[tool_call("get_client_profile", {"client_id": 104}, f"c{i}")])
             for i in range(agent.MAX_STEPS + 2)]
    fake = FakeClient(calls)
    r = agent.run_agent(history(), client=fake, model="m")
    assert len(fake.requests) == agent.MAX_STEPS
    assert r["error"] == "max_steps"
    assert r["answer"]  # friendly text, not empty


# ---------- empty / missing ----------

def test_empty_model_answer_gets_friendly_text():
    fake = FakeClient([reply("")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert r["answer"]


def test_missing_api_key_is_friendly_error(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    r = agent.run_agent(history(), client=None, model="m")
    assert r["error"] == "no_api_key"
    assert "Traceback" not in r["answer"]


# ---------- invalid ----------

def test_bad_json_arguments_become_observation():
    fake = FakeClient([reply(calls=[tool_call("build_mix", None, raw_args="{not json")]),
                       reply("סליחה")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert "invalid JSON" in r["steps"][0]["result"]["error"]
    assert r["answer"] == "סליחה"


def test_unknown_tool_becomes_observation():
    fake = FakeClient([reply(calls=[tool_call("delete_all", {})]), reply("לא קיים")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert "unknown tool" in r["steps"][0]["result"]["error"]


def test_wrong_argument_names_become_observation():
    fake = FakeClient([reply(calls=[tool_call("get_client_profile", {"id": 104})]), reply("x")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert "wrong arguments" in r["steps"][0]["result"]["error"]


@pytest.mark.parametrize("cls, code", [
    (openai.RateLimitError, "rate_limit"),
    (openai.APIConnectionError, "provider"),
    (openai.AuthenticationError, "auth"),
])
def test_provider_errors_are_friendly(cls, code):
    fake = FakeClient([make_error(cls)])
    r = agent.run_agent(history(), client=fake, model="m")
    assert r["error"] == code
    assert r["answer"] and "Traceback" not in r["answer"]


# ---------- business rule: write action needs confirmation ----------

def test_save_proposal_is_not_executed_without_confirmation(tmp_path, monkeypatch):
    for name in ("clients.csv", "tracks.csv", "income_growth.csv"):
        (tmp_path / name).write_bytes((tools.DATA_DIR / name).read_bytes())
    (tmp_path / "proposals.csv").write_text(
        "client_id,alternative,advisor_note,recommended,saved_at\n", encoding="utf-8")
    monkeypatch.setattr(tools, "DATA_DIR", tmp_path)

    args = {"client_id": 104, "alternative": "balanced", "advisor_note": "יציבות"}
    fake = FakeClient([reply(calls=[tool_call("save_proposal", args)])])
    r = agent.run_agent(history(), client=fake, model="m")

    assert r["pending_action"] == {"tool": "save_proposal", "args": args}
    assert (tmp_path / "proposals.csv").read_text(encoding="utf-8").count("\n") == 1  # header only

    assert "לא הוצג ניתוח" in agent.execute_pending(r["pending_action"])["error"]  # nothing saved
    saved = agent.execute_pending(r["pending_action"], tools.build_mix(104))
    assert saved["saved"] is True
    assert (tmp_path / "proposals.csv").read_text(encoding="utf-8").count("\n") == 2


def test_execute_pending_rejects_other_tools():
    assert "not a confirmable" in agent.execute_pending({"tool": "build_mix", "args": {"client_id": 104}})["error"]


# ---------- fallback between models (app only) ----------

class ByModelClient:
    """Fake client whose behaviour depends on the requested model."""

    def __init__(self, behaviour):
        self.behaviour = behaviour   # model -> exception class or reply text
        self.models = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kwargs):
        self.models.append(kwargs["model"])
        b = self.behaviour[kwargs["model"]]
        if isinstance(b, type):
            raise make_error(b)
        return reply(b)


def test_fallback_skips_rate_limited_model():
    first, second, *_ = agent.MODELS
    fake = ByModelClient({first: openai.RateLimitError, second: "תשובה"})
    r = agent.run_agent(history(), client=fake, model=first, fallback=True)
    assert r["answer"] == "תשובה" and r["error"] is None
    assert r["model"] == second and r["skipped"] == [first]
    assert r["model_calls"] == 2


def test_no_fallback_by_default_keeps_the_model_under_test():
    first, *_ = agent.MODELS
    fake = ByModelClient({first: openai.RateLimitError})
    r = agent.run_agent(history(), client=fake, model=first)
    assert r["error"] == "rate_limit" and r["model"] is None
    assert fake.models == [first]


def test_fallback_all_models_limited_is_friendly():
    fake = ByModelClient({m: openai.RateLimitError for m in agent.MODELS})
    r = agent.run_agent(history(), client=fake, model=next(iter(agent.MODELS)), fallback=True)
    assert r["error"] == "rate_limit" and r["model"] is None
    assert fake.models == list(agent.MODELS)
    assert "Traceback" not in r["answer"]


def test_fallback_on_provider_error_too():
    first, second, *_ = agent.MODELS
    fake = ByModelClient({first: openai.APIConnectionError, second: "תשובה"})
    r = agent.run_agent(history(), client=fake, model=first, fallback=True)
    assert r["model"] == second


def test_fallback_skips_provider_without_key(monkeypatch):
    gemini = next(m for m, p in agent.MODELS.items() if p == "google")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    r = agent.run_agent(history(), model=gemini, fallback=True)
    assert r["error"] == "no_api_key" and r["model"] is None
    assert agent.make_client(gemini) is None


def test_make_client_uses_the_models_provider(monkeypatch):
    gemini = next(m for m, p in agent.MODELS.items() if p == "google")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    assert "googleapis.com" in str(agent.make_client(gemini).base_url)


def test_last_analysis_picks_the_latest_mix_of_that_client():
    old, new, other = ({"client_id": 104, "years": 18}, {"client_id": 104, "years": 25},
                       {"client_id": 117})
    steps = [{"tool": "build_mix", "args": {}, "result": old},
             {"tool": "build_mix", "args": {}, "result": new},
             {"tool": "build_mix", "args": {}, "result": other},
             {"tool": "build_mix", "args": {}, "result": {"error": "x"}}]
    assert agent.last_analysis(steps, 104) is new
    assert agent.last_analysis(steps, 999) is None


def test_recommendation_mismatch_is_caught_in_code():
    mix = tools.build_mix(104)  # recommends flexible
    steps = [{"tool": "build_mix", "args": {}, "result": mix}]
    assert agent.recommendation_mismatch("המלצה: גמישה. כי...", steps) is None
    assert agent.recommendation_mismatch("המלצה: **שמרנית**", steps) == "גמישה"
    assert agent.recommendation_mismatch("המלצה: שמרנית", []) is None  # nothing to compare


# ---------- follow-up questions get the earlier numbers ----------

def test_follow_up_gets_earlier_tool_results_in_system_prompt():
    mix = tools.build_mix(143)
    earlier = [{"tool": "build_mix", "args": {"client_id": 143}, "result": mix},
               {"tool": "build_mix", "args": {"client_id": 999}, "result": {"error": "x"}}]
    fake = FakeClient([reply("תשובה")])
    agent.run_agent(history("ולמה?"), client=fake, model="m", earlier_steps=earlier)
    system = fake.requests[0]["messages"][0]["content"]
    assert "## Earlier tool results" in system
    assert str(mix["alternatives"][1]["payment_now"]) in system


def test_no_earlier_section_without_results():
    fake = FakeClient([reply("תשובה")])
    agent.run_agent(history(), client=fake, model="m")
    assert "## Earlier tool results" not in fake.requests[0]["messages"][0]["content"]


def test_name_lookup_with_several_matches_returns_candidates_to_the_model():
    first = tools._read_csv("clients.csv")[0]["full_name"].split()[0]
    fake = FakeClient([reply(calls=[tool_call("get_client_profile", {"full_name": first})]),
                       reply("למי התכוונת?")])
    r = agent.run_agent(history(), client=fake, model="m")
    result = r["steps"][0]["result"]
    assert result["error"].startswith("clarify") and len(result["candidates"]) > 1
    assert r["answer"] == "למי התכוונת?"


# ---------- unknown occupation: suggest a field, then use it after the advisor confirms ----------

def test_unknown_occupation_suggest_then_build_with_confirmed_field():
    # turn 1: the income tool asks to clarify and lists the known fields
    fake = FakeClient([reply(calls=[tool_call("project_income", {"client_id": 120})]),
                       reply("העיסוק לא בטבלה. נראה שהוא קרוב למהנדס/ת תוכנה. לחשב לפי זה?")])
    r1 = agent.run_agent(history("נתח את לקוח 120"), client=fake, model="m")
    first = r1["steps"][0]["result"]
    assert first.get("clarify") is True and first["known_occupations"]
    # turn 2: the advisor confirms, the model passes the confirmed field to build_mix
    fake = FakeClient([reply(calls=[tool_call("build_mix", {"client_id": 120, "occupation": "software_engineer"})]),
                       reply("חישבתי לפי מהנדס/ת תוכנה")])
    r2 = agent.run_agent(history("כן"), client=fake, model="m")
    mix = r2["steps"][0]["result"]
    assert "error" not in mix and mix["occupation"] == "software_engineer"


def test_occupation_parameter_is_in_both_tool_schemas():
    props = {t["function"]["name"]: t["function"]["parameters"]["properties"] for t in agent.TOOL_SCHEMAS}
    assert "occupation" in props["project_income"] and "occupation" in props["build_mix"]
