import asyncio
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server/server.py"],
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Registered MCP Tools:", [t.name for t in tools.tools])

            result = await session.call_tool("fetch_nse_financials", {"symbol": "INFY"})
            first_block = result.content[0]
            output_text = getattr(first_block, "text", str(first_block))

            print("\nMCP Tool Response (INFY):")
            print(output_text[:600] + "...")


if __name__ == "__main__":
    asyncio.run(main())