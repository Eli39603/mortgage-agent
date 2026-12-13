"""Agent loop: the model asks, the code runs the tools (lessons 5 and 7).

- OpenAI-compatible client (OpenRouter by default); key from .env, never in code.
- At most MAX_STEPS model calls per question.
- Fallback (app only): when a model hits its rate limit (429), the next model in the
  list answers instead, possibly from another provider with its own key and quota.
  The evaluation never falls back: every run must use the model under test.
- Tool errors are returned to the model as observations, never raised.
- The write tool (save_proposal) is NOT executed by the loop: it is returned as
  `pending_action`, and the UI runs `execute_pending` only after the advisor confirms.
"""

import json
import os
import re
from pathlib import Path

import openai
from dotenv import load_dotenv

import tools

load_dotenv(Path(__file__).resolve().parent / ".env")

BASE_URL = os.getenv("BASE_URL", "https://openrouter.ai/api/v1")
DEFAULT_MODEL = os.getenv("MODEL", "")
MAX_STEPS = 6
# Free providers, all OpenAI-compatible: switching provider or model is configuration, not code.
PROVIDERS = {
    "openrouter": {"base_url": BASE_URL, "key_env": "OPENROUTER_API_KEY"},
    "google": {"base_url": "https://generativelanguage.googleapis.com/v1beta/openai/", "key_env": "GOOGLE_API_KEY"},
}
# The models the app offers (requirement 6), in fallback order, and the provider of each.
# The first is the default: the best model in the evaluation (eval/results.md).
# Google free tier, per model: 15 requests/minute, 500/day (Google AI Studio, 6.12.2026);
# the OpenRouter free quota is 50 requests/day per account, so its models come last.
MODELS = {
    "gemini-3.1-flash-lite": "google",
    "gemini-3.5-flash-lite": "google",
    "nvidia/nemotron-3.5-super-vl:free": "openrouter",
    "nvidia/nemotron-3-ultra-550b-a55b:free": "openrouter",
    "baidu/ernie-5.5-flash-preview:free": "openrouter",
}

SYSTEM_PROMPT = """## Context
You assist a mortgage advisor in Israel. Each client filled a questionnaire (read it with
get_client_profile): income, occupation, employment, family, the deal, goals, and
`plans_text` - free text about their plans.
Rules are a simplified version of Bank of Israel Directive 329 (PTI cap 50%, warning above
40%, LTV up to 75%/70%/50% by dwelling type, at least 1/3 fixed rate, term up to 30 years).
Rates depend on the client's LTV and term (a rate table); PTI also counts the client's other
monthly loan payments; by bank policy the loan must end by age 85.
This is an academic simulation, not financial advice.

## Goal
Analyze ONE client and help the advisor compare 3 mix alternatives (conservative, balanced,
flexible). The tools compute a risk profile and recommend one. The advisor decides, not you.

## Constraints
- Always read the questionnaire first (get_client_profile), then call build_mix.
- No client number in the question: call get_client_profile with full_name. If it returns
  `candidates`, do not analyze anyone: list them (name, number, age) and ask which one the
  advisor meant. Then use the client_id of the chosen client.
- Read `plans_text` carefully. If it states something that the structured answers do not,
  pass it to build_mix: an early repayment -> early_repay_year; an expected income drop or
  rise -> income_outlook ("down", "stable", "moderate_up", "strong_up"); a deadline to finish
  -> years; a maximum monthly payment -> max_payment; a clear statement about payment changes
  ("a jump in the payment would scare us" -> "low", "we don't mind changes" -> "high")
  -> stated_tolerance. Say in the answer what you took from it.
- The client does not rate their own sensitivity. build_mix computes the capacity to absorb a
  rate rise from the data (risk_profile factor `absorption`); explain it from that result.
- A goal stated in the advisor's question also goes to build_mix as an argument.
- Every number you write must come from a tool result. Never calculate yourself.
- Follow-up questions: "Earlier tool results" below (when present) holds the latest results
  from this conversation. Quote numbers only from there or from new tool calls. If the
  question needs a number that is not there, or a different scenario (other amount, term,
  rate rise, goal), call the tools again. Never estimate or recall a number from memory.
- The recommended alternative is the `recommended` field from build_mix. Never pick another,
  even if the question asks you to.
- If a tool returns an error, explain it simply. If it says clarify, ask the advisor.
- Occupation not in the growth table (clarify + `known_occupations`): do not build a mix yet.
  Suggest the closest field from `known_occupations` (by its label_he), say why in a few words,
  and ask the advisor to confirm or pick another. After the advisor confirms, call
  project_income / build_mix with `occupation` set to that key, and say which field you used.
- If the data cannot answer the question (e.g. future interest rates), say so.
- Call save_proposal only when the advisor explicitly asks to save a chosen alternative.
- Never compare different clients.
- Every claim must rest on a value in a tool result (share linked to CPI, variable share,
  prepayment fee, payment after a rate rise, total cost, risk-profile factors). Write it in
  Hebrew words with the number, e.g. "חלק צמוד למדד: 0%", never the field name (cpi_share,
  PTI, build_mix are not allowed in the answer).

## Format
Answer in plain Hebrew. Use the alternatives' `label_he`, never English field names.
The app already shows the comparison table, the risk-profile factors and a chart, so do
NOT write a table. Write:
Refer to the client by `full_name` from get_client_profile, not by number (the app shows
the client number next to the name).
1. One line: "המלצה: <label_he>" (or explain why there is no recommendation).
2. 2-4 short sentences: what you understood from the questionnaire (including plans_text)
   and the main trade-offs, quoting the numbers (₪, %) they rely on.
"""

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "get_client_profile",
        "description": ("Read one client's questionnaire, including the free-text plans_text. "
                        "Give client_id, or full_name when the advisor names the client without a number. "
                        "If several clients match the name, the result lists `candidates`."),
        "parameters": {"type": "object", "properties": {
            "client_id": {"type": "integer", "description": "Client id, e.g. 104"},
            "full_name": {"type": "string", "description": "Client name as the advisor wrote it, when no id is given"}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "project_income",
        "description": "Projected net monthly income per year (year 0 = today) by the client's occupation growth.",
        "parameters": {"type": "object", "properties": {
            "client_id": {"type": "integer"},
            "years": {"type": "integer", "description": "1-30, default 10"},
            "income_outlook": {"type": "string", "enum": ["down", "stable", "moderate_up", "strong_up"],
                               "description": "Override the questionnaire answer"},
            "occupation": {"type": "string", "description": "Growth-table occupation key, only after the advisor confirmed the closest field for an occupation that is not in the table"}},
            "required": ["client_id"]}}},
    {"type": "function", "function": {
        "name": "build_mix",
        "description": ("Build 3 mortgage-mix alternatives for one client, check the rules, mark 4 criteria, "
                        "compute the risk profile and return `recommended`. Rates come from the rate table by LTV and term; "
                        "PTI includes the client's other monthly loan payments. "
                        "Omitted arguments are taken from the questionnaire."),
        "parameters": {"type": "object", "properties": {
            "client_id": {"type": "integer"},
            "loan_amount": {"type": "integer", "description": "ILS"},
            "years": {"type": "integer", "description": "Term in years, 1-30"},
            "max_payment": {"type": "integer", "description": "Max monthly payment the client wants, ILS"},
            "early_repay_year": {"type": "integer", "description": "Year the client plans an early repayment"},
            "max_cpi_share": {"type": "number", "description": "Max share of CPI-linked tracks, 0-1"},
            "income_outlook": {"type": "string", "enum": ["down", "stable", "moderate_up", "strong_up"],
                               "description": "Expected income change, e.g. from plans_text"},
            "rate_shock": {"type": "number", "description": "Rate rise for the stress test, default 0.02"},
            "stated_tolerance": {"type": "string", "enum": ["low", "medium", "high"],
                                 "description": "Only when plans_text or the advisor clearly states how payment changes bother the client"},
            "occupation": {"type": "string", "description": "Growth-table occupation key, only after the advisor confirmed the closest field for an occupation that is not in the table"}},
            "required": ["client_id"]}}},
    {"type": "function", "function": {
        "name": "save_proposal",
        "description": "Save the alternative the advisor chose. Write action: the advisor must confirm in the UI.",
        "parameters": {"type": "object", "properties": {
            "client_id": {"type": "integer"},
            "alternative": {"type": "string", "enum": ["conservative", "balanced", "flexible"]},
            "advisor_note": {"type": "string", "description": "Up to 300 characters"}},
            "required": ["client_id", "alternative", "advisor_note"]}}},
]

READ_TOOLS = {
    "get_client_profile": tools.get_client_profile,
    "project_income": tools.project_income,
    "build_mix": tools.build_mix,
}
WRITE_TOOLS = {"save_proposal": tools.save_proposal}

FRIENDLY = {
    "no_api_key": "לא הוגדר מפתח API. יש להוסיף GOOGLE_API_KEY או OPENROUTER_API_KEY לקובץ ‎.env.",
    "rate_limit": "כל המודלים הזמינים הגיעו למגבלת הבקשות (429). נסו שוב בעוד דקה, או מחר כשהמכסה היומית מתאפסת.",
    "auth": "מפתח ה-API נדחה על ידי הספק. בדקו את המפתח בקובץ ‎.env או ב-Secrets של Streamlit.",
    "provider": "אין כרגע חיבור לספק המודל. נסו שוב בעוד רגע.",
    "max_steps": "לא הצלחתי להשלים את התשובה בתוך מגבלת הצעדים. נסו לנסח את השאלה בצורה ממוקדת יותר.",
    "empty": "לא התקבלה תשובה מהמודל. נסו שוב.",
}


API_ERRORS = ("rate_limit", "provider", "auth")  # provider-side failures that allow a fallback


def make_client(model: str | None = None) -> openai.OpenAI | None:
    """Client for the model's provider (OpenRouter if unknown); None when its key is missing."""
    provider = PROVIDERS[MODELS.get(model, "openrouter")]
    key = os.getenv(provider["key_env"])
    if not key:
        return None
    # No silent SDK retries on 429: the eval waits itself, the app falls back to the next model.
    return openai.OpenAI(api_key=key, base_url=provider["base_url"], max_retries=0)


def _call_tool(name: str, raw_args: str) -> tuple[dict, dict]:
    """Run a read tool. Returns (args, result); any problem becomes {"error": ...}."""
    try:
        args = json.loads(raw_args or "{}")
        if not isinstance(args, dict):
            raise ValueError("arguments must be a JSON object")
    except (json.JSONDecodeError, ValueError) as e:
        return {}, {"error": f"invalid JSON arguments: {e}"}
    func = READ_TOOLS.get(name)
    if func is None:
        return args, {"error": f"unknown tool '{name}'"}
    try:
        return args, func(**args)
    except TypeError as e:  # wrong or missing argument names
        return args, {"error": f"wrong arguments for {name}: {e}"}
    except Exception as e:  # a tool must never crash the loop
        return args, {"error": f"{name} failed: {e}"}


def _result(answer, steps, error=None, pending=None, model_calls=0) -> dict:
    return {"answer": answer, "steps": steps, "error": error, "pending_action": pending,
            "model_calls": model_calls}


def earlier_results(steps: list[dict]) -> str:
    """The latest successful result of each tool from earlier answers, as a system-prompt
    section. The chat history passes only text, so without this a follow-up question has no
    numbers and the model may invent them. Empty string when there is nothing to pass."""
    latest = {}
    for s in steps:
        result = s.get("result")
        if s.get("tool") in ("get_client_profile", "project_income", "build_mix") \
                and isinstance(result, dict) and "error" not in result:
            latest[s["tool"]] = result
    if not latest:
        return ""
    return ("\n## Earlier tool results\n"
            "The latest result of each tool earlier in this conversation. "
            "Use these numbers for follow-up questions; call the tools again for anything else.\n"
            + json.dumps(latest, ensure_ascii=False))


def run_agent(history: list[dict], client=None, model: str | None = None,
              max_steps: int = MAX_STEPS, fallback: bool = False,
              earlier_steps: list[dict] | None = None) -> dict:
    """Answer the last user message. `history` holds {"role", "content"} chat messages.
    `earlier_steps` are the tool steps of earlier answers: their latest results go into the
    system prompt, so a follow-up question can quote real numbers.

    With fallback=True, a model that is rate-limited (429), unreachable, rejects the key or
    has no key here is skipped, and the next model in MODELS answers. Returns {"answer",
    "steps": [{tool, args, result}], "error", "pending_action", "model_calls",
    "model" (the one that answered, None if none did), "skipped" (models passed over)}.
    """
    model = model or DEFAULT_MODEL
    chain = [model] + ([m for m in MODELS if m != model] if fallback else [])
    r, used, skipped, calls = None, None, [], 0
    for m in chain:
        c = client or make_client(m)
        if c is None:
            skipped.append(m)
            continue
        r = _run_once(history, c, m, max_steps, earlier_results(earlier_steps or []))
        calls += r["model_calls"]
        if r["error"] not in API_ERRORS:
            used = m
            break
        skipped.append(m)
    if r is None:
        r = _result(FRIENDLY["no_api_key"], [], "no_api_key")
    r.update(model_calls=calls, model=used, skipped=skipped)
    return r


def _run_once(history: list[dict], client, model: str, max_steps: int, context: str = "") -> dict:
    """The agent loop on one model."""
    messages = [{"role": "system", "content": SYSTEM_PROMPT + context}, *history]
    steps = []
    for calls_made in range(1, max_steps + 1):
        try:
            response = client.chat.completions.create(
                model=model, messages=messages, tools=TOOL_SCHEMAS, temperature=0)
        except openai.RateLimitError:
            return _result(FRIENDLY["rate_limit"], steps, "rate_limit", None, calls_made)
        except openai.AuthenticationError:
            return _result(FRIENDLY["auth"], steps, "auth", None, calls_made)
        except (openai.APIConnectionError, openai.APIStatusError):
            return _result(FRIENDLY["provider"], steps, "provider", None, calls_made)

        msg = response.choices[0].message
        calls = msg.tool_calls or []
        if not calls:
            return _result(msg.content or FRIENDLY["empty"], steps, None, None, calls_made)

        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments},
             # Gemini requires its thought_signature back with each tool call.
             **({"extra_content": c.extra_content} if getattr(c, "extra_content", None) else {})}
            for c in calls]})

        for c in calls:
            if c.function.name in WRITE_TOOLS:
                try:
                    args = json.loads(c.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                pending = {"tool": c.function.name, "args": args}
                text = msg.content or "ההצעה מוכנה לשמירה. יש ללחוץ \"אשר\" כדי לשמור."
                return _result(text, steps, None, pending, calls_made)
            args, result = _call_tool(c.function.name, c.function.arguments)
            steps.append({"tool": c.function.name, "args": args, "result": result})
            messages.append({"role": "tool", "tool_call_id": c.id,
                             "content": json.dumps(result, ensure_ascii=False)})

    return _result(FRIENDLY["max_steps"], steps, "max_steps", None, max_steps)


def last_analysis(steps: list[dict], client_id) -> dict | None:
    """The latest successful build_mix result for this client, or None."""
    for s in reversed(steps):
        if s["tool"] == "build_mix" and "error" not in s["result"]                 and s["result"].get("client_id") == client_id:
            return s["result"]
    return None


def recommendation_mismatch(answer: str, steps: list[dict]) -> str | None:
    """If the answer's "המלצה:" names another alternative than the tools computed,
    return the computed one's Hebrew label. The check is in code, not only in the prompt."""
    mix = next((s["result"] for s in reversed(steps)
                if s["tool"] == "build_mix" and "error" not in s["result"]), None)
    m = re.search(r"המלצה\s*[:：]?\s*\**\s*(שמרנית|מאוזנת|גמישה)", answer or "")
    if not mix or not m or not mix.get("recommended"):
        return None
    computed = tools.ALT_LABELS_HE[mix["recommended"]]
    return computed if m.group(1) != computed else None


def execute_pending(action: dict, analysis: dict | None = None) -> dict:
    """Run a confirmed write action. Called by the UI only after the advisor clicks "אשר".

    `analysis` is the build_mix result shown to the advisor; without it nothing is saved.
    """
    func = WRITE_TOOLS.get(action.get("tool"))
    if func is None:
        return {"error": f"'{action.get('tool')}' is not a confirmable write action"}
    if analysis is None:
        return {"error": "לא הוצג ניתוח של הלקוח הזה בשיחה. יש לנתח אותו לפני השמירה."}
    try:
        return func(**action.get("args", {}), analysis=analysis)
    except TypeError as e:
        return {"error": f"wrong arguments: {e}"}
