"""Measure response times for the project report. Run from the backend folder:

    ..\.venv\Scripts\python.exe eval_latency.py            (all routes, 5 runs)
    ..\.venv\Scripts\python.exe eval_latency.py --runs 10 --skip-online

It times three routes separately, as the proposal asks:
  direct - commands answered by A.E.G.I.S. itself (no AI model)
  local  - Qwen through Ollama
  online - Claude
Results are printed and saved to data/eval_results.csv with the hardware notes.
"""

import argparse
import asyncio
import csv
import platform
import statistics
import time
from datetime import datetime
from pathlib import Path

from app.automation.commands import detect_command, run_command
from app.core.config import settings
from app.core.orchestrator import stream_response
from app.services.http import close_client

DIRECT = ["what time is it", "what is the date", "what do you remember about me"]
PROMPTS = [
    "Say hello in one sentence.",
    "What is the capital of Sri Lanka?",
    "Give me one tip for studying.",
]


def direct_run(text: str) -> float:
    started = time.perf_counter()
    command = detect_command(text)
    if command is None:
        raise RuntimeError(f"Not recognised as a command: {text}")
    run_command(command, 0)
    return (time.perf_counter() - started) * 1000


async def ai_run(mode: str, text: str) -> tuple[float | None, float]:
    started = time.perf_counter()
    first = None
    async for item in stream_response(text, mode, [], web=False):
        if item["type"] == "token" and first is None:
            first = (time.perf_counter() - started) * 1000
        if item["type"] == "error":
            raise RuntimeError(item["message"])
    return first, (time.perf_counter() - started) * 1000


def summarise(name: str, firsts: list[float], totals: list[float], failures: int) -> list:
    def p95(values):
        ordered = sorted(values)
        return ordered[min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))]

    row = [name, len(totals), failures,
           round(statistics.mean(firsts), 1) if firsts else "",
           round(statistics.mean(totals), 1) if totals else "",
           round(statistics.median(totals), 1) if totals else "",
           round(p95(totals), 1) if totals else ""]
    print(f"{name:8} runs={len(totals):2} failed={failures} first-word avg={row[3]} ms  "
          f"total avg={row[4]} ms  median={row[5]} ms  p95={row[6]} ms")
    return row


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--skip-local", action="store_true")
    parser.add_argument("--skip-online", action="store_true")
    args = parser.parse_args()

    print(f"Computer: {platform.processor() or platform.machine()} / {platform.platform()}")
    print(f"Local model: {settings.ollama_model}   Online model: {settings.anthropic_model}")
    print(f"Runs per route: {args.runs}\n")
    rows = []

    totals, failures = [], 0
    for _ in range(args.runs):
        for text in DIRECT:
            try:
                totals.append(direct_run(text))
            except RuntimeError:
                failures += 1
    rows.append(summarise("direct", totals, totals, failures))

    for mode, route, skip in (("local", "local", args.skip_local), ("online", "online", args.skip_online)):
        if skip:
            continue
        if mode == "online" and not settings.anthropic_api_key:
            print("online   skipped: ANTHROPIC_API_KEY is not set")
            continue
        if mode == "local":
            await ai_run("local", "hi")  # the first call may include model loading
        firsts, totals, failures = [], [], 0
        for index in range(args.runs):
            try:
                first, total = await ai_run(mode, PROMPTS[index % len(PROMPTS)])
                if first is not None:
                    firsts.append(first)
                totals.append(total)
            except RuntimeError as error:
                failures += 1
                print(f"  {route} run failed: {error}")
        rows.append(summarise(route, firsts, totals, failures))
    await close_client()

    path = Path(__file__).parent / "data" / "eval_results.csv"
    path.parent.mkdir(exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        if path.stat().st_size == 0:
            writer.writerow(["date", "route", "runs", "failed", "first_word_avg_ms", "total_avg_ms",
                             "total_median_ms", "total_p95_ms", "computer", "local_model", "online_model"])
        for row in rows:
            writer.writerow([datetime.now().isoformat(timespec="seconds"), *row,
                             platform.platform(), settings.ollama_model, settings.anthropic_model])
    print(f"\nSaved to {path}")


asyncio.run(main())
