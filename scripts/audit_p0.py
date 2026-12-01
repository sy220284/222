"""Validate foundational declarations, fail closed when they diverge."""
from pathlib import Path
import json,re,tomllib,sys
from alphastock.provenance import runtime_identity

ROOT=Path(__file__).resolve().parents[1]
def audit():
    manifest=json.loads((ROOT/"docs/third-party-inventory.json").read_text())
    project=tomllib.loads((ROOT/"pyproject.toml").read_text())
    plan=(ROOT/"docs/INTEGRATION-PLAN.zh-CN.md").read_text()
    expected=set(re.findall(r"^\| ([\w.-]+/[\w.-]+) \|",plan,re.M))
    upstream=manifest["upstream"]
    assert len(expected)==23 and len(upstream)==23
    assert {x["repo"] for x in upstream}==expected,"上游清单与原计划不一致"
    for x in upstream:
        assert x["license"] and x["mode"] and x["note"] and isinstance(x["vendored_files"],list)
        if x["mode"] in ("pinned_checkout","pinned_service","vendored_source"):
            assert re.fullmatch("[0-9a-f]{40}",x["runtime"])
        if x["review_sha"] is not None:assert re.fullmatch("[0-9a-f]{40}",x["review_sha"])
        if x["mode"]=="package_runtime":assert "==" in x["runtime"] and x["review_sha"]
        assert x["redistribution"]=="blocked_pending_review"
        if x["vendored_files"]:
            assert x["mode"]=="vendored_source" and x["review_sha"] and x.get("license_file")
            assert (ROOT/x["license_file"]).is_file()
            for f in x["vendored_files"]:assert (ROOT/f).is_file() and "SPDX-License-Identifier:" in (ROOT/f).read_text()
            for f in x.get("vendored_data",[]):assert (ROOT/f).is_file()
        for p in x["local"].split("; "):assert (ROOT/p).is_file(),p
    actual={"build":set(project["build-system"]["requires"]), "core":set(project["project"]["dependencies"])}
    actual.update({k:set(v) for k,v in project["project"]["optional-dependencies"].items()})
    declared={k:set() for k in actual}
    for d in manifest["dependencies"]:
        assert d["license"] and d["source"] and d["redistribution"]=="blocked_pending_review"
        for g in d["groups"]:declared[g].add(d["spec"])
    assert actual==declared,(actual,declared)
    assert manifest["scope"]=="research_only" and manifest["release_allowed"] is False
    assert all(x["rights"] for x in manifest["data_sources"])
    return {"upstream_projects":len(upstream),"declared_dependencies":len(manifest["dependencies"]),
            "groups":sorted(actual),"release_allowed":manifest["release_allowed"],"runtime":runtime_identity()}

if __name__=="__main__":
    print(json.dumps(audit(),ensure_ascii=False,indent=2,allow_nan=False))
