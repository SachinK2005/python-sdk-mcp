# Plan: MCP Server Timeout & Rate Limit Controls

## Current State (Already Implemented)

The MCP SDK has timeout and rate-limit controls in `src/mcp/server/mcpserver/tools/base.py`.

### Timeout Control
- `timeout_seconds` parameter on `Tool` and `MCPServer.add_tool()` decorator
- `_MoveOnAfterTimeoutController` uses `anyio.move_on_after` for non-preemptive timeout
- Errors return `isError=True` with message: "Tool {name} timed out after {seconds} seconds"
- Test: `test_call_tool_timeout_becomes_error_result` (line 119)

### Rate Limit Control  
- `rate_limit` and `rate_limit_window_seconds` parameters
- `_ToolRateLimiter` uses sliding window with `anyio.Lock` and deque
- Errors return `isError=True` with message including retry-after seconds
- Test: `test_call_tool_rate_limit_rejects_excess_calls` (line 136)

### Composition
- Both controls can be applied to the same tool (lines 184-212 in `Tool.run()`)
- Rate limit check executes first, then timeout control
- Test: `test_call_tool_timeout_and_rate_limit_can_be_combined` (line 171)

---

## Identified Issues

### 1. Race Condition in Rate Limiter (CRITICAL)
**Location:** `_ToolRateLimiter.acquire()`, lines 70-81

**Problem:**
```python
async def acquire(self, tool_name: str) -> None:
    now = _current_time()  # OUTSIDE lock - time can advance before we enter critical section
    
    async with self._lock:
        # ... sliding window logic using potentially stale 'now'
```

**Impact:**
- The timestamp `now` is captured before acquiring the lock
- Other coroutines can modify `_timestamps` while this one waits for the lock
- When lock is finally acquired, `now` may be stale, causing:
  - Inaccurate `retry_after_seconds` calculations (line 78)
  - Potential window miscalculation when `now - self._timestamps[0]` is used

**Fix:** Move `now = _current_time()` inside the lock.

### 2. Custom Timeout Controller Loses Tool Name
**Location:** Line 37 in `_MoveOnAfterTimeoutController.run()`

```python
raise _ToolTimeoutError("<unknown>", self._timeout_seconds)  # Always uses "<unknown>"
```

**Impact:** If a custom `timeout_controller` is injected via `Tool.from_function()`, the error reports `"Tool <unknown> timed out..."` which is not user-friendly.

**Fix:** The controller should receive and use the actual tool name.

### 3. Validation Gaps
**Location:** `model_post_init()`, lines 112-117

- `rate_limit_window_seconds` must be > 0 (line 103), but 0 is a valid float value
- No upper bound validation on `rate_limit` (could be extremely large)
- No validation that `timeout_seconds` is reasonable (no lower bound check, could be 0)

### 4. Conformance Test Coverage
**Open Question:** Are there conformance tests for timeout and rate-limit behavior in the MCP conformance suite? Need to verify against https://github.com/modelcontextprotocol/conformance.

---

## Recommendations

1. **Fix the race condition** - Move time capture inside the lock
2. **Improve error messages** - Make fallback tool name reporting more robust
3. **Add input validation** - Reasonable bounds on rate_limit and timeout_seconds
4. **Verify conformance** - Check if existing implementation passes conformance tests

---

## Questions for Decision

1. Should we fix the race condition even if it changes behavior slightly?
2. Do we need to expose `retry_after_seconds` in the structured content of the error?
3. Should timeout=0 be rejected or treated as "no timeout"?
4. Do we need per-session rate limiting vs. global rate limiting? (Currently global)