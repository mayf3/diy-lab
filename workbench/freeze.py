#!/usr/bin/env python3
"""正式冻结（freeze 级操作）：写 release-spec.json 的四元组/批准元数据。

语义（与 M5 权威实现严格一致）：
- ``ApprovalRecord = {release: <四元组 dict>, releaseHash: <release_hash>, approver: <非空 str>}``
  —— release 不是产品名字符串，releaseHash 不允许 null（Review #4729587874）。
- release_hash 由 M5 自己的 ``release_hash()`` 实现，对“冻结后的四元组 + 实时工件”计算；
  写入记录前先算好，build 不会自动回填。
- ``--tuple`` 冻结四元组（完整四元组进入 frozen_registry），状态保持 UNAPPROVED、
  批准记录清空（approval_consistency：UNAPPROVED 不得有记录；旧授权随新候选自动失效）。
- ``--approve`` 要求：四元组完整、已在 frozen_registry、存在合法人工制造授权回执
  （authorization_kind=manufacturing、choice=authorize、候选 release_hash 与当前候选一致）。
  普通架构/视觉选择不能授权制造；旧候选的授权请求不会随条件变化自动升级。

安全边界：
- 默认 dry-run；真正写入需 ``--write``。
- ``--base`` 可指向隔离副本（测试用），默认生产路径；写后必须 m5 build + check。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import gates  # noqa: E402
from workbench.kernel.adapters import m5 as m5_adapter  # noqa: E402
from workbench.kernel.util import atomic_write_json, read_json  # noqa: E402

DEFAULT_BASE = ROOT / "source-data/christmas-buddy"
SLOTS = ("pcb", "cad", "fw", "bom")


def parse_tuple(text: str | None) -> dict | None:
    if not text:
        return None
    result = {}
    for part in text.split(","):
        if "=" not in part:
            raise ValueError(f"bad tuple segment: {part!r}")
        key, value = part.split("=", 1)
        key, value = key.strip(), value.strip()
        if key not in SLOTS:
            raise ValueError(f"unknown tuple slot: {key}")
        result[key] = None if value.lower() in {"", "null", "none"} else int(value)
    missing = [k for k in SLOTS if k not in result]
    if missing:
        raise ValueError(f"tuple 缺少段: {missing}（必须显式给出全部四段）")
    return result


def _candidate_hash(base: Path, tuple_value: dict) -> str:
    return m5_adapter.compute_release_hash(base, tuple_value)


def _load_decision(store: gates.DecisionStore, project: str, decision_id: str) -> dict:
    hits = [r for r in store.for_project(project) if r.get("id") == decision_id]
    if not hits:
        raise ValueError(f"找不到该项目的人工决策回执：{decision_id}")
    return hits[0]


def _tuple_complete(t: dict) -> bool:
    return all(t.get(k) is not None for k in SLOTS)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", choices=["christmas-buddy"])
    parser.add_argument("--tuple", help="pcb=1,cad=1,fw=1,bom=1（四段必须显式）")
    parser.add_argument("--approve", help="批准人（非空；要求四元组完整且已冻结）")
    parser.add_argument("--decision", required=True, help="人工决策回执 id")
    parser.add_argument("--note", default="")
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE,
                        help="项目目录（隔离测试用副本）")
    parser.add_argument("--decisions-store", type=Path, default=None,
                        help="人工决策回执存储（隔离测试用；默认本人私有目录）")
    parser.add_argument("--write", action="store_true", help="真正写入（默认 dry-run）")
    args = parser.parse_args(argv[1:])

    spec_path = args.base / "release-spec.json"
    try:
        spec = read_json(spec_path)
        receipt = _load_decision(gates.DecisionStore(args.decisions_store), args.project, args.decision)
        new_tuple = parse_tuple(args.tuple)
    except (OSError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 2

    proposed = json.loads(json.dumps(spec))
    plan = {"steps": [], "decision_receipt": receipt["id"]}

    # —— 第一步：冻结四元组（UNAPPROVED；记录清空） ——
    if new_tuple is not None:
        if not _tuple_complete(new_tuple):
            print("[FAIL] 冻结要求四元组完整（GATE 只冻结完整发布）", file=sys.stderr)
            return 2
        proposed["tuple"] = new_tuple
        frozen = [r for r in proposed.get("frozen_registry", [])
                 if json.dumps(r, sort_keys=True) != json.dumps(new_tuple, sort_keys=True)]
        frozen.append(dict(new_tuple))
        proposed["frozen_registry"] = frozen
        proposed["approval_state"] = "UNAPPROVED"
        proposed["approver"] = None
        proposed["approval_records"] = []  # UNAPPROVED 不得有记录；旧授权已随内容变化失效
        plan["steps"].append({"step": "freeze_tuple", "tuple": new_tuple,
                              "decision_gate": receipt.get("gate"), "choice": receipt.get("choice")})

    candidate_hash = _candidate_hash(args.base, proposed["tuple"])
    plan["candidate_release_hash"] = candidate_hash

    # —— 第二步：写入合法批准记录（绑定四元组 + release_hash + 批准人） ——
    if args.approve is not None:
        approver = args.approve.strip()
        if not approver:
            print("[FAIL] 批准人不能为空", file=sys.stderr)
            return 2
        if not _tuple_complete(proposed.get("tuple", {})):
            print("[FAIL] 批准要求四元组完整（仍有 null 段）", file=sys.stderr)
            return 2
        if receipt.get("authorization_kind") != "manufacturing" or receipt.get("choice") != "authorize":
            print("[FAIL] 决策回执不是制造授权（普通方案选择不能授权制造）: "
                  f"kind={receipt.get('authorization_kind')} choice={receipt.get('choice')}",
                  file=sys.stderr)
            return 2
        bound_hash = (receipt.get("candidate") or {}).get("release_hash")
        if bound_hash != candidate_hash:
            print("[FAIL] 授权回执绑定的候选与当前候选不一致（旧授权不自动升级）: "
                  f"receipt={str(bound_hash)[:12]}… current={candidate_hash[:12]}…", file=sys.stderr)
            return 2
        proposed["approval_state"] = "APPROVED"
        proposed["approver"] = approver
        proposed.setdefault("approval_records", []).append({
            "release": dict(proposed["tuple"]),
            "releaseHash": candidate_hash,
            "approver": approver,
            "decisionReceipt": receipt["id"],
            "note": args.note,
        })
        plan["steps"].append({"step": "approve", "approver": approver,
                              "releaseHash": candidate_hash,
                              "decision_gate": receipt.get("gate")})

    plan.update({
        "project": args.project,
        "base": str(args.base),
        "before": spec.get("tuple"),
        "after": proposed.get("tuple"),
        "approval_state": proposed.get("approval_state"),
        "approver": proposed.get("approver"),
        "records": len(proposed.get("approval_records") or []),
        "write": args.write,
        "next": [
            "python3 source-data/christmas-buddy/m5_manifest.py build",
            "python3 source-data/christmas-buddy/proof/verify_proof.py",
            "python3 source-data/christmas-buddy/m5_manifest.py check",
        ],
    })
    print(json.dumps(plan, ensure_ascii=False, indent=2))

    if not args.write:
        print("dry-run：未写入。加 --write 执行。", file=sys.stderr)
        return 0
    atomic_write_json(spec_path, proposed)
    print(f"已写入 {spec_path}；请按 next 步骤重建并核验。", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
