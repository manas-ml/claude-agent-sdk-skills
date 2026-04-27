# Tracing and Observability

---

## Cost Tracking with ResultMessage

`ResultMessage` is always the final message in a `query()` run and contains token usage.

```python
from claude_agent_sdk.types import AssistantMessage, TextBlock, ResultMessage

total_in, total_out = 0, 0

async for msg in query("...", options=options):
    if isinstance(msg, ResultMessage):
        total_in += msg.usage.input_tokens
        total_out += msg.usage.output_tokens

print(f"Tokens: {total_in} in / {total_out} out")
# Rough cost estimate (varies by model):
# claude-sonnet: ~$3/M input, ~$15/M output
cost_usd = (total_in * 3 + total_out * 15) / 1_000_000
print(f"Estimated cost: ${cost_usd:.4f}")
```

### Logging to a Metrics Store

```python
import time
from claude_agent_sdk.types import ResultMessage
import datadog  # or prometheus_client, statsd, etc.

async def tracked_query(prompt: str, options, task_name: str):
    start = time.monotonic()
    async for msg in query(prompt, options=options):
        if isinstance(msg, ResultMessage):
            elapsed = time.monotonic() - start
            datadog.statsd.gauge(f"agent.tokens.input", msg.usage.input_tokens, tags=[f"task:{task_name}"])
            datadog.statsd.gauge(f"agent.tokens.output", msg.usage.output_tokens, tags=[f"task:{task_name}"])
            datadog.statsd.timing(f"agent.duration_ms", elapsed * 1000, tags=[f"task:{task_name}"])
```

---

## Extended Thinking with ThinkingConfig

Enable extended thinking for complex reasoning tasks. The model shows its work before answering.

```python
from claude_agent_sdk import query, ClaudeAgentOptions
from claude_agent_sdk.types import ThinkingConfig, ThinkingBlock

options = ClaudeAgentOptions(
    thinking=ThinkingConfig(
        type="enabled",
        budget_tokens=8000,   # Max tokens for the thinking phase
        display="text",       # Show summarized thinking in output
    ),
    model="claude-opus-4-7",  # Extended thinking works best with Opus
)

async for msg in query("Design a fault-tolerant distributed cache", options=options):
    if isinstance(msg, AssistantMessage):
        for block in msg.content:
            match block:
                case ThinkingBlock():
                    print(f"[thinking]\n{block.thinking}\n")
                case TextBlock():
                    print(f"[answer]\n{block.text}\n")
```

**When to use extended thinking:**
- Multi-step reasoning (algorithm design, architecture decisions)
- Code that requires careful analysis before writing
- Tasks where getting it right matters more than getting it fast

`budget_tokens` is a ceiling, not a fixed allocation. Set it relative to task complexity: 2000 for simple reasoning, 8000–16000 for complex architecture.

---

## OpenTelemetry Distributed Tracing

The SDK propagates W3C trace context to the CLI subprocess automatically. Any active span in your process is linked to the agent's internal spans.

### Setup

```bash
pip install opentelemetry-sdk opentelemetry-exporter-otlp
```

```python
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter

# Configure OTLP exporter (Jaeger, Honeycomb, Datadog, etc.)
provider = TracerProvider()
provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint="http://localhost:4317")))
trace.set_tracer_provider(provider)
```

### Wrapping query() in a Traced Function

```python
from opentelemetry import trace

tracer = trace.get_tracer("my_agent_app")

async def traced_query(prompt: str, options, task_name: str):
    with tracer.start_as_current_span(f"agent.{task_name}") as span:
        span.set_attribute("agent.prompt_length", len(prompt))
        span.set_attribute("agent.model", options.model or "default")

        async for msg in query(prompt, options=options):
            if isinstance(msg, ResultMessage):
                span.set_attribute("agent.input_tokens", msg.usage.input_tokens)
                span.set_attribute("agent.output_tokens", msg.usage.output_tokens)
            yield msg
```

### Trace Attributes to Set

| Attribute | Value | Why |
|-----------|-------|-----|
| `agent.task_name` | string | Identify which agent job this is |
| `agent.model` | model ID | Track model usage distribution |
| `agent.input_tokens` | int | Cost attribution |
| `agent.output_tokens` | int | Cost attribution |
| `agent.permission_mode` | string | Audit trail |
| `agent.duration_ms` | float | Latency tracking |

---

## Structured Logging

```python
import json
import logging
from claude_agent_sdk.types import ResultMessage, AssistantMessage

logger = logging.getLogger("agent")

async def logged_query(prompt: str, options, run_id: str):
    logger.info(json.dumps({"event": "agent_start", "run_id": run_id, "prompt_len": len(prompt)}))

    try:
        async for msg in query(prompt, options=options):
            if isinstance(msg, ResultMessage):
                logger.info(json.dumps({
                    "event": "agent_complete",
                    "run_id": run_id,
                    "input_tokens": msg.usage.input_tokens,
                    "output_tokens": msg.usage.output_tokens,
                }))
            yield msg
    except Exception as e:
        logger.error(json.dumps({"event": "agent_error", "run_id": run_id, "error": str(e), "type": type(e).__name__}))
        raise
```
