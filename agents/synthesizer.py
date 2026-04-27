"""
Synthesizer agent — combines all Findings into a single structured markdown report
and writes it to the designated output file.
"""

from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, PermissionResultAllow, PermissionResultDeny, query
from claude_agent_sdk.types import (
    AssistantMessage,
    ResultMessage,
    TextBlock,
    ToolUseBlock,
)

from .types import Findings, Usage

SYSTEM_PROMPT = """\
You are a research synthesis specialist. You will receive research findings from
multiple specialist researchers, each covering one aspect of a topic.

Your job is to synthesize everything into a single, cohesive, well-structured
markdown report.

Report structure (use exactly these headings):

# <Descriptive title for the topic>

## Executive Summary
3-5 sentences. The most important findings a reader needs to know.

## Background & Context
What is this topic, why does it matter, relevant history.

## Key Findings
One `###` subsection per research question. Preserve specific data, quotes,
and citations from the source material. Use tables for comparative data.

## Analysis & Implications
What the findings mean together. Trends, risks, opportunities, open questions.

## Conclusion
3-5 sentence wrap-up.

## Sources
Deduplicated, numbered list of all URLs cited across all findings.

Rules:
- Cite sources inline as [1], [2] matching the Sources list
- Use tables for comparative data
- Do not repeat content verbatim — synthesize and connect ideas
- Do not invent information not present in the findings
- Write the final report to the file path provided using the Write tool
"""


def _make_can_use_tool(output_abs: str):
    async def can_use_tool(tool_name: str, tool_input: dict, context) -> object:
        if tool_name == "Write":
            path = tool_input.get("path", "") or tool_input.get("file_path", "")
            if str(Path(path).resolve()) == output_abs:
                return PermissionResultAllow()
            return PermissionResultDeny(reason=f"Write is restricted to {output_abs}.")
        return PermissionResultDeny(reason=f"{tool_name} not available in synthesizer.")

    return can_use_tool


async def synthesize(
    topic: str,
    findings: list[Findings],
    output_path: Path,
) -> Usage:
    output_abs = str(output_path.resolve())

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["Write"],
        permission_mode="default",
        can_use_tool=_make_can_use_tool(output_abs),
        max_turns=5,
        model="claude-opus-4-7",
    )

    findings_block = "\n\n---\n\n".join(
        f"### Findings for: {f.question}\n\n{f.content}" for f in findings
    )
    all_sources = list(dict.fromkeys(url for f in findings for url in f.sources))
    sources_block = "\n".join(f"- {url}" for url in all_sources)

    prompt = (
        f"Topic: {topic}\n\n"
        f"Research findings from specialist agents:\n\n"
        f"{findings_block}\n\n"
        f"All sources collected:\n{sources_block}\n\n"
        f"Synthesize all findings into a comprehensive report and write it to:\n"
        f"{output_abs}"
    )

    usage = Usage()
    print(f"\n\033[35m[synthesizer]\033[0m Writing report to {output_path}...", flush=True)

    async for msg in query(prompt, options=options):
        match msg:
            case AssistantMessage():
                for block in msg.content:
                    match block:
                        case ToolUseBlock() if block.name == "Write":
                            print("\033[35m[synthesizer]\033[0m Saving report...", flush=True)
                        case TextBlock():
                            print(block.text, end="", flush=True)
            case ResultMessage():
                usage.input_tokens = msg.usage.input_tokens
                usage.output_tokens = msg.usage.output_tokens

    return usage
