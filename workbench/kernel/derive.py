"""派生状态：一切数字与结论从真实工件计算，并携带来源/版本/时间/证据等级。

A2：制造资格**只有一条权威规则**——M5（``kernel/adapters/m5.py`` 直接调用
``m5_manifest.py`` 的真实函数）。本文件不再自行判断“批准记录非空即可授权”之类
的简化规则；验证器不可用或候选不匹配时，一切制造结论保持 HOLD。

七态阶梯（不得相互冒充）：
  1 工件存在 → 2 验证通过 → 3 候选冻结 → 4 发布批准 → 5 允许下单
  → 6 允许首次通电 → 7 实际通电观察
"""
from __future__ import annotations

import csv
import io
from pathlib import Path

from .adapters import m5 as m5_adapter
from . import receipts as receipts_mod
from .sources import Fact, ProjectSources
from .util import read_json, sha256_file

# 证据等级（与 governance 三层一致；不得互相冒充）
EVIDENCE_LEVELS = ("PROVEN", "TESTED", "ARTIFACT", "RUNTIME", "HUMAN", "DECLARED", "NOT_YET")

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


def _bom_rows(text: str | None) -> list[dict]:
    if not text:
        return []
    return list(csv.DictReader(io.StringIO(text)))


def _lean_currency(receipt_map: dict) -> tuple[bool, str | None]:
    """Lean 证据是否现势：由 proof 回执（内容身份绑定）判定，不用文件 mtime。"""
    receipt = receipt_map.get("lean_proof")
    if receipt is None:
        return False, "尚无 lean_proof 回执"
    if receipt.get("status") != "PASS":
        return False, f"lean_proof 回执状态 {receipt.get('status')}"
    if receipt.get("stale"):
        return False, "lean_proof 回执已过期: " + "; ".join(receipt.get("stale_reasons") or [])
    return True, None


def _eda_lease_status(workspace: dict | None):
    """A3：当前工程写入责任人（租约状态）；只读查询，无锁时 state=free。"""
    try:
        from .eda_lease import EdaLease
        path = Path((workspace or {}).get("project", {}).get("path", "")).expanduser()
        if not path.exists():
            return {"state": "unknown", "detail": "工程路径不可用"}
        return EdaLease().status(path)
    except Exception as exc:  # noqa: BLE001
        return {"state": "error", "detail": f"{type(exc).__name__}: {exc}"[:160]}


def _json_or_none(path: Path):
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def _product_evidence_records(root: Path) -> dict:
    """P0 产品证据（选型表/焊盘映射/正式替换/双路径/切片/语音）——只读摘要。"""
    eda = root / "source-data/christmas-buddy/eda"
    table = _json_or_none(eda / "selection-table-v2.json") or {}
    padmap = _json_or_none(eda / "pad-map-v2.json") or {}
    formal_old = _json_or_none(eda / "formal-candidate/receipt.json") or {}
    formal = _json_or_none(eda / "formal-candidate-b6/receipt.json") or formal_old
    drc = _json_or_none(eda / "formal-candidate-b6/drc-summary.json") or {}
    dual = _json_or_none(eda / "dual-path-receipt.json") or {}
    slicing = _json_or_none(root / "source-data/christmas-buddy/mech/outputs/print-coupon/sliced/slicing-receipt.json") or {}
    voice = _json_or_none(root / "source-data/christmas-buddy/ai/demo-output/receipt.json") or {}
    counts = table.get("counts") or {}
    ready = sum(v for k, v in counts.items() if k in {"ready", "ready_stock_unverified"})
    pads = padmap.get("counts") or {}
    phys = _json_or_none(eda / "physical-netlist.json") or {}
    return {
        "physical_netlist": derived((phys.get("summary") or {}).get("physical_devices", 0), None,
                                    evidence="TESTED",
                                    detail=(f"物理网表 {phys['summary']['physical_devices']} 位号；"
                                            f"阻塞 {phys['summary']['blocked']}；错误 {phys['summary']['errors']}"
                                            if phys else "物理网表缺失")),
        "selection": derived(len(table.get("designators") or []), None, evidence="TESTED",
                             detail=(f"就绪 {ready}；阻塞 {counts}" if table else "选型表缺失")),
        "pad_map": derived(pads.get("verified", 0), None, evidence="TESTED",
                           detail=f"verified {pads.get('verified', 0)}/{pads.get('devices', 0)} 位号"),
        "formal_candidate": derived(formal.get("devices") or len(formal.get("replaced") or []),
                                    None, evidence="TESTED",
                                    detail=("B6 add 路径正式候选："
                                            f"{formal.get('devices')} 器件，{formal.get('wired_pads')} 焊盘连线，"
                                            f"{formal.get('nc_pads')} NC，"
                                            f"pin-net 差异 {len(formal.get('pin_mismatches') or [])}，"
                                            f"意外网络 {len(formal.get('unexpected_export_nets') or [])}；"
                                            f"真实 ERC {drc.get('errors', '?')} error / {drc.get('warnings', '?')} warning"
                                            + (f"；ATTRMATCHCODE 待 GUI 刷新：{','.join(drc.get('attrmatchcode_refs') or [])}"
                                               if drc.get('attrmatchcode_refs') else "")
                                            if formal.get("schema") == "cbu-formal-b6/1.0" else
                                            "replace 路径已证伪（Footprint 未持久化）；"
                                            "add 路径试验 U4/J10 封装已持久化，正式重建待进行"
                                            if formal.get("result") == "INVALID" else
                                            f"库替换 {len(formal.get('replaced') or [])} 位号，"
                                            f"pin-net 差异 {len(formal.get('pin_net_mismatches') or [])}；"
                                            f"跳过 {len(formal.get('skipped') or [])}（模块/无 C）")),
        "dual_path": derived(dual.get("result"), None, evidence="TESTED",
                             detail="快照恢复与从网表重建双路径真实导出"),
        "slicing": derived(len((slicing.get("parts") or {})), None, evidence="RUNTIME",
                           detail=(slicing.get("tool") or "无切片回执")[:60]),
        "voice": derived(bool(voice), None, evidence="RUNTIME",
                         detail="本地 ASR+TTS 链路回执（GPT 未接入，模拟回复不得称为真实对话）"),
    }


def _product_records(root: Path, src: ProjectSources) -> dict:
    """PR #44 带入的产品侧记录：EDA 工程登记 / AI 语音 / 打印入口（作者记录=DECLARED）。"""
    register = src.get("register") or {}
    phase5 = register.get("phase5_artifacts") or {}
    workspace = src.get("workspace") or {}

    ai_receipt = None
    ai_path = root / "source-data/christmas-buddy/ai/demo-output/receipt.json"
    if ai_path.is_file():
        try:
            payload = read_json(ai_path)
            ai_receipt = {
                "value": payload,
                "source": "source-data/christmas-buddy/ai/demo-output/receipt.json",
                "as_of": None,
                "evidence": "RUNTIME",
                "sha256": sha256_file(ai_path),
                "detail": "本地 ASR+TTS 语音链路真实运行的回执（LLM 未接，属模拟角色回复）",
            }
        except (OSError, ValueError):
            ai_receipt = {"value": None, "evidence": "NOT_YET", "detail": "回执不可读"}

    return {
        "eda_workspace": derived(
            bool(workspace), src.fact("workspace", None, evidence="DECLARED"),
            detail=(workspace or {}).get("schematic_status", {}).get("version")
            or "EDA 工程登记缺失"),
        "ai_voice": ai_receipt or derived(False, None, evidence="NOT_YET",
                                          detail="无 AI 语音运行回执"),
        "print_entry": derived(bool(phase5.get("print_entry")),
                               src.fact("register", None, evidence="DECLARED"),
                               detail=(phase5.get("print_entry") or {}).get("status")
                               or "打印入口未登记"),
        **(_product_evidence_records(root)),
        "eda_lease": (lambda st: derived(
            st, None, evidence="TESTED",
            detail=(f"持锁者 {st.get('holder')}（scope={st.get('scope')}, "
                    f"start={st.get('started_at')}）" if st.get("state") == "held"
                    else f"state={st.get('state')}（无 Agent 正在写工程）")))(
            _eda_lease_status(workspace)),
    }


def derive_christmas(root: Path, src: ProjectSources, receipt_map: dict) -> dict:
    manifest = src.get("manifest") or {}
    spec = src.get("release_spec") or {}
    verification = src.get("verification") or {}
    netlist = src.get("netlist") or {}
    bom = _bom_rows(src.get("bom"))

    # —— 唯一权威：M5 适配器（不可用 → 全部 HOLD） ——
    m5 = m5_adapter.authoritative(root)
    integrity = m5["integrity"]
    identity = m5["identity"]
    approval = m5["approval"]
    ladder = m5["ladder"]
    artifacts_live = m5["artifacts"]

    drift = list(integrity["errors"])
    if m5["verifier_run"] and not m5["verifier_run"]["pass"]:
        tail_lines = (m5["verifier_run"]["tail"] or "").splitlines()
        drift.append("权威验证器运行失败: " + (tail_lines[-1] if tail_lines else "")[:160])
    if not m5["available"]:
        drift.append(f"M5 验证器不可用（一切制造结论 HOLD）: {m5['error']}")

    tuple_values = identity.get("tuple") or spec.get("tuple") or {}
    complete_slots = [k for k, v in tuple_values.items() if v is not None]

    lean_current, lean_reason = _lean_currency(receipt_map)
    lean_theorems = verification.get("theorems") or {}

    bound_count = artifacts_live.get("bound", 0)
    not_yet_count = artifacts_live.get("not_yet", 0)
    manifest_fact = src.fact("manifest", None, evidence="TESTED")
    bound_entries = [e for e in manifest.get("artifacts", []) if e.get("status") == "BOUND"]
    by_slot = {slot: sum(1 for e in bound_entries if e.get("version_slot") == slot)
               for slot in ("pcb", "cad", "fw", "bom", "design")}

    bom_checked = sum(1 for row in bom if (row.get("采购状态") or "").upper() == "CHECK")
    bom_hold = sum(1 for row in bom if (row.get("采购状态") or "").upper() == "HOLD")

    erc = netlist.get("erc") or {}
    erc_errors = erc.get("errors", erc.get("error_count"))
    if isinstance(erc_errors, list):
        erc_errors = len(erc_errors)

    rsummary = receipts_mod.summary("christmas-buddy", receipt_map)
    receipt_values = {}
    for name, item in receipt_map.items():
        stale_reasons = item.get("stale_reasons") or []
        detail = "；".join(stale_reasons) if stale_reasons else (
            f"{(item.get('counts') or {}).get('total', '')} 用例; {item.get('duration_s')}s"
            if item.get("counts") else f"{item.get('duration_s')}s")
        receipt_values[name] = derived(item.get("status"),
                                       Fact(True, f"source-data/christmas-buddy/receipts/{name}.json",
                                            item.get("started_at"), "TESTED"),
                                       stale=bool(item.get("stale")), detail=detail)

    # 七态阶梯：power_on_allowed 由人工门禁回执推导（build_data 在 evaluate_gates 后回填）
    ladder_out = {name: dict(step) for name, step in ladder.items()}
    def _detail(step):
        detail = step.get("detail")
        if isinstance(detail, list):
            return "；".join(str(x) for x in detail)
        return str(detail) if detail else "见验证中心"

    unmet = [f"{name}: {_detail(step)}"
             for name, step in ladder.items()
             if name in {"verification_passed", "frozen", "approved", "order_allowed"}
             and not step["value"]]
    manufacturing = {
        # 4 发布批准（结构事实，来自 approval_consistency），验证器不可用即 False
        "authorized": bool(ladder["approved"]["value"]) and m5["available"],
        "order_allowed": bool(ladder["order_allowed"]["value"]),
        "power_on_allowed": False,   # build_data 结合制造授权回执回填
        "power_on_observed": False,  # 仅 RUNTIME 观察
        "available": m5["available"],
        "verifier": m5["verifier_run"],
        "reasons": unmet[:8],
    }

    state = "stale" if drift else "in_progress"
    state_detail = ("Manifest 与实时工件不一致，旧证据必须重跑" if drift
                    else "预研工件与证明已绑定；真实 EDA 工程连接、制造包与批准尚未完成")

    return {
        "id": "christmas-buddy",
        "title": src.title,
        "kind": "m5-release",
        "state": state,
        "state_detail": state_detail,
        "sources": {
            "manifest": manifest_fact.as_dict() if manifest_fact else None,
            "release_spec": src.fact("release_spec", None, evidence="TESTED").as_dict(),
            "verification": src.fact("verification", None, evidence="PROVEN").as_dict(),
            "tasks": src.fact("tasks", None, evidence="ARTIFACT").as_dict(),
            "netlist": src.fact("netlist", None, evidence="TESTED").as_dict(),
            "m5_authority": {
                "value": "m5_manifest.py",
                "source": "workbench/kernel/adapters/m5.py",
                "as_of": None,
                "evidence": "TESTED",
                "sha256": None,
                "detail": (f"verifier exit={m5['verifier_run']['exit_code']}"
                           if m5["verifier_run"] else (m5["error"] or "未运行")),
            },
        },
        "release": {
            "product": identity.get("product") or spec.get("product"),
            "tuple": tuple_values,
            "tuple_complete": len(complete_slots),
            "approval_state": derived(approval.get("state"),
                                      src.fact("release_spec", approval.get("state"),
                                               evidence="TESTED"),
                                      detail="；".join(approval.get("errors") or []) or None),
            "frozen_registry": derived(len(spec.get("frozen_registry") or []),
                                       src.fact("release_spec", spec.get("frozen_registry"),
                                                evidence="TESTED"),
                                       detail=f"候选在册={approval.get('frozen_member')}"),
            "approval_records": derived(approval.get("records", 0),
                                        src.fact("release_spec", spec.get("approval_records"),
                                                 evidence="TESTED"),
                                        detail=f"精确匹配={approval.get('exact_match')}"),
            "release_hash": identity.get("release_hash"),
            "manifest_hash": identity.get("manifest_hash"),
            "source_commit": identity.get("source_commit") or spec.get("source_commit"),
            "drift": drift,
            "manifest_stale": bool(drift),
            "manufacturing": manufacturing,
        },
        "ladder": ladder_out,
        "proof": {
            "theorem_count": derived(len(lean_theorems),
                                     src.fact("verification", len(lean_theorems), evidence="PROVEN"),
                                     stale=not lean_current, detail=lean_reason),
            "result": derived(verification.get("result"),
                              src.fact("verification", verification.get("result"), evidence="PROVEN"),
                              stale=not lean_current, detail=lean_reason),
            "violations": derived(len(verification.get("violations") or []),
                                  src.fact("verification", len(verification.get("violations") or []),
                                           evidence="PROVEN"),
                                  stale=not lean_current),
            "toolchain": verification.get("toolchain"),
            "axiom_whitelist": verification.get("axiom_whitelist", []),
            "as_of": verification.get("date"),
            "currency_basis": "lean_proof 回执（输入内容身份绑定），非文件 mtime",
        },
        "artifacts": {
            "bound": derived(bound_count, manifest_fact),
            "not_yet": derived(not_yet_count, manifest_fact),
            "drift_count": derived(len(drift), manifest_fact),
            "by_slot": by_slot,
        },
        "bom": {
            "total": derived(len(bom), src.fact("bom", len(bom), evidence="ARTIFACT")),
            "check": derived(bom_checked, src.fact("bom", bom_checked, evidence="DECLARED"),
                             detail="数据手册已核，立创编号未定"),
            "hold": derived(bom_hold, src.fact("bom", bom_hold, evidence="DECLARED"),
                            detail="未选型/未核价，不得下单"),
            "sample": bom[:8],
        },
        "eda": {
            "netlist_erc_errors": derived(erc_errors, src.fact("netlist", erc_errors, evidence="TESTED"),
                                          detail="模型网表 ERC，不等于 EDA 工程 DRC"),
            "project": derived(None, src.fact("eda_project", None, evidence="RUNTIME"),
                               detail=(src.get("eda_project") or {}).get("summary")),
        },
        "product_records": _product_records(root, src),
        "checks": {
            "summary": rsummary,
            "receipts": receipt_values,
            "register": [c.get("name") for c in (src.get("register") or {}).get("checks", [])],
        },
        "issues": src.issues,
    }


def derive_space(root: Path, src: ProjectSources, checker: dict, receipt_map: dict) -> dict:
    project = src.get("project") or {}
    facts = checker.get("facts") or {}
    checks = checker.get("checks") or {}
    quad = facts.get("quad") or project.get("version_contract", {}).get("revisions", {})
    complete_slots = [k for k, v in quad.items() if v is not None]
    rsummary = receipts_mod.summary("space-buddy-r1", receipt_map)
    ok = bool(checker.get("ok"))
    receipt_values = {}
    for name, item in receipt_map.items():
        stale_reasons = item.get("stale_reasons") or []
        receipt_values[name] = derived(item.get("status"),
                                       Fact(True, f"hardware/space-buddy-r1/receipts/{name}.json",
                                            item.get("started_at"), "TESTED"),
                                       stale=bool(item.get("stale")),
                                       detail="；".join(stale_reasons) or f"{item.get('duration_s')}s")
    nine = dict(project.get("workbench_nine") or {})
    nine.setdefault("appearance_progress",
                    (project.get("appearance") or {}).get("g2_3_refinements", "见项目记录"))
    return {
        "id": "space-buddy-r1",
        "title": src.title,
        "kind": "hardware-validator",
        "ok": ok,
        "nine": nine,
        "state": ("in_progress" if ok else "failed"),
        "state_detail": "四元组、CAD 回执与产品就绪由 hardware/check_project.py 单入口推导",
        "sources": {
            "project": src.fact("project", None, evidence="ARTIFACT").as_dict(),
            "checker": {
                "value": "ok" if ok else "failed",
                "source": "hardware/check_project.py",
                "as_of": None,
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
                "order_allowed": False,
                "power_on_allowed": False,
                "power_on_observed": False,
                "available": ok,
                "reasons": facts.get("product_ready_reasons") or [],
            },
        },
        "ladder": {},
        "proof": {
            "theorem_count": derived(0, None, evidence="NOT_YET",
                                     detail="Space Buddy 无 Lean 合同；不伪造"),
            "result": derived("N/A", None, evidence="NOT_YET"),
            "violations": derived(0, None, evidence="NOT_YET"),
            "toolchain": None,
            "axiom_whitelist": [],
            "as_of": None,
            "currency_basis": None,
        },
        "artifacts": {
            "bound": derived(len((project.get("domains") or {})),
                             src.fact("project", None, evidence="ARTIFACT")),
            "not_yet": derived(len(facts.get("package_missing") or []), None, evidence="NOT_YET"),
            "drift_count": derived(len(facts.get("cad_evidence_diffs") or []), None, evidence="TESTED"),
            "by_slot": {slot: (1 if value is not None else 0) for slot, value in quad.items()},
        },
        "bom": {"total": derived(0, None, evidence="NOT_YET"),
                "check": derived(0, None, evidence="NOT_YET"),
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


def derive_environment(root: Path, env: dict | None, probe: dict | None) -> dict:
    env = env or {}
    checks = list((probe or {}).get("components", []))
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
