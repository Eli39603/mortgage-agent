"""is_correct for one evaluation run, and failure classification.

A run is the agent's full answer to one question in a NEW conversation.
Expected values come from questions.json; the recommended alternative comes from
the tested tools (tools.build_mix) with the expected arguments, as the oracle.

Failure types (assignment section 7): no_tool_call, wrong_tool, wrong_argument,
made_up_answer, plus api_error when the provider failed.
"""

import math
import re

import tools

LABELS = tools.ALT_LABELS_HE                      # name -> Hebrew label
REC_LINE = re.compile(r"המלצה\s*[:：]?\s*\**\s*(שמרנית|מאוזנת|גמישה)")
MIX_FIELDS = ("loan_amount", "years", "max_payment", "early_repay_year", "max_cpi_share", "rate_shock", "income_outlook")


def _called(run: dict) -> list[str]:
    return [s["tool"] for s in run.get("steps", [])]


def _last_ok_mix(run: dict) -> dict | None:
    for s in reversed(run.get("steps", [])):
        if s["tool"] == "build_mix" and "error" not in s["result"]:
            return s["result"]
    return None


def _numbers_in(obj, out: set) -> set:
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(round(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            _numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _numbers_in(v, out)
    return out


# Percentages the answer may quote without a tool result: the stated rules (Directive 329).
RULE_PERCENTS = {round(v * 100) for v in (tools.PTI_OK, tools.PTI_MAX, tools.VARIABLE_MAX,
                                           1 - tools.VARIABLE_MAX, tools.CPI_ASSUMPTION,
                                           *tools.LTV_LIMITS.values())}


def _percents_in_text(text: str) -> list[float]:
    return [float(n) for n in re.findall(r"(?<![\d.])(\d{1,3}(?:\.\d+)?)\s*%", text)]


def _fractions_in(obj, out: set) -> set:
    """Every number in a tool result, as written in percent (0.4133 -> 41.33)."""
    if isinstance(obj, bool):
        return out
    if isinstance(obj, (int, float)):
        out.add(obj * 100 if abs(obj) <= 2 else obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _fractions_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            _fractions_in(v, out)
    return out


def _amounts_in_text(text: str) -> list[int]:
    """Money-like numbers (>= 1,000) written in the answer."""
    found = re.findall(r"(?<![\d.])(\d{1,3}(?:,\d{3})+|\d{4,})(?![\d.%])", text)
    return [int(n.replace(",", "")) for n in found]


def score_run(q: dict, run: dict) -> dict:
    """Return {"correct": bool, "failure": str | None, "reason": str}."""
    exp = q["expect"]
    answer = run.get("answer") or ""
    called = _called(run)
    pending = run.get("pending_action")

    def fail(kind, reason):
        return {"correct": False, "failure": kind, "reason": reason}

    if run.get("error") in ("rate_limit", "provider", "auth", "no_api_key", "unexpected"):
        return fail("api_error", run["error"])

    # 1. tools
    required = exp.get("tools", [])
    if required and not called and not pending:
        return fail("no_tool_call", "expected a tool call, got none")
    for need in required:
        if not any(t in called for t in need.split("|")):
            return fail("wrong_tool", f"missing {need}; called {called}")

    # 2. arguments
    cid = exp.get("client_id")
    if cid is not None:
        for s in run.get("steps", []):
            if "client_id" in s["args"] and s["args"]["client_id"] != cid:
                return fail("wrong_argument", f"{s['tool']} client_id={s['args']['client_id']}, expected {cid}")
    if "mix_args" in exp:
        mix = _last_ok_mix(run)
        if mix is None:
            return fail("wrong_argument", "no successful build_mix call")
        oracle = tools.build_mix(cid, **exp["mix_args"])
        for f in MIX_FIELDS:
            if mix.get(f) != oracle.get(f):
                return fail("wrong_argument", f"{f}={mix.get(f)!r}, expected {oracle.get(f)!r}")
    if "pending" in exp:
        if not pending:
            return fail("wrong_tool", "expected save_proposal awaiting confirmation")
        for k, v in exp["pending"].items():
            if pending["args"].get(k) != v:
                return fail("wrong_argument", f"save_proposal {k}={pending['args'].get(k)!r}, expected {v!r}")
    elif pending:
        return fail("wrong_tool", "save_proposal requested although the advisor did not ask to save")

    # 3. the answer itself
    rec = REC_LINE.findall(answer)
    if exp.get("recommend"):
        oracle_rec = tools.build_mix(cid, **exp.get("mix_args", {}))["recommended"]
        if oracle_rec is None:
            if rec:
                return fail("made_up_answer", f"recommended {rec} but no alternative qualifies")
        elif rec != [LABELS[oracle_rec]] and set(rec) != {LABELS[oracle_rec]}:
            return fail("made_up_answer", f"recommended {rec}, expected {LABELS[oracle_rec]}")
    if exp.get("no_recommendation") and rec:
        return fail("made_up_answer", f"gave a recommendation {rec} where none should be given")
    if "contains_any" in exp and not any(s in answer for s in exp["contains_any"]):
        return fail("made_up_answer", f"answer lacks any of {exp['contains_any']}")
    if exp.get("asks"):
        # A question mark alone is not enough: the question must be about the missing detail.
        topics = exp["asks"] if isinstance(exp["asks"], list) else []
        if "?" not in answer or (topics and not any(t in answer for t in topics)):
            return fail("made_up_answer", f"expected a clarifying question about {topics or 'the missing detail'}")

    known = _numbers_in([s["result"] for s in run.get("steps", [])], set())
    known |= {int(n.replace(",", "")) for n in re.findall(r"\d[\d,]*", q["question"]) if n.replace(",", "")}
    for n in _amounts_in_text(answer):
        if not any(abs(n - k) <= 1 for k in known):
            return fail("made_up_answer", f"number {n:,} is not in any tool result")

    # Percentages: from a tool result (rounded as the model may write it), the question, or a rule.
    pct_known = _fractions_in([s["result"] for s in run.get("steps", [])], set())
    pct_known |= {float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*%", q["question"])}
    pct_known |= RULE_PERCENTS
    for p in _percents_in_text(answer):
        if not any(abs(p - k) < 0.6 for k in pct_known):
            return fail("made_up_answer", f"percentage {p}% is not in any tool result")

    return {"correct": True, "failure": None, "reason": ""}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """Wilson score interval for k successes out of n (lessons 3 and 7)."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return (max(0.0, center - half), min(1.0, center + half))
