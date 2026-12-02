"""Build and independently install the same core artifact for desktop and MCP."""
import argparse
import asyncio
import csv
from datetime import date, timedelta
from hashlib import file_digest
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
from urllib.request import Request, urlopen
import venv

from audit_release import audit

TICKER = "600519.SH"


def input_csv(path, real, workspace=None):
    start = date(2026, 6, 1)
    cutoff = date(2026, 11, 30)
    if real:
        from alphastock.p1data import tencent_daily
        series = tencent_daily(TICKER, "raw", start, cutoff)
        if len(series.bars) < 100 or series.bars[-1].day != cutoff:
            raise ValueError("交付验证缺少固定截至日和至少100根行情")
        rows = [(b.day, b.open, b.high, b.low, b.close, b.volume) for b in series.bars]
        source = series.source
        # Keep actual provider provenance and immutable dataset revision in the installed workspace.
        from alphastock.workspace import Workspace
        Workspace(workspace).save([series])
    else:
        rows = [(start + timedelta(days=i), *(11 + i / 100 for _ in range(4)), 1000) for i in range(124)]
        cutoff = rows[-1][0]
        source = "synthetic_core_smoke"
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["symbol", "trade_date", "open", "high", "low", "close", "volume"])
        writer.writerows((TICKER, *b) for b in rows)
    return cutoff.isoformat(), source, len(rows)


def desktop_request(executable, workspace, query, env, cwd):
    with subprocess.Popen([str(executable), "--workspace", str(workspace), "--no-browser"],
                          cwd=cwd, env=env, text=True, stdout=subprocess.PIPE) as process:
        pipe = Queue()
        Thread(target=lambda: pipe.put(process.stdout.readline()), daemon=True).start()
        try:
            try:
                url = pipe.get(timeout=45).strip()
            except Empty as exc:
                raise RuntimeError("45秒内未收到桌面服务的本机地址") from exc
            if not url.startswith("http://127.0.0.1:"):
                raise RuntimeError("桌面启动入口没有返回本机地址")
            with urlopen(url + "/", timeout=5) as response:
                if b"/assets/workbench.js" not in response.read():
                    raise RuntimeError("安装制品缺少桌面界面资源")
            with urlopen(url + "/assets/workbench.js", timeout=5) as response:
                if len(response.read()) < 10000:raise RuntimeError("安装制品缺少React工作台编译资产")
            with urlopen(url + "/api/session", timeout=5) as response:
                token = json.load(response)["token"]
            request = Request(url + "/api/action", json.dumps({"action": "research", "args": query}).encode(),
                              headers={"Content-Type": "application/json", "X-AlphaStock-Token": token})
            with urlopen(request, timeout=5) as response:
                return json.load(response)
        finally:
            process.terminate()
            process.wait(timeout=10)


async def sdk_request(executable,workspace,query,env,cwd):
    from mcp import ClientSession,StdioServerParameters
    from mcp.client.stdio import stdio_client
    parameters=StdioServerParameters(command=str(executable),args=["--workspace",str(workspace)],env=env,cwd=str(cwd))
    async with stdio_client(parameters) as (reader,writer):
        async with ClientSession(reader,writer) as session:
            hello=await session.initialize()
            listed=await session.list_tools()
            names={tool.name for tool in listed.tools}
            required={"research","daily-window","task-events","portfolio-review","storage-status"}
            forbidden={"import_csv","storage-migrate","fetch_daily","deepseek-research"}
            if not required<=names or names&forbidden:
                raise ValueError("Agent SDK 工具发现及默认权限校验失败")
            reply=await session.call_tool("research",query)
            if reply.isError:raise ValueError(str(reply.content))
            report=json.loads(reply.content[0].text)
            window=await session.call_tool("daily-window",{"ticker":query["ticker"],"basis":"raw","start":"2026-06-01","as_of":query["as_of"]})
            if window.isError:raise ValueError(str(window.content))
            evidence=json.loads(window.content[0].text)
            if not evidence["rows"] or evidence["storage"]!="parquet-v1":
                raise ValueError("已安装 Agent 行情区间读取失败")
            return report,{"protocol":hello.protocolVersion,"tools":len(names),
                           "source":evidence["source"],"snapshot_digest":evidence["snapshot_digest"]}

def verify(wheel, real):
    env = {k: v for k, v in os.environ.items() if k.upper() not in {"PYTHONPATH", "PYTHONHOME"}}
    env["PYTHONUTF8"] = "1"
    with TemporaryDirectory(prefix="alphastock-clean-") as temp:
        root = Path(temp)
        workspace = root / "research"
        csv_path = root / "input.csv"
        cutoff, source, bars = input_csv(csv_path, real, workspace)
        venv.EnvBuilder(with_pip=True).create(root / "env")
        bin_dir = root / "env" / ("Scripts" if os.name == "nt" else "bin")
        suffix = ".exe" if os.name == "nt" else ""
        python = bin_dir / ("python" + suffix)
        cli = bin_dir / ("alphastock" + suffix)
        subprocess.run([str(python), "-m", "pip", "install", "--no-index", "--find-links", str(wheel.parent), str(wheel)],
                       cwd=root, env=env, check=True, stdout=subprocess.DEVNULL)
        subprocess.run([str(python), "-m", "pip", "check"], cwd=root, env=env,
                       check=True, stdout=subprocess.DEVNULL)
        common = ["--workspace", str(workspace)]
        query = {"ticker": TICKER, "basis": "raw", "as_of": cutoff}
        seed=[] if real else ["--csv",str(csv_path),"--basis","raw","--as-of",cutoff]
        result = json.loads(subprocess.check_output(
            [str(cli), "workspace-action", *common, *seed, "--tool", "research", "--arguments", json.dumps(query)],
            cwd=root,env=env,timeout=30))
        desktop = desktop_request(bin_dir / ("alphastock-desktop" + suffix), workspace, query, env, root)
        report, agent_info = asyncio.run(sdk_request(bin_dir / ("alphastock-agent"+suffix),workspace,query,env,root))
        if real and agent_info["source"]!=source:
            raise ValueError("实际来源在安装制品间丢失")
        if result["evidence_digest"] != desktop["evidence_digest"] or result["evidence_digest"] != report["evidence_digest"]:
            raise ValueError("安装后工作台、CLI 或 Agent 研究摘要不一致")
        with wheel.open("rb") as stream:
            wheel_hash = file_digest(stream, "sha256").hexdigest()
        return {"source": source, "bars": bars, "as_of": cutoff, "wheel_sha256": wheel_hash,
                "desktop_and_agent_research": desktop["evidence_digest"], "agent_sdk":agent_info,
                "release_audit": audit()}


def main():
    parser = argparse.ArgumentParser()
    packages = parser.add_mutually_exclusive_group(required=True)
    packages.add_argument("--wheel", type=Path)
    packages.add_argument("--wheel-dir", type=Path)
    parser.add_argument("--real-data", action="store_true")
    args = parser.parse_args()
    if args.wheel_dir:
        wheels = list(args.wheel_dir.glob("alphastock_222-*.whl"))
        if len(wheels) != 1:
            parser.error("候选目录须含唯一 AlphaStock wheel")
        args.wheel = wheels[0]
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(verify(args.wheel.resolve(), args.real_data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
