"""Replay the supplied cases in a separate test process. Never log chat bodies or tokens."""
import argparse
import json
import statistics
import math
import os
import time
from collections import Counter
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.api import chat
from app.core.rate_limit import RateLimiter
from scripts.eval_intents import run_case, app, ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--live", action="store_true", help="Enable configured provider calls")
    args = parser.parse_args()
    paths = [args.cases] if args.cases else list((ROOT / "dataset").rglob("intents.json"))
    if len(paths) != 1:
        raise SystemExit("Supply --cases with the path to the supplied intents.json")
    cases = json.loads(paths[0].read_text(encoding="utf-8-sig"))
    if len(cases) != 40 or len({c["id"] for c in cases}) != len(cases):
        raise SystemExit("Expected the original 40 distinct case IDs")
    if args.live and not os.getenv("GROQ_API_KEY"):
        raise SystemExit("Missing provider configuration")
    if not args.live:
        os.environ.pop("GROQ_API_KEY", None)
    results = []
    # Test-only limiter for an in-process client. The server retains its rate limits.
    limiter = RateLimiter()
    limiter.limits = {"/api/chat": 500}
    args.out.mkdir(exist_ok=True, parents=True)
    mode = "provider-enabled" if args.live else "local-fallback"
    with patch.object(chat, "chat_limit", limiter), TestClient(app) as client:
        for case in cases:
            start = time.perf_counter()
            try:
                outcome = run_case(client, case)
                turns = outcome.pop("turns")
                outcome["actions"] = [t["action"] for t in turns]
                for key in ("prompt_tokens", "completion_tokens"):
                    outcome[key] = sum(t.get(key) or 0 for t in turns)
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                outcome = dict(status="ERROR", error=type(exc).__name__, http=status)
            outcome.update(id=case["id"], ms=round(1000*(time.perf_counter()-start), 1))
            results.append(outcome)
            print(case["id"], outcome["status"], outcome.get("actions", []), flush=True)
            if outcome.get("http") == 429:
                break
    times = sorted(r["ms"] for r in results)
    report = dict(mode=mode, totals=dict(Counter(r["status"] for r in results)),
                  attempted=len(results), supplied=len(cases),
                  median_ms=statistics.median(times),
                  p95_ms=times[math.ceil(.95*len(times))-1],
                  prompt_tokens=sum(r.get("prompt_tokens",0) for r in results),
                  completion_tokens=sum(r.get("completion_tokens",0) for r in results),
                  results=results)
    output = args.out / (mode + ".json")
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(output, report["totals"], "CHECKED means observed assertions only.")
    if len(results) != len(cases) or {"FAIL", "ERROR"} & report["totals"].keys():
        raise SystemExit(1)


if __name__ == "__main__":
    main()
