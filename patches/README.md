# Patches to installed packages

## baf-4.6.1-openai-responses-api.patch

For the BESSER Agentic Framework (`besser-agentic-framework==4.6.1`, package `baf`).

**What it fixes.** BAF's OpenAI wrapper (`LLMOpenAI`) only calls the Chat Completions API. Some OpenAI
models, such as `gpt-6.2-sol`, accept function tools only through the Responses API (`/v1/responses`)
and reject `reasoning_effort: "none"`, so a reasoning state with tools fails with a 400 error. The patch
adds opt-in Responses API support:

- `baf/nlp/llm/llm_openai_api.py`: `parameters={"api": "responses", ...}` makes `LLMOpenAI` call
  `client.responses.create`. Chat-style messages and tool schemas are converted to Responses input items
  (`function_call`, `function_call_output`) and flat function tools (`strict: false`, like Chat
  Completions). `reasoning_effort` becomes `reasoning.effort`, `max_tokens` / `max_completion_tokens`
  become `max_output_tokens`. `predict`, `chat` and `intent_classification` follow the same setting.
  Without `"api"`, or with `"api": "chat_completions"`, nothing changes.
- `baf/nlp/llm/llm.py`: `LLMResponse` gets an optional `provider_items` field.
- `baf/library/state/reasoning_state_library.py`: the reasoning loop keeps those items on the assistant
  tool-call message, so the model's reasoning and `function_call` items are sent back with the tool
  results, which the Responses API requires for reasoning models.

Usage in the agent model (see `app/build_app.py`):

```python
agent.new_llm(name="gpt-6.2-sol", provider="openai",
              parameters={"api": "responses", "reasoning_effort": "low"})
```

**How to apply** (from the repository root, into the agent's virtual environment):

```bash
cd .venv-agent/lib/python3.11/site-packages
patch -p1 --dry-run < ../../../../patches/baf-4.6.1-openai-responses-api.patch   # check first
patch -p1 < ../../../../patches/baf-4.6.1-openai-responses-api.patch
```

Re-apply it after reinstalling or upgrading `besser-agentic-framework`. To undo it, run the same command
with `-R`. It needs `openai>=1.66` (the version with `client.responses`); `.venv-agent` has 1.93.0.
