# Mortgage Mix Advisor Agent

[עברית](README.he.md)

An AI agent that helps a **mortgage advisor** diagnose **one client** and compare
**3 mortgage-mix alternatives** against the client's goal. The agent recommends and
explains. **The advisor decides.**

> Academic simulation for the course *Language Models and Computerized Agents* (Ariel University).
> Synthetic data and a simplified version of Bank of Israel Directive 329. **Not financial advice.**

## What it does

The advisor asks in Hebrew, for example:
*"Client 104 wants to finish the mortgage within 18 years. Which tracks fit?"*

The agent:
1. reads the client form (income, occupation, equity, goals),
2. projects the client's income by occupation (a CS student's income grows, a literature student's stays flat),
3. builds 3 alternatives — conservative, balanced, flexible — and checks the rules,
4. shows a table (✔ / ⚠ / ✘ on 4 criteria) and a payment-to-income chart by year,
5. writes one recommendation line and a short explanation,
6. saves the advisor's choice only after the advisor clicks **"אשר"**.

## Architecture

```
advisor question ──► agent loop (agent.py, max 6 steps) ──► LLM (OpenRouter, free model)
                          │  ▲
              tool call   ▼  │  JSON result / {"error": ...}
                      tools.py (deterministic, all calculations)
                          │
                      data/*.csv (synthetic, data/generate.py, seed 42)
```

| Tool | Purpose |
|---|---|
| `get_client_profile(client_id)` | client form fields and goals |
| `project_income(client_id, years)` | projected net income per year by occupation growth |
| `build_mix(client_id, ...)` | 3 alternatives, rule checks, 4 criteria, `recommended` |
| `save_proposal(client_id, alternative, advisor_note)` | write action, runs only after UI confirmation |

**Rules (simplified Directive 329):** payment-to-income ≤ 50% (warning above 40%),
loan-to-value ≤ 75%, at least 1/3 fixed rate, term ≤ 30 years.
**Stated assumption:** CPI-linked tracks are indexed by 2%/year for total cost only.

Full specification: [SPEC.md](SPEC.md).

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then put your OpenRouter key in .env
```

`.env` is git-ignored. Never commit an API key.

## Run

```bash
streamlit run app.py              # the app
pytest -q                         # unit tests (no API key needed)
python data/generate.py           # regenerate the synthetic data
```

## Project structure

```
SPEC.md            specification (7 sections)
CLAUDE.md          instructions for the AI coding assistant
data/generate.py   synthetic data with a fixed seed and edge cases
tools.py           the 4 tools
agent.py           agent loop, system prompt, tool schemas
app.py             Streamlit UI
tests/             pytest: tools (5 categories) and the agent loop with a fake model
```

## Status

- [x] Spec, data, tools, agent loop, app
- [ ] Evaluation set (≥ 30 questions, 2 models, Wilson 95%)
- [ ] Deployment and landing page
