# CLAUDE.md

## Overview
AI agent that helps a mortgage advisor diagnose one client and compare 3 mortgage-mix
alternatives. The agent recommends; the advisor decides. Full requirements: `SPEC.md`.
Academic simulation — synthetic data, simplified Bank of Israel Directive 329 rules.

## Stack
- Python 3.11
- `openai` SDK as an OpenAI-compatible client to a free LLM provider (`BASE_URL`, `MODEL`, `API_KEY` from `.env`)
- Streamlit (UI), pandas (data), pytest (tests), python-dotenv

## Code conventions
- Every tool is a pure, deterministic function that returns a JSON-serializable dict.
- On failure a tool returns `{"error": "<message>"}`; it never raises to the agent loop.
- All calculations live in tools. The system prompt never asks the model to compute.
- Money in ILS as integers; rates as decimals (0.045, not 4.5).
- Type hints on every public function.

## Structure
```
data/generate.py      # creates the CSV files with a fixed seed
data/*.csv            # generated data (clients, tracks, income_growth, proposals)
tools.py              # the 4 tools
agent.py              # agent loop (max 6 steps) + system prompt
app.py                # Streamlit UI
tests/                # pytest unit tests for the tools
eval/                 # evaluation set, is_correct, results, Wilson intervals
```

## Do / Don't
- Do read `SPEC.md` before changing a tool; expected values in tests come from the spec, not from the code.
- Do keep 2-4 tools.
- Don't commit `.env` or any API key.
- Don't write to `data/proposals.csv` except through `save_proposal` after UI confirmation.
- Don't change or delete existing tests to make code pass.
- Don't commit directly to `main`; work on a branch and open a PR.

## Testing
- `pytest` from the repo root.
- Each tool gets tests in 5 categories: normal, boundary, empty/missing, invalid, business rule.
- Agent answers are measured by the evaluation set in `eval/`, not by unit tests.
