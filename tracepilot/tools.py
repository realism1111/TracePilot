"""Three bounded read operations shared by HTTP and the optional MCP client."""

import asyncio
import os
import re
import sys
from contextlib import asynccontextmanager

import httpx

LAB_URL = os.getenv("LAB_URL", "http://127.0.0.1:8091").rstrip("/")
KINDS = ("logs", "spans", "metrics")


def read_sample(trace, kind):
    if not re.fullmatch(r"[a-f0-9]{32}", trace) or kind not in KINDS:
        raise ValueError("invalid_sample")
    response = httpx.get(f"{LAB_URL}/sample/{trace}/{kind}", timeout=6, trust_env=False)
    response.raise_for_status()
    return response.json()


@asynccontextmanager
async def mcp_session():
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    config = StdioServerParameters(
        command=sys.executable,
        args=["-m", "tracepilot.mcp_server"],
        env={"LAB_URL": LAB_URL, "PYTHONUTF8": "1"},
    )
    async with stdio_client(config) as streams, ClientSession(*streams) as session:
        await session.initialize()
        yield session


async def mcp_read(trace, kinds=KINDS):
    import json

    async with mcp_session() as session:
        data = {}
        for kind in kinds:
            result = await session.call_tool("read_" + kind, {"trace": trace})
            if result.isError:
                raise ValueError("mcp_tool")
            data[kind] = json.loads(result.content[0].text)
        return data


def evidence(trace):
    if os.getenv("TOOL_TRANSPORT") == "mcp":
        return asyncio.run(asyncio.wait_for(mcp_read(trace), timeout=40))
    return {kind: read_sample(trace, kind) for kind in KINDS}


def observe(trace, kind, transport):
    if kind not in KINDS:
        raise ValueError("invalid_sample")
    if transport == "mcp":
        return asyncio.run(asyncio.wait_for(mcp_read(trace, (kind,)), timeout=40))[kind]
    return read_sample(trace, kind)
