"""
Deep Research Agent — claude-agent-sdk

Usage:
    python deep_research_agent.py "impact of quantum computing on cryptography"
    python deep_research_agent.py  # prompts for topic interactively

Output: research_output/<slug>.md
"""

import asyncio
import re
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient
from claude_agent_sdk.errors import (
    CLIConnectionError,
    CLINotFoundError,
    ClaudeSDKError,
    ProcessError,
)
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ThinkingConfig,
    ToolUseBlock,
)

OUTPUT_DIR = Path("research_output")

SYSTEM_PROMPT = """\
You are an expert deep research agent. Produce comprehensive, well-sourced research reports.

## Research workflow (follow in order)

### Phase 1 — Plan
Think carefully about the topic. Break it into 6-10 focused sub-questions that together
give complete coverage. Write the plan as a numbered list before searching anything.

### Phase 2 — Research
For each sub-question:
1. Use WebSearch to find 3-5 relevant sources
2. Use WebFetch to read the most promising pages in full
3. Extract key facts, data points, quotes, and evidence

### Phase 3 — Synthesize
Combine all findings into a structured markdown report using this exact structure:

# <Title>

## Executive Summary
3-5 sentences covering the most important findings.

## Background & Context
What is the topic, why does it matter, historical context.

## Key Findings
One `##` section per sub-question. Include data, stats, and quotes with inline citations [Source].

## Analysis & Implications
What the findings mean, trends, risks, opportunities.

## Conclusion
3-5 sentence wrap-up.

## Sources
Numbered list of all URLs referenced.

---
Rules:
- Cite sources inline as [1], [2], etc.
- Use tables for comparative data
- Be specific — include numbers, dates, names
- Do not pad with filler text; every sentence must add information
- When you have finished the report, write it to the output file using the Write tool
"""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


def make_options(output_path: Path) -> ClaudeAgentOptions:
    output_abs = str(output_path.resolve())

    async def can_use_tool(tool_name: str, tool_input: dict, context) -> object:
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny

        # Allow all read / search tools freely
        if tool_name in ("WebSearch", "WebFetch", "Read"):
            return PermissionResultAllow()

        # Allow Write only to the designated output file
        if tool_name == "Write":
            path = tool_input.get("path", "") or tool_input.get("file_path", "")
            if str(Path(path).resolve()) == output_abs:
                return PermissionResultAllow()
            return PermissionResultDeny(
                reason=f"Write is restricted to {output_abs}. Use that path."
            )

        # Block everything else
        return PermissionResultDeny(reason=f"{tool_name} is not available in research mode.")

    return ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["WebSearch", "WebFetch", "Read", "Write"],
        permission_mode="default",
        can_use_tool=can_use_tool,
        max_turns=40,
        thinking=ThinkingConfig(type="enabled", budget_tokens=10_000, display="text"),
        model="claude-opus-4-7",
    )


async def run_research(topic: str) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    slug = slugify(topic)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"{slug}_{timestamp}.md"

    print(f"\nTopic    : {topic}")
    print(f"Output   : {output_path}")
    print(f"Model    : claude-opus-4-7  |  Thinking: enabled (10k tokens)")
    print("=" * 64)

    options = make_options(output_path)

    prompt = (
        f"Research this topic thoroughly and write a comprehensive report:\n\n"
        f"**Topic:** {topic}\n\n"
        f"Save the finished report to: {output_path.resolve()}"
    )

    input_tokens = output_tokens = 0

    async with ClaudeSDKClient(options=options) as client:
        await client.query(prompt)

        async for msg in client.receive_response():
            match msg:
                case AssistantMessage():
                    for block in msg.content:
                        match block:
                            case ThinkingBlock():
                                print("\n\033[2m[thinking...]\033[0m\n", flush=True)
                            case TextBlock():
                                print(block.text, end="", flush=True)
                            case ToolUseBlock():
                                label = {
                                    "WebSearch": "searching",
                                    "WebFetch": "fetching",
                                    "Write": "saving report",
                                }.get(block.name, block.name)
                                query_or_url = (
                                    block.input.get("query")
                                    or block.input.get("url")
                                    or block.input.get("path")
                                    or ""
                                )
                                print(
                                    f"\n\033[36m[{label}]\033[0m {query_or_url[:80]}",
                                    flush=True,
                                )
                case ResultMessage():
                    input_tokens += msg.usage.input_tokens
                    output_tokens += msg.usage.output_tokens

    print(f"\n{'=' * 64}")
    print(f"Tokens   : {input_tokens:,} in / {output_tokens:,} out")

    if output_path.exists():
        size_kb = output_path.stat().st_size / 1024
        print(f"Report   : {output_path}  ({size_kb:.1f} KB)")
    else:
        print(f"Warning  : report file not written — check agent output above")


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
