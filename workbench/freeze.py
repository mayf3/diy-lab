#!/usr/bin/env python3
"""正式冻结（freeze 级操作）：写 release-spec.json 的四元组/批准元数据。

安全边界：
- 必须提供 `--decision <回执 id>`，且回执属于该项目（人工决策已落盘）。
- `--approve` 需要完整四元组与非空批准人；缺一拒绝。
- 只改 release-spec.json，不直接改 m5_manifest.json；写后必须重新 build + check。
- 默认 dry-run；真正写入需 `--write`。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import gates  # noqa: E402
from workbench.kernel.util import atomic_write_json, read_json  # noqa: E402

PROJECTS = {
    "christmas-buddy": ROOT / "source-data/christmas-buddy/release-spec.json",
}


def build_approval_record(proposed: dict, m5, artifacts: list, not_yet: list,
                         approver: str, decision: str, note: str | None) -> dict:
    """构造与 m5_manifest.build 兼容的批准记录：release=完整四元组字典，
    releaseHash=该候选（proposed tuple/source_commit）的 release_hash——
    同一 m5.release_hash 函数计算，build 后逐位一致（Review #4729587874）。"""
    staged = {"artifacts": artifacts, "not_yet": not_yet,
              "release_candidate": {"product": proposed.get("product"),
                                    "tuple": proposed.get("tuple"),
                                    "source_commit": proposed.get("source_commit")}}
    return {
        "release": proposed.get("tuple"),
        "releaseHash": m5.release_hash(staged),
        "approver": approver.strip(),
        "decisionReceipt": decision,
        "note": note,
    }


def parse_tuple(text: str | None) -> dict | None:
    if not text:
        return None
    result = {}
    for part in text.split(","):
        if "=" not in part:
            raise ValueError(f"bad tuple segment: {part!r}")
        key, value = part.split("=", 1)
        key, value = key.strip(), value.strip()
        if key not in {"pcb", "cad", "fw", "bom"}:
            raise ValueError(f"unknown tuple slot: {key}")
        result[key] = None if value.lower() in {"", "null", "none"} else int(value)
    return result


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", choices=sorted(PROJECTS))
    parser.add_argument("--tuple", help="pcb=1,cad=2,fw=3,bom=2（省略则不动）")
    parser.add_argument("--approve", help="批准人（非空；要求四元组完整）")
    parser.add_argument("--decision", required=True, help="人工决策回执 id")
    parser.add_argument("--note", default="")
    parser.add_argument("--write", action="store_true", help="真正写入（默认 dry-run）")
    args = parser.parse_args(argv[1:])

    spec_path = PROJECTS[args.project]
    spec = read_json(spec_path)

    store = gates.DecisionStore()
    receipts = [r for r in store.for_project(args.project) if r.get("id") == args.decision]
    if not receipts:
        print(f"[FAIL] 找不到该项目的人工决策回执：{args.decision}", file=sys.stderr)
        return 2
    receipt = receipts[0]

    try:
        new_tuple = parse_tuple(args.tuple)
    except ValueError as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2

    proposed = json.loads(json.dumps(spec))
    if new_tuple is not None:
        proposed["tuple"] = {**proposed.get("tuple", {}), **new_tuple}
    approver = args.approve
    if approver is not None:
        if not approver.strip():
            print("[FAIL] 批准人不能为空", file=sys.stderr)
            return 2
        if any(v is None for v in proposed.get("tuple", {}).values()):
            print("[FAIL] 批准要求四元组完整（仍有 null 段）", file=sys.stderr)
            return 2
        proposed["approval_state"] = "APPROVED"
        proposed["approver"] = approver.strip()
        # Review #4729587874：批准记录必须绑定完整四元组与内容哈希，
        # 且与 m5_manifest.build 的 release_hash 计算完全一致（同一函数）。
        # release_hash 只依赖 (product, tuple, source_commit, artifacts, not_yet)
        # 与批准元数据无关，因此 freeze 时刻可先算得，build 后仍逐位一致。
        import importlib.util
        m5_path = ROOT / "source-data/christmas-buddy/m5_manifest.py"
        spec_mod = importlib.util.spec_from_file_location("cb_m5_freeze", m5_path)
        m5 = importlib.util.module_from_spec(spec_mod)
        spec_mod.loader.exec_module(m5)
        base = ROOT / "source-data/christmas-buddy"
        artifacts, not_yet = m5.scan_artifacts(base)
        if proposed.get("source_commit") is None:
            import subprocess
            commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT,
                                     capture_output=True, text=True).stdout.strip()
            proposed["source_commit"] = commit or None
        staged = {"artifacts": artifacts, "not_yet": not_yet,
                  "release_candidate": {"product": proposed.get("product"),
                                        "tuple": proposed.get("tuple"),
                                        "source_commit": proposed.get("source_commit")}}
        record = build_approval_record(proposed, m5, artifacts, not_yet,
                                       approver, args.decision, args.note)
        proposed.setdefault("approval_records", []).append(record)
    else:
        proposed["approval_state"] = "UNAPPROVED"
        proposed["approver"] = None

    print(json.dumps({
        "project": args.project,
        "decision_receipt": receipt["id"],
        "before": spec.get("tuple"),
        "after": proposed.get("tuple"),
        "approval_state": proposed.get("approval_state"),
        "approver": proposed.get("approver"),
        "write": args.write,
        "next": [
            "python3 source-data/christmas-buddy/m5_manifest.py build",
            "python3 source-data/christmas-buddy/proof/verify_proof.py",
            "python3 source-data/christmas-buddy/m5_manifest.py check",
        ],
    }, ensure_ascii=False, indent=2))

    if not args.write:
        print("dry-run：未写入。加 --write 执行。", file=sys.stderr)
        return 0
    atomic_write_json(spec_path, proposed)
    aux = 2
    print(f"已写入 {spec_path.relative_to(ROOT)}；请按 next 步骤重建并核验。", file=sys.stderr)
    return aux


if __name__ == "__main__":
    sys.exit(main(sys.argv))
