from mcp.server.mcpserver import MCPServer

mcp = MCPServer("Hello World")


@mcp.tool()
def greet(name: str) -> str:
    """Greet someone by name."""
    return f"Hello, {name}!"


if __name__ == "__main__":
    mcp.run()
