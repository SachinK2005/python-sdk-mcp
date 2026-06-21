# Alignment: MCP Server Controls (Timeout & Rate Limiting)

**Source:** Problem statement - implementing timeout and rate-limit controls for MCP servers
**Started:** 2026-06-21
**Status:** 🟢 Aligned

---

## Items

### 1. Timeout Control is Already Implemented
**Claim:** MCP tools can be configured with `timeout_seconds` to fail gracefully with `isError=True` after exceeding the time limit.
**Prerequisites:** `Tool` model fields, `_MoveOnAfterTimeoutController`, `_ToolTimeoutError`

- [ ] Accepted

---

### 2. Rate Limit Control is Already Implemented
**Claim:** MCP tools can be configured with `rate_limit` and `rate_limit_window_seconds` to fail gracefully with `isError=True` after N calls in the configured window.
**Prerequisites:** `_ToolRateLimiter`, `_ToolRateLimitError`, rate limit validation in `model_post_init`

- [ ] Accepted

---

### 3. Controls Compose Independently or Together
**Claim:** Timeout and rate-limit controls can be applied independently or together on the same tool, with both checks executing in the correct order (rate limit first, then timeout).
**Prerequisites:** `Tool.run()` execution flow (lines 192-220), test `test_call_tool_timeout_and_rate_limit_can_be_combined`

- [ ] Accepted

---

### 4. Error Messages are Meaningful and Actionable
**Claim:** Both timeout and rate-limit errors include the tool name, limit values, and for rate-limit, a `retry_after_seconds` value.
**Prerequisites:** `_ToolTimeoutError.__init__`, `_ToolRateLimitError.__init__`

- [ ] Accepted

---

### 5. Thread-Safe Rate Limiting Using Sliding Window
**Claim:** Rate limiting uses a thread-safe sliding window algorithm with `anyio.Lock` and a deque of timestamps.
**Prerequisites:** `_ToolRateLimiter` implementation (lines 63-82)

- [ ] Accepted

---

## Q&A Log

*No prerequisites needed - user indicated they lack prior knowledge of the codebase.*

## Decisions / Waivers

- All items confirmed: Features exist in `src/mcp/server/mcpserver/tools/base.py`
- **Discovery:** Found race condition in `_ToolRateLimiter.acquire()` (time captured outside lock)
- **Next step:** Review `docs/mcp-servers-controls-plan.md` for fix recommendations