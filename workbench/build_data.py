#!/usr/bin/env python3
"""Build the private hardware workbench view from real artifacts.

V2 原则：``workbench.json`` 是派生视图，不是事实来源。
- 事实：真实工件、检查回执、决策回执、环境探针。
- 计算：``workbench/kernel``（derive / dag / gates / receipts / envprobe）。
- 生成：本脚本。禁止手工编辑 ``web/workbench.json``；测试会比对重建结果。

用法：
  python3 workbench/build_data.py            # 生成（含实时环境探针）
  python3 workbench/build_data.py --no-probe # 跳过探针（快速重建）
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import derive, envprobe, gates, receipts, sources, verify  # noqa: E402
from workbench.kernel.dag import active_frontier, evaluate  # noqa: E402
from workbench.kernel.util import atomic_write_json, read_json, rel  # noqa: E402

CATALOG = ROOT / "workbench/catalog.json"
TARGET = ROOT / "workbench/web/workbench.json"


def load_catalog() -> dict:
    return read_json(CATALOG)


def build(*, probe_env: bool = True) -> dict:
    catalog = load_catalog()
    presentation = catalog.get("projects", {})

    # ---- Christmas Buddy ----
    cb_src = sources.christmas_sources(ROOT)
    cb_receipts = receipts.load_receipts(ROOT, "christmas-buddy")
    cb_state = derive.derive_christmas(ROOT, cb_src, cb_receipts)
    cb_decisions = gates.DecisionStore().for_project("christmas-buddy")
    cb_gates = gates.evaluate_gates("christmas-buddy", cb_decisions, cb_state)
    book = cb_src.get("tasks") or {"tasks": []}
    cb_dag = evaluate(book, ROOT, "christmas-buddy", cb_receipts, cb_gates)

    # 七态阶梯第 6/7 态：允许首次通电 = 允许下单 AND 制造授权门禁已关闭；
    # 实际通电观察只认 RUNTIME 证据（当前为 False，不冒充）
    fabrication_closed = bool(cb_gates.get("fabrication", {}).get("closed"))
    order_structural = bool(cb_state["release"]["manufacturing"]["order_allowed"])
    order_entry = order_structural and fabrication_closed
    power_on_allowed = order_entry
    cb_state["release"]["manufacturing"]["order_entry"] = order_entry
    cb_state["release"]["manufacturing"]["power_on_allowed"] = power_on_allowed
    cb_state["ladder"]["power_on_allowed"]["value"] = power_on_allowed
    cb_state["ladder"]["power_on_allowed"]["detail"] = (
        "允许下单=是，制造授权回执=是" if power_on_allowed else
        f"order_structural={order_structural}, fabrication_gate_closed={fabrication_closed}")
    cb_verify = verify.build(
        ROOT,
        cb_src.get("netlist_trace") or {},
        cb_src.get("verification") or {},
        cb_src.get("manifest") or {},
        cb_receipts,
        cb_gates,
        (cb_src.get("product_spec") or {}).get("requirements", []),
    )
    try:
        lessons = read_json(ROOT / "workbench/knowledge/lessons.json")
    except (OSError, ValueError):
        lessons = {"lessons": [], "error": "lessons.json unreadable"}

    # ---- Space Buddy R1 ----
    sb_src = sources.space_buddy_sources(ROOT)
    sb_checker = sources.run_space_buddy_checker(ROOT)
    sb_receipts = receipts.load_receipts(ROOT, "space-buddy-r1")
    sb_state = derive.derive_space(ROOT, sb_src, sb_checker, sb_receipts)
    sb_decisions = gates.DecisionStore().for_project("space-buddy-r1")
    sb_gates = gates.evaluate_gates("space-buddy-r1", sb_decisions, sb_state)

    # ---- Environment ----
    env_loaded = sources.load_environment_record(ROOT)
    probe = envprobe.probe(ROOT) if probe_env else {"status": "not_run", "components": [],
                                                    "ok": None, "checked_at": None}
    environment = derive.derive_environment(ROOT, env_loaded.data, probe)

    # ---- Presentation merge（只取身份/文案，不取状态） ----
    for state in (cb_state, sb_state):
        meta = presentation.get(state["id"], {})
        state["presentation"] = {
            "tagline": meta.get("tagline"),
            "category": meta.get("category"),
            "stage_label": meta.get("stage_label"),
            "workspace": meta.get("workspace"),
            "source": meta.get("source"),
        }

    # ---- 首页汇总（全部派生） ----
    pending_decisions = []
    for project_state, project_gates in ((cb_state, cb_gates), (sb_state, sb_gates)):
        for gate_id, gate in project_gates.items():
            if not gate.get("closed"):
                pending_decisions.append({
                    "project": project_state["id"],
                    "project_title": project_state["title"],
                    "gate": gate_id,
                    "title": gate["title"],
                    "why": gate["why"],
                    "options": gate["options"],
                    "impact": gate.get("impact", []),
                    "scope": gate.get("scope"),
                    "reversible": gate.get("reversible"),
                    "reason": gate.get("reason"),
                })

    agent_tasks = []
    frontier = active_frontier(cb_dag)
    if not frontier:
        # 没有 ready 时，失败待修复的任务仍是 Agent 可执行的下一步（不隐藏坏消息）
        frontier = [cb_dag["nodes"][tid] for tid in cb_dag["order"]
                    if cb_dag["nodes"][tid]["status"] == "failed" and cb_dag["nodes"][tid]["owner"] == "agent"]
    for node in frontier:
        agent_tasks.append({
            "project": "christmas-buddy",
            "id": node["id"],
            "lane": node["lane"],
            "title": node["title"],
            "owner": node["owner"],
            "environment": node["environment"],
            "acceptance": node["acceptance"],
            "check": node["acceptance_check"],
            "status": node["status"],
            "reasons": node["reasons"],
        })

    blockers = []
    for project_state in (cb_state, sb_state):
        for reason in ((project_state.get("release") or {}).get("manufacturing") or {}).get("reasons", []):
            blockers.append({"project": project_state["id"], "kind": "manufacturing",
                             "reason": reason, "evidence": "derived"})
        for issue in project_state.get("issues", []):
            blockers.append({"project": project_state["id"], "kind": "source",
                             "reason": issue, "evidence": "file"})
    for node in cb_dag["nodes"].values():
        if node["status"] in {"blocked", "stale", "failed"}:
            blockers.append({"project": "christmas-buddy", "kind": f"task-{node['status']}",
                             "reason": f"{node['id']} {node['title']}：" + "；".join(node["reasons"]),
                             "evidence": "dag"})

    # 下一个里程碑：优先取能推进真实交付的 ready 任务；否则报告门禁
    milestone = None
    for preferred in ("T-ELEC-1", "T-ELEC-2", "T-SW-1", "T-MEC-1"):
        node = cb_dag["nodes"].get(preferred)
        if node and node["status"] in {"ready", "failed"}:
            milestone = {"kind": "task", **node, "project": "christmas-buddy"}
            break
    if milestone is None:
        open_gates = [g for g in pending_decisions if g["scope"] == "design-candidate"]
        if open_gates:
            milestone = {"kind": "gate", "gate": open_gates[0]["gate"],
                         "title": open_gates[0]["title"], "project": open_gates[0]["project"],
                         "acceptance": "等待人工选择"}
        else:
            current = [n for n in cb_dag["nodes"].values() if n["status"] in {"blocked", "gated"}]
            milestone = {"kind": "blocked", "title": current[0]["title"] if current else "无",
                         "project": "christmas-buddy",
                         "acceptance": current[0]["reasons"][0] if current else ""}

    cb_art = cb_state["artifacts"]
    deliverables = [
        {
            "project": "christmas-buddy",
            "items": [
                {"label": "哈希绑定工件", "value": cb_art["bound"]["value"], "evidence": "TESTED"},
                {"label": "Lean 定理", "value": cb_state["proof"]["theorem_count"]["value"],
                 "evidence": "PROVEN"},
                {"label": "显式待产出", "value": cb_art["not_yet"]["value"], "evidence": "NOT_YET"},
            ],
        },
    ]
    sb_facts = sb_state.get("facts") or {}
    deliverables.append({
        "project": "space-buddy-r1",
        "items": [
            {"label": "四元组已完成段", "value": sb_state["release"]["tuple_complete"],
             "evidence": "ARTIFACT"},
            {"label": "CAD 证据状态", "value": sb_facts.get("cad_evidence_state"), "evidence": "TESTED"},
            {"label": "制造包缺件", "value": len(sb_facts.get("package_missing") or []),
             "evidence": "NOT_YET"},
        ],
    })

    return {
        "schema_version": 2,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generated_by": "workbench/build_data.py",
        "notice": "派生视图：请勿手工编辑；状态由 kernel 从工件/回执/决策推导。",
        "today": date.today().isoformat(),
        "title": catalog.get("title", "硬件工作台"),
        "objective": catalog.get("objective"),
        "environment": environment,
        "environment_ok": environment["probe"].get("ok"),
        "projects": [cb_state, sb_state],
        "dag": {"christmas-buddy": cb_dag},
        "verify": {"christmas-buddy": cb_verify},
        "lessons": lessons,
        "gates": {"christmas-buddy": cb_gates, "space-buddy-r1": sb_gates},
        "home": {
            "milestone": milestone,
            "pending_decisions": pending_decisions,
            "agent_tasks": agent_tasks,
            "blockers": blockers,
            "deliverables": deliverables,
        },
        "documents": catalog.get("documents", []),
        "resources": catalog.get("resources", []),
        "legacy": catalog.get("legacy", []),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-probe", action="store_true", help="skip live environment probe")
    parser.add_argument("--out", default=str(TARGET))
    args = parser.parse_args(argv[1:])
    payload = build(probe_env=not args.no_probe)
    target = Path(args.out)
    atomic_write_json(target, payload)
    print(f"Built {rel(ROOT, target)}")
    print(f"  projects={len(payload['projects'])} "
          f"decisions={len(payload['home']['pending_decisions'])} "
          f"ready={len(payload['home']['agent_tasks'])} "
          f"blockers={len(payload['home']['blockers'])}")
    print(f"  env_ok={payload['environment_ok']} "
          f"drift={[d['component'] for d in payload['environment']['probe'].get('drift', [])]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
