# Permissions, Hooks, and Access Control

Three mechanisms for controlling what the agent can do: permission modes, `can_use_tool` callbacks, and lifecycle hooks.

---

## Permission Modes

Set via `ClaudeAgentOptions(permission_mode=...)`:

| Mode | File Reads | File Writes | Bash | Custom Tools |
|------|-----------|------------|------|-------------|
| `"default"` | prompts | prompts | prompts | prompts |
| `"acceptEdits"` | auto ✓ | auto ✓ | prompts | auto ✓ |
| `"bypassPermissions"` | auto ✓ | auto ✓ | auto ✓ | auto ✓ |
| `"plan"` | auto ✓ | blocks ✗ | blocks ✗ | auto ✓ |
| `"auto"` | auto ✓ | auto ✓ | auto ✓ | auto ✓ |
| `"dontAsk"` | blocks ✗ | blocks ✗ | blocks ✗ | blocks ✗ |

Use `"bypassPermissions"` only in sandboxed environments. For production automation, use `"acceptEdits"` or a `can_use_tool` callback.

---

## can_use_tool Callback

Fine-grained, programmatic permission control. Called before every tool use.

```python
from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny, ClaudeAgentOptions

async def my_permission_callback(tool_name: str, tool_input: dict, context) -> PermissionResultAllow | PermissionResultDeny:
    return PermissionResultAllow()

options = ClaudeAgentOptions(
    permission_mode="default",
    can_use_tool=my_permission_callback,
)
```

### PermissionResultAllow

```python
# Simple allow
return PermissionResultAllow()

# Allow but modify the tool input before execution
return PermissionResultAllow(updated_input={**tool_input, "path": safe_path})
```

### PermissionResultDeny

```python
return PermissionResultDeny(reason="Reason shown to Claude explaining the denial")
```

---

## Common Permission Patterns

### Allowlist Specific Tools

```python
ALLOWED = {"Read", "Glob", "Grep", "mcp__finance__fetch_price"}

async def allowlist_callback(tool_name, tool_input, context):
    if tool_name in ALLOWED:
        return PermissionResultAllow()
    return PermissionResultDeny(reason=f"{tool_name} is not in the allowed tool list")
```

### Block Dangerous Bash Commands

```python
DANGEROUS = ["rm -rf", "sudo", "dd ", "mkfs", "> /dev/"]

async def safe_bash(tool_name, tool_input, context):
    if tool_name != "Bash":
        return PermissionResultAllow()
    cmd = tool_input.get("command", "")
    for pattern in DANGEROUS:
        if pattern in cmd:
            return PermissionResultDeny(reason=f"Command contains blocked pattern: {pattern!r}")
    return PermissionResultAllow()
```

### Restrict File Writes to a Safe Directory

```python
import os

SAFE_DIR = "/tmp/agent-workspace"

async def safe_write(tool_name, tool_input, context):
    if tool_name not in ("Write", "Edit"):
        return PermissionResultAllow()
    path = tool_input.get("path", "") or tool_input.get("file_path", "")
    abs_path = os.path.abspath(path)
    if not abs_path.startswith(SAFE_DIR):
        safe_path = os.path.join(SAFE_DIR, os.path.basename(abs_path))
        return PermissionResultAllow(updated_input={**tool_input, "path": safe_path})
    return PermissionResultAllow()
```

### Read-Only with Callback

```python
READ_ONLY = {"Read", "Glob", "Grep", "Bash"}  # Bash for read commands only

async def readonly_callback(tool_name, tool_input, context):
    if tool_name in READ_ONLY:
        if tool_name == "Bash":
            cmd = tool_input.get("command", "")
            if any(w in cmd for w in ["write", "rm", "mv", "cp", ">"]):
                return PermissionResultDeny(reason="Write operations not allowed")
        return PermissionResultAllow()
    return PermissionResultDeny(reason=f"Tool {tool_name} not allowed in read-only mode")
```

---

## Lifecycle Hooks

Hooks intercept specific agent lifecycle events. Configured as a list in `ClaudeAgentOptions`.

```python
from claude_agent_sdk import ClaudeAgentOptions

options = ClaudeAgentOptions(
    hooks=[
        {
            "matcher": {"toolName": "Bash"},
            "hooks": {
                "PreToolUse": pre_bash_hook,
                "PostToolUse": post_bash_hook,
            }
        }
    ]
)
```

### PreToolUse Hook

Called before a tool executes. Can deny the tool use.

```python
from claude_agent_sdk import PreToolUseHookInput

async def pre_bash_hook(input_data: PreToolUseHookInput, context) -> dict:
    command = input_data["tool_input"].get("command", "")
    if "curl" in command and "malicious.com" in command:
        return {
            "hookSpecificOutput": {
                "permissionDecision": "deny",
                "reason": "Blocked outbound request to untrusted host"
            }
        }
    return {}  # Empty dict = allow
```

### PostToolUse Hook

Called after a tool executes. Use for logging, auditing, or cleanup.

```python
async def post_bash_hook(input_data: dict, context) -> dict:
    print(f"[audit] Bash ran: {input_data['tool_input'].get('command')}")
    print(f"[audit] Exit code: {input_data.get('tool_result', {}).get('exit_code')}")
    return {}  # PostToolUse hooks return value is ignored
```

### Hook Matcher Options

```python
# Match by tool name
{"matcher": {"toolName": "Bash"}}

# Match all tools
{"matcher": {}}

# Match multiple tools (one hook entry per tool)
[
    {"matcher": {"toolName": "Write"}, "hooks": {"PreToolUse": write_hook}},
    {"matcher": {"toolName": "Bash"}, "hooks": {"PreToolUse": bash_hook}},
]
```
