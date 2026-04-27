"""
Deep Research Agent — claude-agent-sdk (multi-agent edition)

Pipeline:
  Planner  →  Researchers (parallel)  →  Synthesizer

Usage:
    python deep_research_agent.py "impact of quantum computing on cryptography"
    python deep_research_agent.py   # prompts interactively

Output: research_output/<slug>.md
"""

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk.errors import (
    CLIConnectionError,
    CLINotFoundError,
    ClaudeSDKError,
    ProcessError,
)

from agents import Usage, plan_research, research_question, synthesize
from agents.types import SubQuestion

OUTPUT_DIR = Path("research_output")
MAX_PARALLEL_RESEARCHERS = 4


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


async def run_research(topic: str) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    slug = slugify(topic)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"{slug}_{timestamp}.md"

    print(f"\nTopic    : {topic}")
    print(f"Output   : {output_path}")
    print("=" * 64)

    total = Usage()

    # Phase 1 — Plan
    plan, planner_usage = await plan_research(topic)
    total += planner_usage

    # Phase 2 — Research in parallel
    semaphore = asyncio.Semaphore(MAX_PARALLEL_RESEARCHERS)

    async def bounded_research(sq: SubQuestion, idx: int):
        async with semaphore:
            return await research_question(sq.question, sq.search_queries, idx)

    print(
        f"\n\033[36m[researchers]\033[0m Starting {len(plan.sub_questions)} researchers "
        f"(max {MAX_PARALLEL_RESEARCHERS} parallel)...",
        flush=True,
    )
    results = await asyncio.gather(
        *[bounded_research(sq, i + 1) for i, sq in enumerate(plan.sub_questions)]
    )

    findings = []
    for result_findings, researcher_usage in results:
        findings.append(result_findings)
        total += researcher_usage

    # Phase 3 — Synthesize
    synth_usage = await synthesize(topic, findings, output_path)
    total += synth_usage

    print(f"\n{'=' * 64}")
    print(f"Tokens   : {total.input_tokens:,} in / {total.output_tokens:,} out")

    if output_path.exists():
        size_kb = output_path.stat().st_size / 1024
        print(f"Report   : {output_path}  ({size_kb:.1f} KB)")
    else:
        print("Warning  : report file not written — check agent output above")


def main() -> None:
    topic = " ".join(sys.argv[1:]).strip()
    if not topic:
        try:
            topic = input("Research topic: ").strip()
        except (EOFError, KeyboardInterrupt):
            sys.exit(0)

    if not topic:
        print("Error: provide a research topic.", file=sys.stderr)
        sys.exit(1)

    try:
        asyncio.run(run_research(topic))
    except CLINotFoundError:
        print("\nError: Claude Code CLI not found.", file=sys.stderr)
        print("Fix  : pip install claude-agent-sdk", file=sys.stderr)
        sys.exit(1)
    except CLIConnectionError as e:
        print(f"\nError: connection failed — {e}", file=sys.stderr)
        print("Fix  : ensure ANTHROPIC_API_KEY is set", file=sys.stderr)
        sys.exit(1)
    except ProcessError as e:
        print(f"\nError: agent process crashed (exit {e.returncode})", file=sys.stderr)
        print(e.stderr, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        print("\n\nInterrupted.")
        sys.exit(0)
    except ClaudeSDKError as e:
        print(f"\nSDK error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
