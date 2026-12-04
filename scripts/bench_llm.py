"""Benchmark Groq time-to-first-token for candidate models.

    uv run python scripts/bench_llm.py --list
    uv run python scripts/bench_llm.py model[:reasoning_effort] ... [-n 6]

Reports first-content-token latency, the one that matters for voice: a
reasoning model streams hidden reasoning before any spoken text.
"""

import argparse
import statistics
import time

from openai import OpenAI

from voice_agent import config

PROMPTS = [
    "What's two plus two?",
    "Is it safe to travel to Portugal now?",
    "Can you recommend a good podcast about space?",
]

client = OpenAI(api_key=config.GROQ_API_KEY, base_url="https://api.groq.com/openai/v1")


def first_token_ms(model: str, effort: str | None, prompt: str) -> float:
    extra = {"reasoning_effort": effort} if effort else {}
    start = time.perf_counter()
    stream = client.chat.completions.create(
        model=model,
        stream=True,
        max_completion_tokens=200,
        messages=[
            {"role": "system", "content": config.SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        **extra,
    )
    for chunk in stream:
        if chunk.choices and chunk.choices[0].delta.content:
            return (time.perf_counter() - start) * 1000
    return float("nan")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("targets", nargs="*", help="model or model:reasoning_effort")
    parser.add_argument("-n", type=int, default=6, help="requests per target")
    parser.add_argument("--list", action="store_true", help="list available models")
    args = parser.parse_args()

    if args.list:
        print("\n".join(sorted(m.id for m in client.models.list().data)))
        return

    print(f"{'target':<42} {'n':>3} {'p50':>7} {'min':>7} {'max':>7}   (ms)")
    for target in args.targets:
        model, _, effort = target.partition(":")
        samples = []
        for i in range(args.n):
            samples.append(first_token_ms(model, effort or None, PROMPTS[i % len(PROMPTS)]))
            time.sleep(2.5)  # stay under the free tier's requests-per-minute limit
        print(
            f"{target:<42} {len(samples):>3} {statistics.median(samples):>7.0f} "
            f"{min(samples):>7.0f} {max(samples):>7.0f}"
        )


if __name__ == "__main__":
    main()
