"""Run with python -m tracepilot.mcp_server for a read-only MCP stdio bridge."""

import json

from mcp.server.fastmcp import FastMCP

from .tools import read_sample

app = FastMCP("TracePilot")


@app.tool()
def read_logs(trace: str) -> str:
    """Read exception and order contract details by trace ID."""
    return json.dumps(read_sample(trace, "logs"))


@app.tool()
def read_metrics(trace: str) -> str:
    """Read the captured probe counter and failure flag."""
    return json.dumps(read_sample(trace, "metrics"))


@app.tool()
def read_spans(trace: str) -> str:
    """Read correlated span IDs, method and elapsed microseconds."""
    return json.dumps(read_sample(trace, "spans"))


if __name__ == "__main__":
    app.run(transport="stdio")
