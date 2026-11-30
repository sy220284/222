"""Read-only upstream Vibe-Trading MCP. No swarms, writes or orders."""
from datetime import datetime,timezone
from pathlib import Path
import asyncio

READ_ONLY=frozenset({
    "get_market_data","history_data","get_stock_profile","get_fund_flow","get_dragon_tiger",
    "get_margin_trading","get_block_trades","get_shareholder_count","get_lockup_expiry",
    "get_sector_info","get_research_reports","get_stock_news","get_financial_statements",
    "get_fundamentals","get_cn_macro_series","get_cn_announcements","get_institutional_holdings",
    "technical_indicators","search_broker_reports"
})

async def _call(name,arguments):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    params=StdioServerParameters(command="vibe-trading-mcp",args=[])
    async with stdio_client(params) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            available={t.name for t in (await session.list_tools()).tools}
            if name not in available: raise RuntimeError("已安装 Vibe-Trading 不支持该工具")
            result=await session.call_tool(name,arguments)
            if result.isError: raise RuntimeError("Vibe-Trading 数据工具调用失败: "+str(result.content))
            return {"source":"Vibe-Trading MCP","tool":name,"requested_arguments":arguments,
                    "received_at":datetime.now(timezone.utc).isoformat(),"result":result.model_dump(mode="json"),
                    "warning":"上游实时或历史口径需按返回证据判断；本适配器不将当前数据混入历史回测"}

def query(name,arguments,timeout=90):
    if name not in READ_ONLY or not isinstance(arguments,dict) or not 1<=timeout<=300:
        raise ValueError("只允许白名单内金融数据工具")
    return asyncio.run(asyncio.wait_for(_call(name,arguments),timeout))

def agent_config(csv_path,basis,as_of,raw_path=None):
    args=["mcp","--csv",str(Path(csv_path).resolve()),"--basis",basis,"--as-of",as_of]
    if raw_path: args.extend(["--raw-csv",str(Path(raw_path).resolve())])
    return {"mcpServers":{"alphastock":{"command":"alphastock","args":args}}}
