# AgentDefinition and Multi-Agent Patterns

`AgentDefinition` lets you declare named specialist agents with their own system prompts and tool access. Reference them by `@name` in prompts to invoke them.

---

## AgentDefinition

```python
from claude_agent_sdk import AgentDefinition

code_reviewer = AgentDefinition(
    name="code_reviewer",
    description="Reviews Python code for bugs, performance, and security issues",
    system_prompt=(
        "You are an expert Python code reviewer. "
        "Focus on correctness, performance, and security. "
        "Be specific: quote the problematic line and explain why it is a problem."
    ),
    tools=["Read", "Grep"],
)
```

| Field | Type | Description |
|-------|------|-------------|
| `name` | `str` | Agent identifier (used in `@name` references) |
| `description` | `str` | Shown to the orchestrator when selecting agents |
| `system_prompt` | `str` | Instructions for this specialist agent |
| `tools` | `list[str]` | Tool allowlist for this agent |
| `model` | `str` | Optional model override |

---

## Registering Agents

Pass a list of `AgentDefinition` objects to `ClaudeAgentOptions`:

```python
from claude_agent_sdk import query, ClaudeAgentOptions

options = ClaudeAgentOptions(
    agents=[code_reviewer, doc_writer, test_generator],
)

async for msg in query("@code_reviewer Please review src/auth.py", options=options):
    ...
```

---

## AgentDefinition vs. ClaudeAgentOptions

| Use case | Recommended approach |
|----------|---------------------|
| Single task, one role | `ClaudeAgentOptions` with `system_prompt` |
| Multiple specialists, one orchestrator | `AgentDefinition` list in `ClaudeAgentOptions` |
| Loading agents from `.claude/agents/` files | `AgentDefinition` from filesystem |

---

## Loading Agents from Filesystem

Agent definitions can live as `.md` files in `.claude/agents/` (per-project) or `~/.claude/agents/` (global). The SDK picks them up automatically.

```
.claude/agents/
  code_reviewer.md
  doc_writer.md
  test_generator.md
```

Each file is a markdown document with frontmatter:

```markdown
---
name: code_reviewer
description: Reviews Python code for bugs and security
tools: Read, Grep
---

You are an expert Python code reviewer...
```

---

## Multi-Agent Orchestration Pattern

An orchestrator agent coordinates specialists. The orchestrator sees all agent descriptions and routes tasks accordingly.

```python
from claude_agent_sdk import AgentDefinition, ClaudeAgentOptions, query

code_reviewer = AgentDefinition(
    name="code_reviewer",
    description="Reviews code for bugs, security issues, and performance problems",
    system_prompt="You are an expert code reviewer. Be specific and actionable.",
    tools=["Read", "Grep"],
)

doc_writer = AgentDefinition(
    name="doc_writer",
    description="Writes and updates technical documentation and docstrings",
    system_prompt="You are a technical writer. Write clear, concise documentation.",
    tools=["Read", "Write", "Edit"],
)

test_generator = AgentDefinition(
    name="test_generator",
    description="Generates pytest test cases for Python functions and classes",
    system_prompt="You are a test engineer. Write thorough pytest tests with edge cases.",
    tools=["Read", "Write"],
)

options = ClaudeAgentOptions(
    system_prompt=(
        "You are an engineering lead. For each source file provided:\n"
        "1. Delegate to @code_reviewer to review it\n"
        "2. Delegate to @doc_writer to write docstrings\n"
        "3. Delegate to @test_generator to write tests\n"
        "Coordinate all three agents, then summarize the changes."
    ),
    agents=[code_reviewer, doc_writer, test_generator],
    allowed_tools=["Read", "Write", "Edit", "Grep"],
    permission_mode="acceptEdits",
)

async for msg in query("Process src/auth.py", options=options):
    ...
```

---

## Passing Context Between Agents

### Via Explicit Message Content

The simplest approach: include the prior agent's output in the next prompt.

```python
review_output = ""
async for msg in query("@code_reviewer Review src/main.py", options=options):
    if isinstance(msg, AssistantMessage):
        for block in msg.content:
            if isinstance(block, TextBlock):
                review_output += block.text

async for msg in query(
    f"@doc_writer Update docstrings in src/main.py. "
    f"The code review found these issues: {review_output}",
    options=options,
):
    ...
```

### Via Session Forking

Run the first agent in a session, then fork that session for each specialist so they all have the same starting context.

```python
from claude_agent_sdk import fork_session, ClaudeSDKClient

async with ClaudeSDKClient(options=base_options) as client:
    await client.query("Analyze the codebase structure")
    async for msg in client.receive_response():
        pass
    base_session_id = client.session_id

# Each specialist gets the analysis context
review_fork = await fork_session(base_session_id, name="review")
docs_fork = await fork_session(base_session_id, name="docs")
```

---

## Specialist Agent Cookbook

### Security Auditor

```python
AgentDefinition(
    name="security_auditor",
    description="Audits code for OWASP Top 10 vulnerabilities and secrets exposure",
    system_prompt=(
        "You are a security engineer. Find: SQL injection, XSS, SSRF, "
        "hardcoded secrets, insecure deserialization, and auth bypasses. "
        "Report each finding with file, line, severity (CRITICAL/HIGH/MEDIUM/LOW), "
        "and a concrete fix."
    ),
    tools=["Read", "Grep"],
)
```

### Dependency Checker

```python
AgentDefinition(
    name="dep_checker",
    description="Checks for outdated or vulnerable Python dependencies",
    system_prompt="Run pip-audit and pip list --outdated. Report findings clearly.",
    tools=["Bash"],
)
```

### Changelog Writer

```python
AgentDefinition(
    name="changelog_writer",
    description="Writes CHANGELOG entries from git diffs and commit messages",
    system_prompt=(
        "Read git log and git diff. Write a CHANGELOG entry in Keep-a-Changelog format. "
        "Group changes by: Added, Changed, Fixed, Removed."
    ),
    tools=["Bash", "Read", "Write"],
)
```
