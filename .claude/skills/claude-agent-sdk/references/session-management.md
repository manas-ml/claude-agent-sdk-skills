# Session Management

Sessions persist conversation history. Use them to resume interrupted jobs, create variants via forking, and organize runs with tags and names.

---

## Listing Sessions

```python
from claude_agent_sdk import list_sessions

sessions = await list_sessions()
for session in sessions:
    print(f"{session.id}: {session.name} ({session.created_at})")
```

Filter options:
```python
# Filter by tag
sessions = await list_sessions(tags=["production", "important"])

# Limit results
sessions = await list_sessions(limit=20)
```

---

## Getting Session Details

```python
from claude_agent_sdk import get_session_info, get_session_messages

# Metadata only
info = await get_session_info(session_id="abc123")
print(f"Name: {info.name}, Tags: {info.tags}, Created: {info.created_at}")

# Full message history
messages = await get_session_messages(session_id="abc123")
for msg in messages:
    print(f"{msg.role}: {msg.content}")
```

---

## Organizing Sessions

```python
from claude_agent_sdk import rename_session, tag_session

await rename_session(session_id="abc123", new_name="Q1 Code Review")
await tag_session(session_id="abc123", tags=["production", "q1-2026"])
```

---

## Forking Sessions

Creates a new session branched from an existing one. The fork starts with the same conversation history up to that point.

```python
from claude_agent_sdk import fork_session

new_session_id = await fork_session(
    session_id="abc123",
    name="Variant B — aggressive refactor",
)
```

---

## Deleting Sessions

```python
from claude_agent_sdk import delete_session

await delete_session(session_id="abc123")
```

---

## Pattern: Checkpoint-and-Resume

Save the session ID after each phase so long-running jobs can be resumed on failure.

```python
import json
import os
from claude_agent_sdk import ClaudeSDKClient, ClaudeAgentOptions

CHECKPOINT_FILE = ".agent_session_id"

async def run_with_checkpoint(prompt: str, options: ClaudeAgentOptions):
    client = ClaudeSDKClient(options=options)

    # Resume if checkpoint exists
    if os.path.exists(CHECKPOINT_FILE):
        with open(CHECKPOINT_FILE) as f:
            session_id = f.read().strip()
        await client.connect(session_id=session_id)
        print(f"Resuming session {session_id}")
    else:
        await client.connect()
        # Save session ID immediately after connect
        with open(CHECKPOINT_FILE, "w") as f:
            f.write(client.session_id)

    try:
        await client.query(prompt)
        async for msg in client.receive_response():
            ...
    finally:
        await client.disconnect()
        os.remove(CHECKPOINT_FILE)
```

---

## Pattern: A/B Testing with Forks

Run two variants of the same session to compare outcomes.

```python
from claude_agent_sdk import fork_session, ClaudeSDKClient, ClaudeAgentOptions
import asyncio

async def run_variant(session_id: str, additional_prompt: str, options) -> str:
    async with ClaudeSDKClient(options=options) as client:
        await client.connect(session_id=session_id)
        await client.query(additional_prompt)
        parts = []
        async for msg in client.receive_response():
            ...
        return "".join(parts)

async def ab_test(base_session_id: str, options):
    fork_a = await fork_session(base_session_id, name="Variant A")
    fork_b = await fork_session(base_session_id, name="Variant B")

    result_a, result_b = await asyncio.gather(
        run_variant(fork_a, "Be concise", options),
        run_variant(fork_b, "Be comprehensive", options),
    )
    return result_a, result_b
```

---

## Session Store Backends

For production workloads, sessions can be persisted to external backends. The SDK supports adapters for:

- **Local disk** (default)
- **PostgreSQL** — `examples/session_stores/postgres_example.py`
- **Redis** — `examples/session_stores/redis_example.py`
- **S3** — `examples/session_stores/s3_example.py`

```python
from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk.session_stores import PostgresSessionStore

store = PostgresSessionStore(dsn="postgresql://localhost/sessions")
options = ClaudeAgentOptions(session_store=store)
```
