"""Build and independently install the same core artifact for desktop and MCP."""
import argparse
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


def input_csv(path, real):
    start = date(2026, 6, 1)
    cutoff = date(2026, 11, 30)
    if real:
        from alphastock.p1data import tencent_daily
        series = tencent_daily(TICKER, "raw", start, cutoff)
        if len(series.bars) < 100 or series.bars[-1].day != cutoff:
            raise ValueError("交付验证缺少固定截至日和至少100根行情")
        rows = [(b.day, b.open, b.high, b.low, b.close, b.volume) for b in series.bars]
        source = series.source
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


def verify(wheel, real):
    env = {k: v for k, v in os.environ.items() if k.upper() not in {"PYTHONPATH", "PYTHONHOME"}}
    env["PYTHONUTF8"] = "1"
    with TemporaryDirectory(prefix="alphastock-clean-") as temp:
        root = Path(temp)
        workspace = root / "research"
        csv_path = root / "input.csv"
        cutoff, source, bars = input_csv(csv_path, real)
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
        result = json.loads(subprocess.check_output(
            [str(cli), "workspace-action", *common, "--csv", str(csv_path), "--basis", "raw",
             "--as-of", cutoff, "--tool", "research", "--arguments", json.dumps(query)], cwd=root, env=env))
        desktop = desktop_request(bin_dir / ("alphastock-desktop" + suffix), workspace, query, env, root)
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                   "params": {"name": "research", "arguments": query}}
        agent = subprocess.check_output([str(bin_dir / ("alphastock-agent" + suffix)), *common],
                                        input=json.dumps(request) + "\n", cwd=root, env=env, encoding="utf-8", timeout=15)
        rpc = json.loads(agent)["result"]
        if rpc["isError"]:
            raise ValueError(rpc["content"][0]["text"])
        report = json.loads(rpc["content"][0]["text"])
        if result["evidence_digest"] != desktop["evidence_digest"] or result["evidence_digest"] != report["evidence_digest"]:
            raise ValueError("安装后工作台、CLI 或 Agent 研究摘要不一致")
        with wheel.open("rb") as stream:
            wheel_hash = file_digest(stream, "sha256").hexdigest()
        return {"source": source, "bars": bars, "as_of": cutoff, "wheel_sha256": wheel_hash,
                "desktop_and_agent_research": desktop["evidence_digest"],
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
