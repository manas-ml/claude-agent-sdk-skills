# Custom In-Process Tools

The `@tool` decorator and `create_sdk_mcp_server()` let you define tools that run inside the Python process — no subprocess, no port, no separate server lifecycle.

---

## @tool Decorator

```python
from claude_agent_sdk.tools import tool

@tool(name, description, parameters)
async def my_tool(args: dict) -> dict:
    ...
```

| Argument | Type | Description |
|----------|------|-------------|
| `name` | `str` | Tool identifier (used in `allowed_tools`) |
| `description` | `str` | Natural language description for Claude |
| `parameters` | `dict[str, type]` | Parameter names → Python types |

**Supported parameter types:** `str`, `int`, `float`, `bool`, `list`, `dict`

---

## Tool Return Format

Always return a dict with a `content` list:

```python
# Text result
return {"content": [{"type": "text", "text": "your result here"}]}

# Multiple content items
return {
    "content": [
        {"type": "text", "text": "Summary: found 3 results"},
        {"type": "text", "text": "Details: ..."},
    ]
}
```

---

## Returning Errors from Tools

Return an error as text (do not raise — Claude will handle the error gracefully):

```python
@tool("lookup_record", "Fetch a database record by ID", {"record_id": str})
async def lookup_record(args: dict) -> dict:
    record = await db.get(args["record_id"])
    if record is None:
        return {"content": [{"type": "text", "text": f"Error: record {args['record_id']} not found"}]}
    return {"content": [{"type": "text", "text": record.to_json()}]}
```

Only raise exceptions for unexpected internal errors (bugs, not user errors).

---

## Sync vs. Async Tools

Both work. Prefer async for I/O-bound tools.

```python
# Async (preferred for network/disk I/O)
@tool("fetch_url", "Fetch content from a URL", {"url": str})
async def fetch_url(args: dict) -> dict:
    async with httpx.AsyncClient() as client:
        resp = await client.get(args["url"])
    return {"content": [{"type": "text", "text": resp.text}]}

# Sync (acceptable for CPU-bound or trivial operations)
@tool("add", "Add two numbers", {"a": float, "b": float})
def add(args: dict) -> dict:
    return {"content": [{"type": "text", "text": str(args["a"] + args["b"])}]}
```

---

## create_sdk_mcp_server()

```python
from claude_agent_sdk.tools import create_sdk_mcp_server

server = create_sdk_mcp_server(
    name="my_tools",      # Used in allowed_tools: mcp__my_tools__<tool_name>
    version="1.0.0",
    tools=[tool1, tool2, tool3],
    description="Optional human-readable description",
)
```

Pass it via `ClaudeAgentOptions.mcp_servers`:

```python
options = ClaudeAgentOptions(
    mcp_servers=[server],
    allowed_tools=["mcp__my_tools__tool1", "mcp__my_tools__tool2"],
)
```

---

## Composing Multiple Servers

Pass a list to `mcp_servers`. Each server has its own namespace.

```python
finance_server = create_sdk_mcp_server(name="finance", version="1.0.0", tools=[fetch_price, get_balance])
search_server = create_sdk_mcp_server(name="search", version="1.0.0", tools=[web_search, find_docs])

options = ClaudeAgentOptions(
    mcp_servers=[finance_server, search_server],
    allowed_tools=[
        "mcp__finance__fetch_price",
        "mcp__finance__get_balance",
        "mcp__search__web_search",
    ],
)
```

---

## Full Example: Web Search Tool

```python
import httpx
from claude_agent_sdk import query, ClaudeAgentOptions
from claude_agent_sdk.tools import tool, create_sdk_mcp_server

@tool(
    "web_search",
    "Search the web and return a summary of results",
    {"query": str, "max_results": int},
)
async def web_search(args: dict) -> dict:
    search_query = args["query"]
    max_results = args.get("max_results", 5)
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://api.duckduckgo.com/",
            params={"q": search_query, "format": "json"},
        )
    data = resp.json()
    results = data.get("RelatedTopics", [])[:max_results]
    text = "\n".join(r.get("Text", "") for r in results if "Text" in r)
    return {"content": [{"type": "text", "text": text or "No results found"}]}

server = create_sdk_mcp_server(name="search", version="1.0.0", tools=[web_search])
options = ClaudeAgentOptions(
    mcp_servers=[server],
    allowed_tools=["mcp__search__web_search"],
)

import asyncio
asyncio.run(query_and_print("Search for the latest Python 3.14 features", options))
```

---

## Full Example: Database Lookup Tool

```python
import asyncpg

@tool("query_db", "Run a read-only SQL query and return results as JSON", {"sql": str})
async def query_db(args: dict) -> dict:
    conn = await asyncpg.connect(dsn="postgresql://localhost/mydb")
    try:
        rows = await conn.fetch(args["sql"])
        result = [dict(r) for r in rows]
        return {"content": [{"type": "text", "text": str(result)}]}
    except Exception as e:
        return {"content": [{"type": "text", "text": f"Query error: {e}"}]}
    finally:
        await conn.close()
```

---

## Tool Naming Convention

`allowed_tools` entries for custom tools follow the pattern:

```
mcp__<server_name>__<tool_name>
```

- `server_name` — the `name` argument passed to `create_sdk_mcp_server()`
- `tool_name` — the `name` argument passed to `@tool()`
- Double underscores on both sides

Built-in tools use plain names: `"Read"`, `"Write"`, `"Edit"`, `"Bash"`, `"Grep"`, `"Glob"`.
