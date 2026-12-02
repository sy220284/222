"""Report the repository's formal release gates with a failing exit status while blocked."""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PASSED = {"已通过", "原计划功能门禁通过", "原计划功能门禁通过，回归已恢复"}


def audit():
    stages = {}
    for stage, status in re.findall(r"^\| (P\d+) \| ([^|]+) \|", (ROOT / "docs/STAGE-GATES.zh-CN.md").read_text(encoding="utf-8"), re.M):
        if stage in stages:
            raise ValueError(f"重复阶段：{stage}")
        stages[stage] = status.strip()
    expected = {f"P{n}" for n in range(11)}
    if set(stages) != expected:
        raise ValueError("阶段门禁必须覆盖 P0 至 P10")
    inventory = json.loads((ROOT / "docs/third-party-inventory.json").read_text(encoding="utf-8"))
    blockers = [{"stage": k, "reason": v} for k, v in stages.items() if v not in PASSED]
    if inventory.get("release_allowed") is not True:
        blockers.append({"stage": "P10", "reason": "第三方资产发布授权未通过"})
    pending = [
        item["repo"] for item in inventory["upstream"]
        if item.get("redistribution") == "blocked_pending_review" and item.get("vendored_files")
    ]
    if pending:
        blockers.append({"stage": "P10", "reason": "仍有移植源码待分发审查", "repos": pending})
    return {"release_allowed": not blockers, "stage_status": stages, "blockers": blockers}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    result = audit()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(0 if result["release_allowed"] else 1)
