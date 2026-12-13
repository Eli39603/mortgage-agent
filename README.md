# Mortgage Mix Advisor Agent

[עברית](README.he.md)

An AI agent that helps a **mortgage advisor** analyze a new client's **questionnaire**
and compare **3 mortgage-mix alternatives**. The tools compute a risk profile and
recommend; the agent explains. **The advisor decides.**

> Academic simulation for the course *Language Models and Computerized Agents* (Ariel University).
> Synthetic data and a simplified version of Bank of Israel Directive 329. **Not financial advice.**

**Live demo:** https://mortgage-advisor-agent.streamlit.app (free tier: may take a minute to wake up)

## What it does

1. The advisor fills a **questionnaire** with the client in the app: family, occupation,
   employment, income and its expected change, the deal, goals, and a free-text answer about
   plans for the next 5 years. The capacity to absorb a rate rise is computed from the data;
   the client does not rate themselves.
2. The advisor asks, e.g. *"Analyze client 143 and recommend a mix"*.
3. The agent reads the questionnaire and turns the free text into tool arguments
   (e.g. "I finish my residency in 4 years and my income will rise" → rising income outlook:
   the payment burden is computed on the projected income, and the recommendation leans to the
   flexible alternative because the client can absorb a rate rise;
   "my parents will help us with 200K in 4 years" → early repayment in year 4).
4. The tools project income (occupation + client outlook), build 3 alternatives
   (conservative, balanced, flexible), check the rules, compute a **risk profile**
   and recommend the alternative that fits it.
5. The app shows a table (✔ / ⚠ / ✘ on 4 criteria), the risk-profile factors and a
   payment-to-income chart by year; the agent writes the recommendation and a short explanation.
6. The advisor's choice is saved only after clicking **"אשר"**.

## Architecture

```
advisor question ──► agent loop (agent.py, max 6 steps) ──► LLM (Google Gemini / OpenRouter, free tier)
                          │  ▲
              tool call   ▼  │  JSON result / {"error": ...}
                      tools.py (deterministic, all calculations)
                          │
                      data/*.csv (synthetic, data/generate.py, seed 42)
```

| Tool | Purpose |
|---|---|
| `get_client_profile(client_id)` | questionnaire answers, including free-text plans |
| `project_income(client_id, years, income_outlook)` | projected net income per year |
| `build_mix(client_id, ...)` | 3 alternatives, rule checks, 4 criteria, risk profile, `recommended` |
| `save_proposal(client_id, alternative, advisor_note)` | write action, runs only after UI confirmation |

**Rules (simplified Directive 329):** payment-to-income ≤ 50% (warning above 40%),
loan-to-value ≤ 75% / 70% / 50% (sole / replacement / investment), at least 1/3 fixed rate, term ≤ 30 years.
**Stated assumption:** CPI-linked tracks are indexed by 2%/year for total cost only.

Full specification: [SPEC.md](SPEC.md). A one-page overview of the project structure: [docs/structure.html](docs/structure.html).

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env            # then put your Google AI Studio (and optionally OpenRouter) key in .env
```

`.env` is git-ignored. Never commit an API key.

**Optional, Supabase storage (the live app).** On Streamlit Cloud the files in `data/` are reset
when the app restarts, so new clients, saved proposals and rate edits would be lost. With
`STORAGE=supabase`, `SUPABASE_URL` and `SUPABASE_KEY` (the project's secret key, in `.env` or
Streamlit Secrets only), `storage.py` keeps `clients`, `proposals` and `rates` in Supabase.
Create the tables with `supabase/schema.sql` (SQL editor), then copy the synthetic data with
`python supabase/seed.py`. Tests and the evaluation always use the local CSV files.

## Run

```bash
streamlit run app.py              # the app
pytest -q                         # unit tests (no API key needed; also run by GitHub Actions on every PR)
python data/generate.py           # regenerate the synthetic data
```

## Project structure

```
SPEC.md            specification (7 sections)
CLAUDE.md          instructions for the AI coding assistant
data/generate.py   synthetic data with a fixed seed and edge cases
tools.py           the 4 tools + risk profile
intake.py          new-client questionnaire (validation, saving)
agent.py           agent loop, system prompt, tool schemas
app.py             Streamlit UI
tests/             pytest: tools, questionnaire, agent loop (fake model), scorer
eval/              evaluation set, scorer, runner, report
```

## Deploy (free)

1. Sign in at https://share.streamlit.io with GitHub → **Create app** → repo `Eli39603/mortgage-agent`, branch `main`, file `app.py`.
2. **Advanced settings → Secrets**: `GOOGLE_API_KEY = "..."` (Google AI Studio, free; the default models) and, optionally, `OPENROUTER_API_KEY = "sk-or-..."`
   for the backup model (never in the repo). If a model hits its rate limit, the app switches to the next one.
3. Note: files written at runtime (`clients.csv`, `proposals.csv`) reset when the app restarts.
4. Landing page: repo **Settings → Pages** → branch `main`, folder `/docs`.

Report draft: [docs/report.md](docs/report.md) · [Hebrew](docs/report.he.md).

## Status

- [x] Spec, data, tools, agent loop, app, questionnaire
- [x] Evaluation set (40 questions) and code
- [x] Evaluation completed on 2 Gemini models (40 questions per model)
- [x] Landing page and report draft
- [x] Deployment (Streamlit Community Cloud)
- [ ] GitHub Pages


## Known limitations

- Both evaluated models passed only 2 of 6 clarification/no-answer cases.
- Future income projections are estimates, not guarantees.
- Only synthetic data should be used.
