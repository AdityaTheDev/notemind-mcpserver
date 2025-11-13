import asyncio
from fastmcp import Client, FastMCP

client = Client("https://notemind.fastmcp.app/mcp")

async def main():
    async with client:
        # Ensure client can connect
        await client.ping()

        # List available operations
        tools = await client.list_tools()
        resources = await client.list_resources()
        prompts = await client.list_prompts()

        # Ex. execute a tool call
        # result = await client.call_tool("your_example_tool", {"param": "value"})
        print("Available tools:", tools)
        print("Available resources:", resources)
        print("Available prompts:", prompts)

asyncio.run(main())


