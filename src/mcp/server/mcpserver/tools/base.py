from __future__ import annotations

from collections import deque
from collections.abc import Awaitable, Callable
from functools import cached_property
from typing import TYPE_CHECKING, Any, Protocol

import anyio
from pydantic import BaseModel, Field, PrivateAttr

from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.utilities.context_injection import find_context_parameter
from mcp.server.mcpserver.utilities.func_metadata import FuncMetadata, func_metadata
from mcp.shared._callable_inspection import is_async_callable
from mcp.shared.exceptions import UrlElicitationRequiredError
from mcp.shared.tool_name_validation import validate_and_warn_tool_name
from mcp.types import Icon, ToolAnnotations

if TYPE_CHECKING:
    from mcp.server.context import LifespanContextT, RequestT
    from mcp.server.mcpserver.context import Context


class _TimeoutController(Protocol):
    async def run(self, operation: Callable[[], Awaitable[Any]]) -> Any: ...


class _MoveOnAfterTimeoutController:
    def __init__(self, timeout_seconds: float) -> None:
        self._timeout_seconds = timeout_seconds

    async def run(self, operation: Callable[[], Awaitable[Any]]) -> Any:
        with anyio.move_on_after(self._timeout_seconds) as scope:
            result = await operation()

        if scope.cancel_called:
            raise _ToolTimeoutError("<unknown>", self._timeout_seconds)

        return result


def _current_time() -> float:
    return anyio.current_time()


class _ToolExecutionControlError(ToolError):
    pass


class _ToolTimeoutError(_ToolExecutionControlError):
    def __init__(self, tool_name: str, timeout_seconds: float) -> None:
        super().__init__(f"Tool {tool_name} timed out after {timeout_seconds:g} seconds")


class _ToolRateLimitError(_ToolExecutionControlError):
    def __init__(self, tool_name: str, max_calls: int, window_seconds: float, retry_after_seconds: float) -> None:
        super().__init__(
            f"Tool {tool_name} exceeded rate limit of {max_calls} calls per {window_seconds:g} seconds. "
            f"Retry after {retry_after_seconds:g} seconds."
        )


class _ToolRateLimiter:
    def __init__(self, max_calls: int, window_seconds: float) -> None:
        self._max_calls = max_calls
        self._window_seconds = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = anyio.Lock()

    async def acquire(self, tool_name: str) -> None:
        now = _current_time()

        async with self._lock:
            while self._timestamps and now - self._timestamps[0] >= self._window_seconds:
                self._timestamps.popleft()

            if len(self._timestamps) >= self._max_calls:
                retry_after_seconds = max(0.0, self._window_seconds - (now - self._timestamps[0]))
                raise _ToolRateLimitError(tool_name, self._max_calls, self._window_seconds, retry_after_seconds)

            self._timestamps.append(now)


class Tool(BaseModel):
    """Internal tool registration info."""

    fn: Callable[..., Any] = Field(exclude=True)
    name: str = Field(description="Name of the tool")
    title: str | None = Field(None, description="Human-readable title of the tool")
    description: str = Field(description="Description of what the tool does")
    parameters: dict[str, Any] = Field(description="JSON schema for tool parameters")
    fn_metadata: FuncMetadata = Field(
        description="Metadata about the function including a pydantic model for tool arguments"
    )
    is_async: bool = Field(description="Whether the tool is async")
    context_kwarg: str | None = Field(None, description="Name of the kwarg that should receive context")
    annotations: ToolAnnotations | None = Field(None, description="Optional annotations for the tool")
    icons: list[Icon] | None = Field(default=None, description="Optional list of icons for this tool")
    meta: dict[str, Any] | None = Field(default=None, description="Optional metadata for this tool")
    timeout_seconds: float | None = Field(None, description="Maximum execution time in seconds", ge=0)
    rate_limit: int | None = Field(None, description="Maximum calls allowed within the rate-limit window", ge=1)
    rate_limit_window_seconds: float | None = Field(
        None, description="Rate-limit window in seconds", gt=0
    )
    _rate_limiter: _ToolRateLimiter | None = PrivateAttr(default=None)
    _timeout_controller: _TimeoutController | None = PrivateAttr(default=None)

    def model_post_init(self, __context: Any) -> None:
        if self.timeout_seconds is not None:
            self._timeout_controller = _MoveOnAfterTimeoutController(self.timeout_seconds)

        if self.rate_limit is not None:
            if self.rate_limit_window_seconds is None:
                raise ValueError("rate_limit_window_seconds is required when rate_limit is set")
            self._rate_limiter = _ToolRateLimiter(self.rate_limit, self.rate_limit_window_seconds)
        elif self.rate_limit_window_seconds is not None:
            raise ValueError("rate_limit is required when rate_limit_window_seconds is set")

    @cached_property
    def output_schema(self) -> dict[str, Any] | None:
        return self.fn_metadata.output_schema

    @classmethod
    def from_function(
        cls,
        fn: Callable[..., Any],
        name: str | None = None,
        title: str | None = None,
        description: str | None = None,
        context_kwarg: str | None = None,
        annotations: ToolAnnotations | None = None,
        icons: list[Icon] | None = None,
        meta: dict[str, Any] | None = None,
        structured_output: bool | None = None,
        timeout_seconds: float | None = None,
        rate_limit: int | None = None,
        rate_limit_window_seconds: float | None = None,
        timeout_controller: _TimeoutController | None = None,
    ) -> Tool:
        """Create a Tool from a function."""
        func_name = name or fn.__name__

        validate_and_warn_tool_name(func_name)

        if func_name == "<lambda>":
            raise ValueError("You must provide a name for lambda functions")

        func_doc = description or fn.__doc__ or ""
        is_async = is_async_callable(fn)

        if context_kwarg is None:  # pragma: no branch
            context_kwarg = find_context_parameter(fn)

        func_arg_metadata = func_metadata(
            fn,
            skip_names=[context_kwarg] if context_kwarg is not None else [],
            structured_output=structured_output,
        )
        parameters = func_arg_metadata.arg_model.model_json_schema(by_alias=True)

        tool = cls(
            fn=fn,
            name=func_name,
            title=title,
            description=func_doc,
            parameters=parameters,
            fn_metadata=func_arg_metadata,
            is_async=is_async,
            context_kwarg=context_kwarg,
            annotations=annotations,
            icons=icons,
            meta=meta,
            timeout_seconds=timeout_seconds,
            rate_limit=rate_limit,
            rate_limit_window_seconds=rate_limit_window_seconds,
        )
        if timeout_controller is not None:
            tool._timeout_controller = timeout_controller
        return tool

    async def run(
        self,
        arguments: dict[str, Any],
        context: Context[LifespanContextT, RequestT],
        convert_result: bool = False,
    ) -> Any:
        """Run the tool with arguments.

        Raises:
            ToolError: If the tool function raises during execution.
        """
        try:
            if self._rate_limiter is not None:
                await self._rate_limiter.acquire(self.name)

            async def execute_tool() -> Any:
                result = await self.fn_metadata.call_fn_with_arg_validation(
                    self.fn,
                    self.is_async,
                    arguments,
                    {self.context_kwarg: context} if self.context_kwarg is not None else None,
                )

                if convert_result:
                    result = self.fn_metadata.convert_result(result)

                return result

            if self._timeout_controller is not None:
                result = await self._timeout_controller.run(execute_tool)
            else:
                result = await execute_tool()

            return result
        except _ToolTimeoutError:
            if self.timeout_seconds is None:
                raise
            raise _ToolTimeoutError(self.name, self.timeout_seconds) from None
        except _ToolExecutionControlError:
            raise
        except UrlElicitationRequiredError:
            # Re-raise UrlElicitationRequiredError so it can be properly handled
            # as an MCP error response with code -32042
            raise
        except Exception as e:
            raise ToolError(f"Error executing tool {self.name}: {e}") from e
