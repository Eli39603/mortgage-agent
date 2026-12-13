"""Run the evaluation set on one model. Resumable: finished questions are skipped.

    python eval/run_eval.py --model nvidia/nemotron-3.5-super-vl:free [--limit 10]

Every question runs in a NEW conversation (no history). Results are appended to
eval/results/<model>.jsonl. The free tier allows N_day requests per day, so the run
stops cleanly on a 429 and continues from the same place next time.
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import agent    # noqa: E402  (loads .env)
import scoring  # noqa: E402

os.environ.pop("STORAGE", None)  # after .env: the evaluation always runs on the local CSV data

QUESTIONS = ROOT / "eval" / "questions.json"
RESULTS_DIR = ROOT / "eval" / "results"
PAUSE_SECONDS = 30         # a question makes up to 6 calls; keeps Gemini under 15 requests/minute
RETRY_WAIT_SECONDS = 30    # wait before retrying a 429 or a provider error
RETRIES = 3                # retries per question before stopping the run


def results_path(model: str) -> Path:
    return RESULTS_DIR / (model.replace("/", "__").replace(":", "_") + ".jsonl")


def done_ids(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with open(path, encoding="utf-8") as f:
        return {json.loads(line)["id"] for line in f if line.strip()}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--limit", type=int, default=None, help="max questions in this session")
    args = ap.parse_args()

    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    RESULTS_DIR.mkdir(exist_ok=True)
    out = results_path(args.model)
    todo = [q for q in questions if q["id"] not in done_ids(out)]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{args.model}: {len(todo)} to run")

    client = agent.make_client(args.model)  # no fallback: every run uses the model under test
    for q in todo:
        run = agent.run_agent([{"role": "user", "content": q["question"]}], client=client, model=args.model)
        # 429 (quota) and 5xx (provider overloaded, e.g. Gemini 503) say nothing about the
        # model's answer: retry, and if it keeps failing stop without recording the question,
        # so the next run resumes it instead of scoring an outage as a wrong answer.
        for _ in range(RETRIES):
            if run["error"] not in ("rate_limit", "provider"):
                break
            time.sleep(RETRY_WAIT_SECONDS)
            run = agent.run_agent([{"role": "user", "content": q["question"]}], client=client, model=args.model)
        if run["error"] in ("rate_limit", "provider"):
            print(f"{q['id']}: {run['error']} after {RETRIES} retries. Stopping; rerun later to resume.")
            break
        score = scoring.score_run(q, run)
        record = {"id": q["id"], "type": q["type"], "model": args.model, **score,
                  "model_calls": run["model_calls"], "answer": run["answer"], "error": run["error"],
                  "pending_action": run["pending_action"], "steps": run["steps"]}
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        mark = "OK " if score["correct"] else f"X {score['failure']}"
        print(f"{q['id']}: {mark}  calls={run['model_calls']}  {score['reason']}")
        time.sleep(PAUSE_SECONDS)


if __name__ == "__main__":
    main()
