"""Assemble a reproducible TSP research build without changing the upstream tree."""
import argparse
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "HEAD:upstream/tick-stock-panel"
TREE = "a8deda04128705e680868834a56f9416a69de022"

API = """export interface AlphaCatalogEntry {
  symbol: string; basis: 'raw' | 'qfq' | 'hfq'; as_of: string; last_bar: string
  source: string; asset_type: string; dataset_version: string
}
export interface AlphaResearchInput {
  action: 'analyze' | 'technical' | 'forecast'; ticker: string
  basis: AlphaCatalogEntry['basis']; as_of?: string; benchmark?: string; sector?: string; horizon?: number
}

export const api = {
  alphaCatalog: () => request<AlphaCatalogEntry[]>('/api/custom/alphastock/catalog', { quiet: true }),
  alphaResearch: (body: AlphaResearchInput) => request<Record<string, unknown>>('/api/custom/alphastock/research', { method: 'POST', body: JSON.stringify(body), quiet: true, timeoutMs: COMPUTE_REQUEST_TIMEOUT_MS }),
"""


def replace_once(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError("上游接口锚点变化：" + str(path))
    path.write_text(text.replace(old, new), encoding="utf-8")


def prepare(output):
    output = output.resolve()
    if output.exists() or output.is_relative_to(ROOT / "upstream"):
        raise ValueError("输出目录必须不存在且位于上游源码之外")
    if subprocess.check_output(["git", "rev-parse", SOURCE], cwd=ROOT, text=True).strip() != TREE:
        raise ValueError("上游源码树不匹配；更新前须重新审计")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        staged = Path(tmp) / "workbench"
        staged.mkdir()
        archive = Path(tmp) / "source.tar"
        with archive.open("wb") as stream:
            subprocess.run(["git", "archive", SOURCE], cwd=ROOT, stdout=stream, check=True)
        with tarfile.open(archive) as source:
            source.extractall(staged, filter="data")
        overlay = ROOT / "integrations/tsp"
        for file, target in (
            ("backend/alphastock_research.py", "backend/app/custom/alphastock_research.py"),
            ("frontend/extension.tsx", "frontend/src/custom/alphastock-research/extension.tsx"),
            ("frontend/extension.test.tsx", "frontend/src/custom/alphastock-research/extension.test.tsx"),
        ):
            dest = staged / target
            if dest.exists():
                raise ValueError("上游扩展路径冲突：" + target)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(overlay / file, dest)
        replace_once(staged / "frontend/src/lib/api.ts", "export const api = {\n", API)
        replace_once(staged / "frontend/src/lib/queryKeys.ts", "export const QK = {\n",
                     "export const QK = {\n  alphaCatalog: ['alphastock-catalog'] as const,\n")
        staged.rename(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    print(prepare(parser.parse_args().output))
