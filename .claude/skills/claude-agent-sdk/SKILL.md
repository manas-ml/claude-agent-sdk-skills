---
name: claude-agent-sdk
description: |
  Use this skill when building agents, coding agents, AI agents, or automation with the
  Claude Agent SDK for Python. Triggers on: "build an agent with Claude", "use claude-agent-sdk",
  "agent SDK", "ClaudeSDKClient", "query() SDK", "claude_agent_sdk import", Python agent
  framework, Anthropic agent SDK. Also use when adding custom tools, configuring permissions,
  managing agent sessions, debugging agent loops, or migrating from the raw Anthropic API to
  the Agent SDK.
version: 1.0.0
---

# Claude Agent SDK

High-level Python SDK for building autonomous Claude-powered agents with tool access, session management, and fine-grained control. Wraps the Claude Code CLI under the hood.

- GitHub: https://github.com/anthropics/claude-agent-sdk-python
- Differs from raw Anthropic API: provides tool execution, file system access, session persistence, hooks, and permission control

---

## 1. Install & Prerequisites

```bash
pip install claude-agent-sdk
```

- Python 3.10+
- `ANTHROPIC_API_KEY` env var required (used by the bundled Claude Code CLI)
- Bundles Claude Code CLI automatically — no separate install needed

```bash
python -c "from claude_agent_sdk import query, ClaudeAgentOptions; print('ok')"
```

---

## 2. Quick Start — `query()`

`query()` is an async generator streaming messages. Do **not** await it — iterate it.

```python
import asyncio
from claude_agent_sdk import query
from claude_agent_sdk.types import AssistantMessage, TextBlock, ResultMessage

async def main():
    async for message in query("Write a Python function to reverse a string"):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    print(block.text)
        elif isinstance(message, ResultMessage):
            print(f"Tokens used: {message.usage.input_tokens} in / {message.usage.output_tokens} out")

asyncio.run(main())
```

With options:

```python
from claude_agent_sdk import query, ClaudeAgentOptions

options = ClaudeAgentOptions(
    system_prompt="You are a senior Python engineer.",
    allowed_tools=["Read", "Write", "Bash"],
    max_turns=10,
    permission_mode="acceptEdits",
)

async for message in query("Refactor main.py for clarity", options=options):
    ...
```

---

## 3. ClaudeAgentOptions Reference

| Parameter | Type | Description |
|-----------|------|-------------|
| `system_prompt` | `str` | Instructions prepended to every conversation |
| `allowed_tools` | `list[str]` | Allowlist of tool names (e.g. `["Read", "Bash"]`) |
| `disallowed_tools` | `list[str]` | Blocklist of specific tools |
| `max_turns` | `int` | Max agent loop iterations before stopping |
| `permission_mode` | `str` | How permissions behave (see table below) |
| `can_use_tool` | `async callable` | Per-tool permission callback |
| `thinking` | `ThinkingConfig` | Enable extended thinking |
| `mcp_servers` | `list` | In-process MCP tool servers to attach |
| `model` | `str` | Model override (e.g. `"claude-opus-4-7"`) |
| `cwd` | `str` | Working directory for the agent |
| `plugins` | `list` | Local plugins to load |

**Permission modes:**

| Mode | Behavior |
|------|----------|
| `"default"` | Prompts user for each tool permission |
| `"acceptEdits"` | Auto-approves file edits; prompts for Bash |
| `"bypassPermissions"` | No prompts — use only in sandboxes |
| `"plan"` | Read-only analysis; blocks all writes |
| `"auto"` | Automatically decides per tool type |
| `"dontAsk"` | Denies all unspecified tools silently |

Full `can_use_tool` callback details → `references/permissions.md`

---

## 4. Message Types & Content Blocks

```python
from claude_agent_sdk.types import (
    AssistantMessage, UserMessage, ResultMessage,
    TaskStartedMessage, TaskProgressMessage,
    TextBlock, ThinkingBlock, ToolUseBlock, ToolResultBlock,
)

async for message in query("..."):
    match message:
        case AssistantMessage():
            for block in message.content:
                match block:
                    case TextBlock():
                        print(block.text)
                    case ThinkingBlock():
                        print(f"[thinking] {block.thinking}")
                    case ToolUseBlock():
                        print(f"[tool call] {block.name}({block.input})")
                    case ToolResultBlock():
                        print(f"[tool result] {block.content}")
        case ResultMessage():
            # Final message — contains cost/usage
            print(f"Cost: {message.usage.input_tokens} in / {message.usage.output_tokens} out")
        case TaskStartedMessage() | TaskProgressMessage():
            pass  # lifecycle events, usually ignored
```

`ResultMessage` is always the last message in a `query()` run. Extract it for logging costs.

---

## 5. Interactive Sessions — `ClaudeSDKClient`

Use `ClaudeSDKClient` for multi-turn conversations where you need to continue a session or interrupt mid-run.

```python
import asyncio
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
from claude_agent_sdk.types import AssistantMessage, TextBlock

async def main():
    options = ClaudeAgentOptions(
        system_prompt="You are a code assistant.",
        allowed_tools=["Read", "Write", "Edit"],
        permission_mode="acceptEdits",
    )

    async with ClaudeSDKClient(options=options) as client:
        # Turn 1
        await client.query("List all Python files in the current directory")
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        print(block.text)

        # Turn 2 — continues the same session
        await client.query("Now add type hints to main.py")
        async for message in client.receive_response():
            if isinstance(message, AssistantMessage):
                for block in message.content:
                    if isinstance(block, TextBlock):
                        print(block.text)

asyncio.run(main())
```

**Rules:**
- Always drain `receive_response()` fully before calling `query()` again
- `async with` handles `connect()` / `disconnect()` automatically
- Call `await client.interrupt()` from a separate coroutine to stop mid-run

Deep dive on interrupts, resume, and session forking → `references/client-session.md`

---

## 6. Common Patterns

### Coding Agent (file manipulation)

```python
options = ClaudeAgentOptions(
    system_prompt=(
        "You are an expert Python refactoring agent. "
        "Apply changes directly to files. Be thorough."
    ),
    allowed_tools=["Read", "Write", "Edit", "Bash"],
    permission_mode="acceptEdits",
    max_turns=20,
)

async for msg in query(f"Refactor {filepath} to use dataclasses", options=options):
    if isinstance(msg, AssistantMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                print(block.text)
```

### Read-Only / Research Agent

```python
options = ClaudeAgentOptions(
    system_prompt="Analyze code. Never modify files.",
    allowed_tools=["Read", "Bash"],
    permission_mode="plan",  # blocks all writes
)
```

### Collecting the Full Response Text

```python
async def run_and_collect(prompt: str, options: ClaudeAgentOptions) -> str:
    parts = []
    async for message in query(prompt, options=options):
        if isinstance(message, AssistantMessage):
            for block in message.content:
                if isinstance(block, TextBlock):
                    parts.append(block.text)
    return "".join(parts)
```

---

## 7. Custom In-Process Tools

Define tools with the `@tool` decorator. They run in-process (no subprocess), so they're faster and easier to debug than external MCP servers.

```python
import asyncio
from claude_agent_sdk import query, ClaudeAgentOptions
from claude_agent_sdk.tools import tool, create_sdk_mcp_server

@tool("fetch_price", "Get the current stock price for a ticker symbol", {"ticker": str})
async def fetch_price(args: dict) -> dict:
    # Replace with real API call
    price = 42.0
    return {"content": [{"type": "text", "text": f"${price:.2f}"}]}

server = create_sdk_mcp_server(
    name="finance",
    version="1.0.0",
    tools=[fetch_price],
)

options = ClaudeAgentOptions(
    mcp_servers=[server],
    # Tool name format: mcp__<server_name>__<tool_name>
    allowed_tools=["mcp__finance__fetch_price"],
)

async def main():
    async for msg in query("What is the current price of AAPL?", options=options):
        ...

asyncio.run(main())
```

**Tool return format** — always use this structure:
```python
{"content": [{"type": "text", "text": "your result here"}]}
```

**Allowed tool naming** — `mcp__<server_name>__<tool_name>` (double underscores, matches `name` field in `create_sdk_mcp_server`).

Full type system, error returns, multiple servers → `references/custom-tools.md`

---

## 8. Error Handling

```python
from claude_agent_sdk.errors import (
    ClaudeSDKError,
    CLINotFoundError,
    CLIConnectionError,
    ProcessError,
    CLIJSONDecodeError,
)

try:
    async for message in query("..."):
        ...
except CLINotFoundError:
    print("Claude Code CLI missing — run: pip install claude-agent-sdk")
except CLIConnectionError as e:
    print(f"Connection failed: {e}. Check ANTHROPIC_API_KEY.")
except ProcessError as e:
    print(f"Agent process crashed (exit {e.returncode}): {e.stderr}")
except CLIJSONDecodeError:
    print("Protocol parse error — check for SDK/CLI version mismatch")
except ClaudeSDKError as e:
    print(f"SDK error: {e}")
```

**Quick reference:**

| Error | Common Cause | Fix |
|-------|-------------|-----|
| `CLINotFoundError` | CLI binary not found | `pip install claude-agent-sdk` |
| `CLIConnectionError` | Can't connect to process | Check `ANTHROPIC_API_KEY` |
| `ProcessError` | Subprocess crashed | Inspect `e.returncode`, `e.stderr` |
| `CLIJSONDecodeError` | Deserialization failure | Update SDK: `pip install -U claude-agent-sdk` |
| `ClaudeSDKError` | Base class | Catch specific subtypes instead |

Full error hierarchy and retry patterns → `references/error-reference.md`

---

## 9. Cookbook — Copy-Paste Recipes

### Batch Processing with Concurrency Limit

```python
import asyncio
from claude_agent_sdk import query, ClaudeAgentOptions
from claude_agent_sdk.types import AssistantMessage, TextBlock

options = ClaudeAgentOptions(allowed_tools=["Read"], permission_mode="plan")
semaphore = asyncio.Semaphore(3)  # max 3 concurrent agents

async def summarize(path: str) -> str:
    async with semaphore:
        parts = []
        async for msg in query(f"Summarize the file at {path}", options=options):
            if isinstance(msg, AssistantMessage):
                for block in msg.content:
                    if isinstance(block, TextBlock):
                        parts.append(block.text)
        return "".join(parts)

async def batch(paths: list[str]) -> list[str]:
    return await asyncio.gather(*[summarize(p) for p in paths])
```

### Agent with Timeout

```python
async with asyncio.timeout(120):  # 2-minute cap
    async for msg in query("...", options=options):
        ...
```

### Cost Tracking from ResultMessage

```python
from claude_agent_sdk.types import ResultMessage

total_input = 0
total_output = 0

async for msg in query("...", options=options):
    if isinstance(msg, ResultMessage):
        total_input += msg.usage.input_tokens
        total_output += msg.usage.output_tokens

print(f"Total: {total_input} in / {total_output} out")
```

### Streaming to a Callback

```python
from typing import Callable

async def stream_to(prompt: str, on_text: Callable[[str], None], options=None):
    async for msg in query(prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    on_text(block.text)
```

---

## 10. Reference Files

| File | Contents |
|------|----------|
| `references/client-session.md` | `ClaudeSDKClient` session lifecycle, `interrupt()` patterns, non-context-manager usage |
| `references/custom-tools.md` | `@tool` type system, error returns, composing multiple MCP servers, full examples |
| `references/permissions.md` | `can_use_tool` callback signature, `PermissionResultAllow/Deny`, `PreToolUse`/`PostToolUse` hooks |
| `references/session-management.md` | `list_sessions()`, `fork_session()`, `tag_session()`, checkpoint-and-resume patterns |
| `references/agent-definitions.md` | `AgentDefinition`, multi-agent orchestration, orchestrator + specialist patterns |
| `references/error-reference.md` | Full error hierarchy, per-type properties, exponential backoff retry pattern |
| `references/tracing-and-observability.md` | OpenTelemetry setup, `ThinkingConfig`, usage logging |
