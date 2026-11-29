"""派生状态：一切数字与结论从真实工件计算，并携带来源/版本/时间/证据等级。

禁止手工维护：测试通过数、定理数、工件数量、许可状态、阶段结论。
每个 :class:`Derived` 都能回答：实际值、来源、版本、验证时间、证据等级、
是否过期、当前阻塞、下一步动作。
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from . import receipts as receipts_mod
from .sources import Fact, ProjectSources
from .util import as_date, sha256_file

# 证据等级（与 governance 三层一致；不得互相冒充）
EVIDENCE = {
    "PROVEN": "Lean 定理，经公理白名单审计",
    "TESTED": "脚本真实执行并通过，有回执",
    "ARTIFACT": "文件存在且哈希绑定",
    "RUNTIME": "真实设备/编辑器观察",
    "HUMAN": "人工确认或批准回执",
    "DECLARED": "作者声明，未经验证",
    "NOT_YET": "尚不存在",
}

ALLOWED_STATUS = {"done", "in_progress", "ready", "blocked", "gated", "failed", "unknown", "stale"}


def derived(value, fact: Fact | None, *, stale: bool = False, status: str | None = None,
            detail: str | None = None, evidence: str | None = None) -> dict:
    payload = {
        "value": value,
        "source": fact.source if fact else None,
        "source_sha256": fact.sha256 if fact else None,
        "as_of": fact.as_of if fact else None,
        "evidence": evidence or (fact.evidence if fact else "NOT_YET"),
        "stale": bool(stale),
        "detail": detail,
    }
    if status:
        if status not in ALLOWED_STATUS:
            raise ValueError(f"invalid status: {status}")
        payload["status"] = status
    return payload


_M5_MOD = None

def _m5(root: Path):
    """动态加载产品侧 M5 检查器（权威批准校验的唯一实现，避免内核重复实现规则）。"""
    global _M5_MOD
    if _M5_MOD is None:
        import importlib.util
        path = root / "source-data/christmas-buddy/m5_manifest.py"
        spec = importlib.util.spec_from_file_location("cb_m5_manifest_authority", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _M5_MOD = mod
    return _M5_MOD


def _lean_inputs_digest(root: Path) -> str | None:
    """Lean 证明输入的内容身份（Review #4729587875：不使用时间戳比较）。
    与 verify_proof.py 记录的 inputs_sha256 同一算法：proof/src/**/*.lean +
    Axioms.lean + lean-toolchain + lakefile.lean 的 (相对路径, sha256) 规范序哈希。"""
    import hashlib
    proof = root / "source-data/christmas-buddy/proof"
    files: list[tuple[str, str]] = []
    src = proof / "src"
    if src.is_dir():
        for f in sorted(src.rglob("*.lean")):
            files.append((f.relative_to(proof).as_posix(),
                          hashlib.sha256(f.read_bytes()).hexdigest()))
    for extra in ("Axioms.lean", "lean-toolchain", "lakefile.lean"):
        f = proof / extra
        if f.is_file():
            files.append((extra, hashlib.sha256(f.read_bytes()).hexdigest()))
    files.sort(key=lambda x: x[0])
    h = hashlib.sha256()
    for rel, sha in files:
        h.update(rel.encode())
        h.update(sha.encode())
    return h.hexdigest()


def _manifest_drift(root: Path, manifest: dict) -> list[dict]:
    """逐工件重算哈希，返回漂移清单（只读；不修改工件）。"""
    from .util import directory_manifest

    base = root / "source-data/christmas-buddy"
    drift = []
    for entry in manifest.get("artifacts", []):
        rel = entry.get("path", "")
        target = base / rel
        if entry.get("status") != "BOUND":
            continue
        if rel.endswith("/"):
            if not target.is_dir():
                drift.append({"path": rel, "reason": "missing_directory"})
                continue
            current = directory_manifest(target, base)["dir_sha256"]
            if current != entry.get("sha256"):
                drift.append({"path": rel, "reason": "directory_hash_changed"})
        else:
            if not target.is_file():
                drift.append({"path": rel, "reason": "missing"})
            elif sha256_file(target) != entry.get("sha256"):
                drift.append({"path": rel, "reason": "hash_changed"})
    declared_not_yet = {e.get("path") for e in manifest.get("not_yet", [])}
    bound_paths = {e.get("path") for e in manifest.get("artifacts", [])}
    for rel in declared_not_yet:
        target = base / rel
        exists = target.is_dir() if rel.endswith("/") else target.is_file()
        if exists:
            drift.append({"path": rel, "reason": "not_yet_but_exists"})
    for rel in bound_paths:
        if rel in declared_not_yet:
            drift.append({"path": rel, "reason": "duplicate_registration"})
    return drift


def _bom_rows(text: str | None) -> list[dict]:
    if not text:
        return []
    return list(csv.DictReader(io.StringIO(text)))


def derive_christmas(root: Path, src: ProjectSources, receipt_map: dict) -> dict:
    manifest = src.get("manifest") or {}
    spec = src.get("release_spec") or {}
    verification = src.get("verification") or {}
    tasks = src.get("tasks") or {}
    workflow = src.get("workflow") or {}
    netlist = src.get("netlist") or {}
    project_evidence = src.get("eda_project") or {}
    bom = _bom_rows(src.get("bom"))

    drift = _manifest_drift(root, manifest)
    manifest_fact = src.fact("manifest", None, evidence="TESTED")
    manifest_fresh = not drift

    release = manifest.get("release_candidate", {})
    tuple_values = release.get("tuple") or spec.get("tuple") or {}
    complete_slots = [k for k, v in tuple_values.items() if v is not None]
    approval_state = (spec.get("approval_state") or release.get("approval_state") or "UNKNOWN")
    frozen = spec.get("frozen_registry") or []
    records = spec.get("approval_records") or []

    lean_theorems = verification.get("theorems") or {}
    lean_result = verification.get("result")
    lean_violations = verification.get("violations") or []
    lean_date = as_date(verification.get("date"))
    # 新鲜度 = 输入内容身份比较（Review #4729587875）；无内容指纹时回退到一致纪元
    current_lean_inputs = _lean_inputs_digest(root)
    recorded_lean_inputs = verification.get("inputs_sha256")
    if recorded_lean_inputs:
        lean_stale = bool(current_lean_inputs and current_lean_inputs != recorded_lean_inputs)
    else:
        import datetime as _dt
        lean_src = root / "source-data/christmas-buddy/proof/src"
        newest = max((p.stat().st_mtime for p in lean_src.rglob("*.lean")), default=0) \
            if lean_src.is_dir() else 0
        boundary = (lean_date - _dt.date(1970, 1, 1)).days * 86400 + 86400 if lean_date else 0
        lean_stale = bool(boundary and newest > boundary)

    bound = [e for e in manifest.get("artifacts", []) if e.get("status") == "BOUND"]
    not_yet = manifest.get("not_yet", [])
    bom_checked = sum(1 for row in bom if (row.get("采购状态") or "").upper() == "CHECK")
    bom_hold = sum(1 for row in bom if (row.get("采购状态") or "").upper() == "HOLD")
    bom_total = len(bom)

    erc = netlist.get("erc") or {}
    erc_errors = erc.get("errors", erc.get("error_count"))
    if isinstance(erc_errors, list):
        erc_errors = len(erc_errors)

    rsummary = receipts_mod.summary("christmas-buddy", receipt_map)

    receipt_values = {}
    for name, item in receipt_map.items():
        receipt_values[name] = derived(
            item.get("status"), Fact(True, f"source-data/christmas-buddy/receipts/{name}.json",
                                     item.get("started_at"), "TESTED"),
            stale=bool(item.get("stale")),
            detail=(f"{item.get('counts', {}).get('total', '')} 用例; {item.get('duration_s')}s"
                    if item.get("counts") else f"{item.get('duration_s')}s"),
        )

    # 制造资格：结构推导，不由工作台自行授予
    # 制造资格：复用 M5 权威批准校验 approval_consistency（精确匹配候选四元组、
    # release_hash、批准人身份与冻结注册表成员；Review #4729587868）。
    rc_for_auth = {
        "product": release.get("product") or spec.get("product"),
        "tuple": tuple_values,
        "source_commit": release.get("source_commit") or spec.get("source_commit"),
        "release_hash": release.get("release_hash") or spec.get("release_hash"),
        "approval_state": approval_state,
        "approver": spec.get("approver") if "approver" in spec else release.get("approver"),
        "approval_records": records,
        "frozen_registry": frozen,
    }
    try:
        approval_errors = _m5(root).approval_consistency(rc_for_auth)
    except Exception as exc:  # 检查器异常不得转为 PASS
        approval_errors = [f"M5 批准校验异常: {exc}"]
    manufacturing = {
        "authorized": (approval_state == "APPROVED" and len(complete_slots) == 4
                       and bool(records) and manifest_fresh and not approval_errors),
        "reasons": [],
        "approval_errors": approval_errors,
    }
    if approval_state != "APPROVED":
        manufacturing["reasons"].append(f"候选状态为 {approval_state}，未获人工批准")
    if len(complete_slots) != 4:
        manufacturing["reasons"].append(f"版本四元组仅冻结 {len(complete_slots)}/4 段")
    if not records:
        manufacturing["reasons"].append("批准注册表为空")
    if drift:
        manufacturing["reasons"].append(f"Manifest 漂移 {len(drift)} 项")
    if approval_errors:
        manufacturing["reasons"].extend(f"M5 权威校验: {e}" for e in approval_errors)

    if drift:
        state = "stale"
    elif approval_state == "APPROVED" and manufacturing["authorized"]:
        state = "ready"
    else:
        state = "in_progress"

    return {
        "id": "christmas-buddy",
        "title": src.title,
        "kind": "m5-release",
        "state": state,
        "state_detail": ("Manifest 与实时工件不一致，旧证据必须重跑" if drift
                         else "预研工件与证明已绑定；真实 EDA 工程与制造包尚未完成"),
        "sources": {
            "manifest": manifest_fact.as_dict() if manifest_fact else None,
            "release_spec": src.fact("release_spec", None, evidence="TESTED").as_dict(),
            "verification": src.fact("verification", None, evidence="PROVEN").as_dict(),
            "tasks": src.fact("tasks", None, evidence="ARTIFACT").as_dict(),
            "netlist": src.fact("netlist", None, evidence="TESTED").as_dict(),
        },
        "release": {
            "product": release.get("product") or spec.get("product"),
            "tuple": tuple_values,
            "tuple_complete": len(complete_slots),
            "approval_state": derived(approval_state, src.fact("release_spec", approval_state,
                                                               evidence="TESTED")),
            "frozen_registry": derived(len(frozen), src.fact("release_spec", frozen,
                                                             evidence="TESTED")),
            "approval_records": derived(len(records), src.fact("release_spec", records,
                                                               evidence="TESTED")),
            "release_hash": release.get("release_hash"),
            "manifest_hash": release.get("manifest_hash"),
            "source_commit": release.get("source_commit") or spec.get("source_commit"),
            "drift": drift,
            "manifest_stale": not manifest_fresh,
            "manufacturing": manufacturing,
        },
        "proof": {
            "theorem_count": derived(len(lean_theorems), src.fact("verification", len(lean_theorems),
                                                                  evidence="PROVEN"),
                                     stale=lean_stale),
            "result": derived(lean_result, src.fact("verification", lean_result, evidence="PROVEN"),
                              stale=lean_stale),
            "violations": derived(len(lean_violations), src.fact("verification", len(lean_violations),
                                                                 evidence="PROVEN"),
                                  stale=lean_stale),
            "toolchain": verification.get("toolchain"),
            "axiom_whitelist": verification.get("axiom_whitelist", []),
            "as_of": verification.get("date"),
        },
        "artifacts": {
            "bound": derived(len(bound), manifest_fact),
            "not_yet": derived(len(not_yet), manifest_fact),
            "drift_count": derived(len(drift), manifest_fact),
            "by_slot": {slot: sum(1 for e in bound if e.get("version_slot") == slot)
                        for slot in ("pcb", "cad", "fw", "bom", "design")},
        },
        "bom": {
            "total": derived(bom_total, src.fact("bom", bom_total, evidence="ARTIFACT")),
            "check": derived(bom_checked, src.fact("bom", bom_checked, evidence="DECLARED"),
                             detail="数据手册已核，立创编号未定"),
            "hold": derived(bom_hold, src.fact("bom", bom_hold, evidence="DECLARED"),
                            detail="未选型/未核价，不得下单"),
            "sample": bom[:8],
        },
        "eda": {
            "netlist_erc_errors": derived(erc_errors, src.fact("netlist", erc_errors, evidence="TESTED"),
                                          detail="模型网表 ERC，不等于 EDA 工程 DRC"),
            "project": derived(bool(project_evidence), src.fact("eda_project", None, evidence="RUNTIME"),
                               detail=(project_evidence or {}).get("summary")),
        },
        "checks": {
            "summary": rsummary,
            "receipts": receipt_values,
            "register": [c.get("name") for c in (src.get("register") or {}).get("checks", [])],
        },
        "issues": src.issues,
        "today": None,
    }


def derive_space(root: Path, src: ProjectSources, checker: dict, receipt_map: dict) -> dict:
    project = src.get("project") or {}
    facts = checker.get("facts") or {}
    checks = checker.get("checks") or {}
    quad = facts.get("quad") or project.get("version_contract", {}).get("revisions", {})
    complete_slots = [k for k, v in quad.items() if v is not None]
    rsummary = receipts_mod.summary("space-buddy-r1", receipt_map)
    ok = bool(checker.get("ok"))
    receipt_values = {
        name: derived(item.get("status"),
                      Fact(True, f"hardware/space-buddy-r1/receipts/{name}.json",
                           item.get("started_at"), "TESTED"),
                      stale=bool(item.get("stale")),
                      detail=f"{item.get('duration_s')}s")
        for name, item in receipt_map.items()
    }
    return {
        "id": "space-buddy-r1",
        "title": src.title,
        "kind": "hardware-validator",
        "ok": ok,
        "nine": _nine(project),
        "state": ("in_progress" if ok else "failed"),
        "state_detail": "四元组、CAD 回执与产品就绪由 hardware/check_project.py 单入口推导",
        "sources": {
            "project": src.fact("project", None, evidence="ARTIFACT").as_dict(),
            "checker": {
                "value": "ok" if ok else "failed",
                "source": "hardware/check_project.py",
                "as_of": None,  # 校验器每次运行时间不同；版本以 project.json 哈希为准
                "evidence": "TESTED",
                "sha256": None,
                "detail": checker.get("error"),
            },
        },
        "release": {
            "product": project.get("product"),
            "tuple": quad,
            "tuple_complete": len(complete_slots),
            "approval_state": derived("N/A（无 M5 候选）", None, evidence="NOT_YET"),
            "frozen_registry": derived(0, None, evidence="NOT_YET"),
            "approval_records": derived(0, None, evidence="NOT_YET"),
            "release_hash": None,
            "manifest_hash": None,
            "source_commit": None,
            "drift": [],
            "manifest_stale": False,
            "manufacturing": {
                "authorized": bool(facts.get("manufacturing_authorized")),
                "reasons": facts.get("product_ready_reasons") or [],
            },
        },
        "proof": {
            "theorem_count": derived(0, None, evidence="NOT_YET",
                                     detail="Space Buddy 无 Lean 合同；不伪造"),
            "result": derived("N/A", None, evidence="NOT_YET"),
            "violations": derived(0, None, evidence="NOT_YET"),
            "toolchain": None,
            "axiom_whitelist": [],
            "as_of": None,
        },
        "artifacts": {
            "bound": derived(len((project.get("domains") or {})), src.fact("project", None,
                                                                            evidence="ARTIFACT")),
            "not_yet": derived(len(facts.get("package_missing") or []), None, evidence="NOT_YET"),
            "drift_count": derived(len(facts.get("cad_evidence_diffs") or []), None, evidence="TESTED"),
            "by_slot": {slot: (1 if value is not None else 0) for slot, value in quad.items()},
        },
        "bom": {"total": derived(0, None, evidence="NOT_YET"), "check": derived(0, None, evidence="NOT_YET"),
                "hold": derived(0, None, evidence="NOT_YET"), "sample": []},
        "eda": {
            "netlist_erc_errors": derived(0 if facts.get("eda_project_verified") else None, None,
                                          evidence="TESTED" if facts.get("eda_project_verified") else "NOT_YET",
                                          detail=facts.get("pcb_status")),
            "project": derived(bool(facts.get("eda_project_verified")), None,
                               evidence="TESTED" if facts.get("eda_project_verified") else "NOT_YET",
                               detail=facts.get("pcb_status")),
        },
        "checks": {
            "summary": rsummary,
            "receipts": receipt_values,
            "register": list(checks.keys()),
            "checker_checks": checks,
        },
        "facts": facts,
        "issues": src.issues,
    }


def _nine(project: dict) -> dict:
    nine = dict(project.get("workbench_nine") or {})
    nine.setdefault("appearance_progress",
                    (project.get("appearance") or {}).get("g2_3_refinements", "见项目记录"))
    return nine


def derive_environment(root: Path, env: dict | None, probe: dict | None) -> dict:
    env = env or {}
    checks = []
    if probe:
        for item in probe.get("components", []):
            checks.append(item)
    return {
        "record": {
            "date": env.get("date"),
            "state": env.get("state"),
            "cli_version": env.get("editor_cli_version"),
            "application": env.get("application"),
            "activation_accepted_at": env.get("activation_accepted_at"),
            "editor_round_trip": env.get("editor_round_trip"),
        },
        "probe": probe or {"status": "not_run", "components": []},
        "checks": checks,
    }
