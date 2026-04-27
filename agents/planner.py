"""
Planner agent — decomposes a research topic into focused sub-questions.
Uses extended thinking to reason about the best research structure before
outputting a strict JSON plan.
"""

import json

from claude_agent_sdk import ClaudeAgentOptions, query
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ThinkingConfig,
)

from .types import Findings, ResearchPlan, SubQuestion, Usage

SYSTEM_PROMPT = """\
You are a research planning specialist. Your only job is to decompose a research
topic into 6-10 focused sub-questions that together give complete, non-overlapping
coverage of the topic.

For each sub-question, also suggest 2-3 specific web search queries that would
find the best sources.

You MUST respond with ONLY valid JSON matching this exact schema — no preamble,
no explanation, no markdown fences:

{
  "sub_questions": [
    {
      "question": "Specific, answerable sub-question",
      "search_queries": ["search query 1", "search query 2"]
    }
  ]
}

Rules:
- Sub-questions must be specific and answerable, not vague
- Cover background, current state, key players, data/evidence, implications
- No overlap between sub-questions
- Search queries should be concrete and targeted
"""


async def plan_research(topic: str) -> tuple[ResearchPlan, Usage]:
    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=[],
        permission_mode="bypassPermissions",
        max_turns=1,
        thinking=ThinkingConfig(type="enabled", budget_tokens=10_000, display="text"),
        model="claude-opus-4-7",
    )

    prompt = f"Research topic: {topic}"
    raw_json = ""
    usage = Usage()

    print("\n\033[33m[planner]\033[0m Decomposing topic into sub-questions...", flush=True)

    async for msg in query(prompt, options=options):
        match msg:
            case AssistantMessage():
                for block in msg.content:
                    match block:
                        case ThinkingBlock():
                            print("\033[2m  [thinking...]\033[0m", flush=True)
                        case TextBlock():
                            raw_json += block.text
            case ResultMessage():
                usage.input_tokens = msg.usage.input_tokens
                usage.output_tokens = msg.usage.output_tokens

    data = json.loads(raw_json.strip())
    plan = ResearchPlan(
        sub_questions=[
            SubQuestion(
                question=sq["question"],
                search_queries=sq.get("search_queries", []),
            )
            for sq in data["sub_questions"]
        ]
    )

    print(f"\033[33m[planner]\033[0m Plan: {len(plan.sub_questions)} sub-questions", flush=True)
    for i, sq in enumerate(plan.sub_questions, 1):
        print(f"  {i}. {sq.question}", flush=True)

    return plan, usage
