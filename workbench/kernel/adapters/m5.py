"""M5 权威验证适配器：工作台不维护第二套制造资格规则。

本模块只做两件事：
1. 以 importlib 加载 ``source-data/christmas-buddy/m5_manifest.py``（权威实现本体），
   调用它与 ``check()`` 相同的函数（scan_artifacts / artifact_inventory_diffs /
   required_artifact_coverage / release_hash / approval_consistency / manifest_hash）。
2. 把结果整理成工作台可消费的七态阶梯；任何异常都变成 ``available=False`` 的 HOLD，
   绝不降级为本地推断。

七态（不得相互冒充）：
  artifacts_exist → verification_passed → frozen → approved → order_allowed
  → power_on_allowed → power_on_observed
"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from ..util import read_json

BASE_REL = "source-data/christmas-buddy"

# 下单前必须 BOUND 的制造工件（与 M5 REQUIRED_MANUFACTURING_PENDING 同源的口径，
# 这里按 Manifest 实际登记状态读取，不复制清单内容）
ORDER_ARTIFACTS = (
    "manufacturing/gerber/",
    "manufacturing/bom.xlsx",
    "manufacturing/cpl.xlsx",
    "manufacturing/pcb.step",
)


def load_m5(base: Path):
    """加载权威实现模块（每次调用独立加载，便于隔离副本测试）。"""
    module_path = base / "m5_manifest.py"
    if not module_path.is_file():
        raise FileNotFoundError(f"权威验证器缺失: {module_path}")
    spec = importlib.util.spec_from_file_location("cb_m5_manifest", module_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _json_equal(a, b) -> bool:
    return json.dumps(a, sort_keys=True, ensure_ascii=False) == json.dumps(b, sort_keys=True, ensure_ascii=False)


def authoritative(root: Path, base_rel: str = BASE_REL) -> dict:
    """用 M5 自己的函数推导当前候选的完整资格状态。

    任何一步失败 → available=False（工作台一切制造结论保持 HOLD）。
    """
    base = root / base_rel
    out: dict = {
        "available": False,
        "base": base_rel,
        "verifier_run": None,
        "integrity": {"manifest_check_pass": False, "inventory_diffs": [], "coverage_errors": [],
                      "envelope_ok": False, "gerber_errors": [], "errors": []},
        "identity": {"release_hash": None, "manifest_hash": None, "tuple": None,
                     "source_commit": None, "product": None},
        "approval": {"state": None, "approver": None, "records": 0, "exact_match": False,
                     "frozen_member": False, "errors": []},
        "artifacts": {"bound": 0, "not_yet": 0, "pending_paths": []},
        "order_blockers": [],
        "eligible": False,
        "ladder": {},
        "error": None,
    }
    try:
        M5 = load_m5(base)
        spec = M5.load_release_spec(base)
        stored = read_json(base / "m5_manifest.json")
        live_arts, live_ny = M5.scan_artifacts(base)

        inv = M5.artifact_inventory_diffs(stored.get("artifacts", []), live_arts,
                                          stored.get("not_yet", []), live_ny)
        cov = M5.required_artifact_coverage(stored.get("artifacts", []), stored.get("not_yet", []), base)
        envelope_ok = M5.manifest_hash(stored) == stored.get("release_candidate", {}).get("manifest_hash")

        rc_live = {
            "product": spec["product"], "tuple": spec["tuple"],
            "source_commit": spec["source_commit"],
            "approval_state": spec["approval_state"], "approver": spec["approver"],
            "approval_records": spec["approval_records"],
            "frozen_registry": spec["frozen_registry"],
        }
        staged = {"artifacts": live_arts, "not_yet": live_ny,
                  "release_candidate": {k: rc_live[k] for k in ("product", "tuple", "source_commit")}}
        live_hash = M5.release_hash(staged)
        rc_check = dict(rc_live)
        rc_check["release_hash"] = live_hash
        approval_errs = M5.approval_consistency(rc_check)

        gerber_live = next((a for a in live_arts if a["path"] == "manufacturing/gerber/"), None)
        gerber_errors = []
        if gerber_live is not None:
            gerber_errors = M5.gerber_package_issues([f["path"] for f in gerber_live.get("files", [])])

        # 权威入口的真实运行结论（PASS/FAIL 由 m5_manifest.py check 自己给出）
        proc = subprocess.run([sys.executable, str(base / "m5_manifest.py"), "check"],
                              capture_output=True, text=True, timeout=120, cwd=str(root))
        tail = "\n".join((proc.stdout + proc.stderr).strip().splitlines()[-6:])
        out["verifier_run"] = {"exit_code": proc.returncode, "pass": proc.returncode == 0,
                               "cmd": f"python3 {base_rel}/m5_manifest.py check", "tail": tail}

        bound = [a for a in live_arts if a.get("status") == "BOUND"]
        pending_paths = [e["path"] for e in live_ny if e.get("status") == "NOT_YET"]
        missing_order = [rel for rel in ORDER_ARTIFACTS
                         if rel not in {a["path"] for a in bound}]
        tuple_complete = all(spec["tuple"].get(k) is not None for k in ("pcb", "cad", "fw", "bom"))
        frozen_member = any(_json_equal(r, spec["tuple"]) for r in spec["frozen_registry"])
        approved = spec["approval_state"] == "APPROVED"
        exact_match = approved and not approval_errs

        out.update({
            "available": True,
            "integrity": {
                "manifest_check_pass": proc.returncode == 0,
                "inventory_diffs": inv,
                "coverage_errors": cov,
                "envelope_ok": envelope_ok,
                "gerber_errors": gerber_errors,
                "errors": inv + cov + (["封套哈希不一致"] if not envelope_ok else [])
                + (["GERBER_PACKAGE_INCOMPLETE: " + "; ".join(gerber_errors)] if gerber_errors else []),
            },
            "identity": {"release_hash": live_hash,
                         "manifest_hash": stored.get("release_candidate", {}).get("manifest_hash"),
                         "tuple": spec["tuple"], "source_commit": spec["source_commit"],
                         "product": spec["product"]},
            "approval": {"state": spec["approval_state"], "approver": spec["approver"],
                         "records": len(spec["approval_records"]), "exact_match": exact_match,
                         "frozen_member": frozen_member, "errors": approval_errs},
            "artifacts": {"bound": len(bound), "not_yet": len(pending_paths),
                          "pending_paths": pending_paths},
            "order_blockers": missing_order,
        })

        verification_passed = bool(
            proc.returncode == 0 and not inv and not cov and envelope_ok and not gerber_errors)
        approved_ok = approved and exact_match and frozen_member and tuple_complete
        order_allowed = approved_ok and verification_passed and not missing_order

        out["eligible"] = approved_ok and verification_passed
        out["ladder"] = {
            "artifacts_exist": {"value": len(bound) > 0,
                                "basis": "M5 scan_artifacts 实时扫描",
                                "detail": f"{len(bound)} BOUND / {len(pending_paths)} NOT_YET"},
            "verification_passed": {"value": verification_passed,
                                    "basis": "m5_manifest.py check（工件/清单/覆盖/Gerber/封套）",
                                    "detail": out["integrity"]["errors"][:5] or "全部一致"},
            "frozen": {"value": bool(tuple_complete and frozen_member),
                       "basis": "release-spec.frozen_registry 精确成员资格",
                       "detail": f"四元组完整={tuple_complete}，在册={frozen_member}"},
            "approved": {"value": approved_ok,
                         "basis": "approval_consistency：release+release_hash+approver 三元精确",
                         "detail": approval_errs or f"state={spec['approval_state']}"},
            "order_allowed": {"value": order_allowed,
                              "basis": "批准 AND 验证通过 AND 制造包齐备",
                              "detail": (["制造包缺件: " + ", ".join(missing_order)] if missing_order
                                         else []) or ["未批准/未验证"],
                              },
            "power_on_allowed": {"value": False,  # 由 derive 结合人工门禁回执填写
                                 "basis": "order_allowed AND 制造授权回执（绑定当前 release_hash）",
                                 "detail": "由工作台 GATE 结合回执推导"},
            "power_on_observed": {"value": False,
                                  "basis": "首通电观察记录（RUNTIME 证据）",
                                  "detail": "无记录"},
        }
    except Exception as exc:  # noqa: BLE001 - 验证器不可用必须整体 HOLD
        out["error"] = f"{type(exc).__name__}: {exc}"[:300]
    return out


def compute_release_hash(base: Path, tuple_value: dict) -> str:
    """用 M5 自己的哈希实现计算“若四元组为 tuple_value”的候选内容身份。

    freeze.py 写合法批准记录必须使用本函数（releaseHash 不允许 null 或产品名）。
    """
    M5 = load_m5(base)
    spec = M5.load_release_spec(base)
    live_arts, live_ny = M5.scan_artifacts(base)
    staged = {"artifacts": live_arts, "not_yet": live_ny,
              "release_candidate": {"product": spec["product"], "tuple": tuple_value,
                                    "source_commit": spec["source_commit"]}}
    return M5.release_hash(staged)
