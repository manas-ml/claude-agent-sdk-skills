# ClaudeSDKClient — Interactive Sessions

`ClaudeSDKClient` maintains a persistent conversation session, enabling multi-turn interactions and mid-run interrupts. Use it instead of repeated `query()` calls when you need conversation history to carry over.

---

## Session Lifecycle

```
connect() ──► query() ──► receive_response() ──► query() ──► ... ──► disconnect()
                │                │
                │           interrupt() (from another coroutine)
                └── (session persists between query() calls)
```

---

## Context Manager Usage (Recommended)

`async with` calls `connect()` on entry and `disconnect()` on exit automatically.

```python
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions
from claude_agent_sdk.types import AssistantMessage, TextBlock

options = ClaudeAgentOptions(
    system_prompt="You are a code assistant.",
    allowed_tools=["Read", "Write", "Edit"],
    permission_mode="acceptEdits",
)

async with ClaudeSDKClient(options=options) as client:
    await client.query("What does main.py do?")
    async for msg in client.receive_response():
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    print(block.text)

    await client.query("Refactor the parse() function to be more readable")
    async for msg in client.receive_response():
        ...
```

---

## Manual connect() / disconnect()

Use when the session lifetime needs to outlive a single function scope.

```python
client = ClaudeSDKClient(options=options)
await client.connect()

try:
    await client.query("Start a long analysis...")
    async for msg in client.receive_response():
        ...
finally:
    await client.disconnect()
```

---

## interrupt() — Stopping a Running Agent

`interrupt()` sends a signal to stop the current agent turn. Call it from a separate coroutine; it is a no-op if no turn is active.

```python
import asyncio
from claude_agent_sdk import ClaudeSDKClient

async def main():
    async with ClaudeSDKClient() as client:
        await client.query("Write a comprehensive 10,000-word essay")

        # Interrupt after 2 seconds
        async def cancel_after_delay():
            await asyncio.sleep(2.0)
            await client.interrupt()

        interrupt_task = asyncio.create_task(cancel_after_delay())

        async for msg in client.receive_response():
            # Will stop early when interrupted
            ...

        interrupt_task.cancel()
```

**Signal handler pattern:**

```python
import signal
import asyncio

client = ClaudeSDKClient(options=options)

def handle_sigint(sig, frame):
    asyncio.get_event_loop().create_task(client.interrupt())

signal.signal(signal.SIGINT, handle_sigint)
```

---

## Draining receive_response() Is Required

Never call `query()` again without fully consuming `receive_response()` first. Leaving messages unconsumed corrupts the session state.

```python
# WRONG — calling query() before draining
await client.query("question 1")
msg1 = await client.receive_response().__anext__()  # partial drain
await client.query("question 2")  # undefined behavior

# CORRECT
await client.query("question 1")
async for msg in client.receive_response():  # drain fully
    handle(msg)
await client.query("question 2")
```

---

## receive_messages() vs receive_response()

| Method | Behavior |
|--------|----------|
| `receive_response()` | Yields messages until `ResultMessage`; then stops |
| `receive_messages()` | Yields all messages indefinitely — you must break manually |

`receive_response()` is usually what you want. Use `receive_messages()` only when processing lifecycle events (`TaskStartedMessage`, `TaskProgressMessage`) alongside content.

---

## Mid-Session Model and Permission Changes

```python
async with ClaudeSDKClient(options=options) as client:
    await client.set_model("claude-opus-4-7")
    await client.set_permission_mode("bypassPermissions")

    await client.query("...")
    async for msg in client.receive_response():
        ...
```

---

## Context Usage and MCP Status

```python
usage = await client.get_context_usage()
print(f"Tokens: {usage}")

mcp_status = await client.get_mcp_status()
for server_name, status in mcp_status.items():
    if not status.connected:
        await client.reconnect_mcp_server(server_name)
```
