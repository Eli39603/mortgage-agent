# CLAUDE.md

## Overview
AI agent that helps a mortgage advisor analyze a new client's questionnaire and compare
3 mortgage-mix alternatives. Tools compute a risk profile and recommend; the advisor decides.
Full requirements: `SPEC.md`. Academic simulation — synthetic data, simplified Bank of Israel
Directive 329 rules. Free LLM tiers only: no paid API, no credits.

## Stack
- Python 3.11
- `openai` SDK as an OpenAI-compatible client: Google Gemini free models by default (`GOOGLE_API_KEY`), OpenRouter free models as the other choice and last fallback (`OPENROUTER_API_KEY`, `BASE_URL`); `MODEL` from `.env` overrides the default
- Streamlit + Altair (UI), pandas, pytest, python-dotenv, matplotlib (evaluation chart)

## Code conventions
- Every agent tool is a pure, deterministic function that returns a JSON-serializable dict.
- On failure a tool returns `{"error": "<message>"}`; it never raises to the agent loop.
- All calculations live in tools. The system prompt never asks the model to compute.
- Money in ILS as integers; rates and shares as decimals (0.045, not 4.5).
- Type hints on every public function.

## Structure
```
data/generate.py      # creates the CSV files with a fixed seed (anchor clients 104, 117, 120-123, 143-148)
data/*.csv            # clients (questionnaires), tracks, rates (by LTV and term), income_growth, proposals
tools.py              # the 4 agent tools + risk_profile
intake.py             # questionnaire validation, add / edit client, proposal history, rate table (UI only, not agent tools)
proposal_pdf.py       # client PDF of one analysis (UI only)
agent.py              # agent loop (max 6 model calls), system prompt, tool schemas
app.py                # Streamlit UI: chat + questionnaire
tests/                # pytest: tools, intake, agent loop (fake model), scorer
eval/                 # questions.json, scoring.py, run_eval.py, report.py, results/
docs/                 # GitHub Pages landing page and report
```

## Do / Don't
- Do read `SPEC.md` before changing a tool; expected values in tests come from the spec, not from the code.
- Do keep exactly 4 agent tools.
- Do regenerate data with `python data/generate.py` and re-check eval oracles after changing tools or data.
- Don't commit `.env` or any API key.
- Don't write to `data/*.csv` except through `save_proposal` / `intake.add_client` / `intake.update_client` /
  `intake.save_rates` after UI confirmation.
- Don't change or delete existing tests to make code pass.
- Don't commit directly to `main`; work on a branch and open a PR.

## Testing
- `pytest -q` from the repo root (no API key needed).
- Each tool gets tests in 5 categories: normal, boundary, empty/missing, invalid, business rule.
- Agent answers are measured by the evaluation set: `python eval/run_eval.py --model <id>`
  (resumable, 50 free requests/day), then `python eval/report.py`.
