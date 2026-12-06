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
    assert "error" in r["steps"][0]["result"]
    assert r["answer"] == "סליחה"


def test_unknown_tool_becomes_observation():
    fake = FakeClient([reply(calls=[tool_call("delete_all", {})]), reply("לא קיים")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert "error" in r["steps"][0]["result"]


def test_wrong_argument_names_become_observation():
    fake = FakeClient([reply(calls=[tool_call("get_client_profile", {"id": 104})]), reply("x")])
    r = agent.run_agent(history(), client=fake, model="m")
    assert "error" in r["steps"][0]["result"]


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

    saved = agent.execute_pending(r["pending_action"])
    assert saved["saved"] is True
    assert (tmp_path / "proposals.csv").read_text(encoding="utf-8").count("\n") == 2


def test_execute_pending_rejects_other_tools():
    assert "error" in agent.execute_pending({"tool": "build_mix", "args": {"client_id": 104}})
