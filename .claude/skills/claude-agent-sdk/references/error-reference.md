# Error Reference

All SDK errors inherit from `ClaudeSDKError`. Catch specific subtypes first; only catch the base class as a fallback.

---

## Error Hierarchy

```
ClaudeSDKError
├── CLINotFoundError          — CLI binary cannot be located
├── CLIConnectionError        — Failed to establish connection to CLI process
├── ProcessError              — CLI subprocess exited with non-zero code
└── CLIJSONDecodeError        — Failed to parse message from CLI output
```

---

## Error Types

### CLINotFoundError

**When:** The bundled Claude Code CLI binary is missing or the `cli_path` override points to a nonexistent file.

**Properties:** None beyond the message.

**Fix:**
```bash
pip install --upgrade claude-agent-sdk
```

Or specify an explicit path:
```python
options = ClaudeAgentOptions(cli_path="/usr/local/bin/claude")
```

---

### CLIConnectionError

**When:** The SDK can spawn the process but fails to establish the IPC channel. Usually caused by missing `ANTHROPIC_API_KEY` or network issues.

**Properties:** `str(e)` contains the error message.

**Fix:**
```bash
export ANTHROPIC_API_KEY="sk-ant-..."
```

```python
except CLIConnectionError as e:
    print(f"Connection failed: {e}")
    # Check: os.environ.get("ANTHROPIC_API_KEY")
```

---

### ProcessError

**When:** The agent subprocess exits with a non-zero return code mid-run. May indicate an API error, resource exhaustion, or an unhandled exception in a custom tool.

**Properties:**
- `e.returncode` — exit code from the subprocess
- `e.stderr` — stderr output (most useful for debugging)
- `e.stdout` — stdout output

```python
except ProcessError as e:
    print(f"Exit code: {e.returncode}")
    print(f"Stderr: {e.stderr}")
```

---

### CLIJSONDecodeError

**When:** The SDK receives a message from the CLI that cannot be parsed as JSON. Usually a version mismatch between the `claude-agent-sdk` package and the bundled CLI.

**Fix:**
```bash
pip install --upgrade claude-agent-sdk
```

---

## Full Handler Example

```python
from claude_agent_sdk.errors import (
    ClaudeSDKError,
    CLINotFoundError,
    CLIConnectionError,
    ProcessError,
    CLIJSONDecodeError,
)

try:
    async for message in query("...", options=options):
        handle(message)
except CLINotFoundError:
    print("Claude Code CLI missing — run: pip install claude-agent-sdk")
except CLIConnectionError as e:
    print(f"Connection failed: {e}\nCheck ANTHROPIC_API_KEY.")
except ProcessError as e:
    print(f"Agent process crashed (exit {e.returncode}):\n{e.stderr}")
except CLIJSONDecodeError:
    print("Protocol parse error — run: pip install --upgrade claude-agent-sdk")
except ClaudeSDKError as e:
    print(f"Unexpected SDK error: {type(e).__name__}: {e}")
```

---

## Retry Pattern for Transient Errors

`CLIConnectionError` can be transient (network blip, API rate limit). Use exponential backoff:

```python
import asyncio
import random
from claude_agent_sdk.errors import CLIConnectionError

async def query_with_retry(prompt: str, options, max_attempts: int = 4):
    for attempt in range(max_attempts):
        try:
            results = []
            async for msg in query(prompt, options=options):
                results.append(msg)
            return results
        except CLIConnectionError as e:
            if attempt == max_attempts - 1:
                raise
            delay = (2 ** attempt) + random.uniform(0, 1)
            print(f"Connection error (attempt {attempt + 1}), retrying in {delay:.1f}s: {e}")
            await asyncio.sleep(delay)
```

---

## Common Mistake: Over-Broad Catching

```python
# BAD — swallows all errors, hides bugs
except ClaudeSDKError:
    pass

# GOOD — catch specific types, re-raise unexpected ones
except CLINotFoundError:
    install_cli()
except CLIConnectionError as e:
    log_and_alert(e)
    raise  # re-raise after logging
```
