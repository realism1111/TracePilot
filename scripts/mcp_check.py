"""Confirm the read-only MCP bridge returns the same evidence as direct HTTP."""

import asyncio

import httpx

from tracepilot import tools

trace = httpx.post(tools.LAB_URL + "/probe/total", trust_env=False).raise_for_status().json()["trace"]
observations = asyncio.run(tools.mcp_read(trace))
for kind in tools.KINDS:
    assert observations[kind] == tools.read_sample(trace, kind)
print("Correlated logs, spans and metrics match through MCP stdio.")
