"""
Researcher agent — answers a single sub-question via web search and fetch.
Multiple instances run in parallel (controlled by a semaphore in the orchestrator).
"""

import re

from claude_agent_sdk import ClaudeAgentOptions, query
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

from .types import Findings, Usage

SYSTEM_PROMPT = """\
You are a research specialist. You will be given a single research question.
Your job is to find accurate, well-sourced information to answer it.

Process:
1. Use WebSearch with the provided search queries (and variations if needed)
2. Use WebFetch to read the 3-5 most relevant pages in full
3. Extract key facts, statistics, quotes, and evidence
4. Write a focused markdown summary that directly answers the question

Output format:
## <the question>

<Your markdown summary — 300-600 words, specific and evidence-based>

**Sources:**
- [Title](URL)
- [Title](URL)

Rules:
- Every factual claim must be sourced
- Include specific numbers, dates, and names where available
- Do not pad — every sentence must add information
- If sources conflict, note the disagreement
"""


def _extract_sources(content: str) -> list[str]:
    return re.findall(r"https?://[^\s\)\"]+", content)


async def research_question(
    question: str,
    search_queries: list[str],
    question_num: int = 0,
) -> tuple[Findings, Usage]:
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["WebSearch", "WebFetch"],
        permission_mode="bypassPermissions",
        max_turns=10,
        model="claude-sonnet-4-6",
    )

    queries_hint = "\n".join(f"- {q}" for q in search_queries)
    prompt = (
        f"Research question: {question}\n\n"
        f"Suggested search queries:\n{queries_hint}"
    )

    label = f"researcher-{question_num}" if question_num else "researcher"
    content_parts: list[str] = []
    usage = Usage()

    async for msg in query(prompt, options=options):
        match msg:
            case AssistantMessage():
                for block in msg.content:
                    match block:
                        case ToolUseBlock():
                            detail = (
                                block.input.get("query")
                                or block.input.get("url", "")[:60]
                            )
                            action = "searching" if block.name == "WebSearch" else "fetching"
                            print(
                                f"\033[36m  [{label}]\033[0m {action}: {detail}",
                                flush=True,
                            )
                        case TextBlock():
                            content_parts.append(block.text)
            case ResultMessage():
                usage.input_tokens = msg.usage.input_tokens
                usage.output_tokens = msg.usage.output_tokens

    content = "".join(content_parts)
    sources = _extract_sources(content)

    print(f"\033[36m  [{label}]\033[0m done — {len(sources)} sources", flush=True)
    return Findings(question=question, content=content, sources=sources), usage
