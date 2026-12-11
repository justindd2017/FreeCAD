import asyncio,uuid
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
ROOT=Path(__file__).resolve().parents[1]
async def main():
    async with stdio_client(StdioServerParameters(command='bash',args=[str(ROOT/'scripts/mcp.sh')])) as (r,w):
        async with ClientSession(r,w) as session:
            await session.initialize(); tools=await session.list_tools(); print([t.name for t in tools.tools]); result=await session.call_tool('health',{}); assert not result.isError,result; print(result)
            name='smoke_'+uuid.uuid4().hex[:12]
            try:
                created=await session.call_tool('create_model',{'name':name,'kind':'box','parameters':{'length':20,'width':10,'height':5}}); assert not created.isError,created
                inspected=await session.call_tool('inspect_model',{'name':name}); assert not inspected.isError,inspected
                compared=await session.call_tool('compare_models',{'name':name,'other':name}); assert not compared.isError,compared
            finally:
                (ROOT/'workspace'/(name+'.FCStd')).unlink(missing_ok=True)
            print('MCP health, create, inspect, compare passed')
asyncio.run(main())
