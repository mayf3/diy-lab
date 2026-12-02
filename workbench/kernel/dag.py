"""任务 DAG：状态从检查回执与工件推导，未满足依赖的任务不得宣称完成。

状态取值：
- ``done``        验收判据（回执 PASS 且未过期，或工件齐备）成立
- ``failed``      验收检查真实失败
- ``stale``       回执存在但源码树已变化（旧证据不得继续当当前证据）
- ``gated``       人工门禁未关闭
- ``ready``       依赖已完成，可立即执行
- ``in_progress`` 已有部分工件/依赖部分完成
- ``blocked``     依赖未完成
"""
from __future__ import annotations

from pathlib import Path


def _available_checks(project: str) -> set[str]:
    from .checks import CHECKS

    return set(CHECKS.get(project, {}))


def _artifact_state(root: Path, project: str, rel: str) -> str:
    base = root / "source-data/christmas-buddy" if project == "christmas-buddy" else root
    target = base / rel
    if rel.endswith("/"):
        return "present" if target.is_dir() and any(target.iterdir()) else "missing"
    if not target.is_file():
        return "missing"
    if rel.endswith(".csv") and target.stat().st_size < 200:
        return "empty"
    return "present"


def evaluate(book: dict, root: Path, project: str, receipts: dict, gates: dict) -> dict:
    tasks = book.get("tasks", [])
    nodes: dict[str, dict] = {}
    for task in tasks:
        tid = task["id"]
        reasons: list[str] = []
        status = "unknown"
        evidence: list[str] = []

        gate_id = task.get("gate")
        if gate_id:
            gate = gates.get(gate_id) or {}
            if gate.get("closed"):
                evidence.append(f"HUMAN:{gate.get('receipt_id', gate_id)}")
            else:
                status = "gated"
                reasons.append(gate.get("reason") or f"门禁 {gate_id} 未关闭")

        if status == "unknown":
            check = task.get("acceptance_check")
            artifacts = task.get("acceptance_artifacts") or []
            artifact_states = {a: _artifact_state(root, project, a) for a in artifacts}
            if check:
                receipt = receipts.get(check)
                available = check in _available_checks(project)
                if receipt is None:
                    status = "ready"
                    reasons.append(f"未运行验收检查 {check}"
                                   + ("" if available else "（该检查器尚未实现：先建立证据通道）"))
                elif receipt.get("stale"):
                    status = "stale"
                    reasons.append(f"{check} 回执已过期（源码树变化）")
                elif receipt.get("status") == "PASS":
                    status = "done"
                    evidence.append(f"TESTED:{check}@{receipt.get('started_at')}")
                else:
                    status = "failed"
                    reasons.append(f"{check} 回执为 {receipt.get('status')}")
            elif artifacts:
                present = [a for a, s in artifact_states.items() if s == "present"]
                if len(present) == len(artifacts):
                    status = "done"
                    evidence.extend(f"ARTIFACT:{a}" for a in present)
                elif present:
                    status = "in_progress"
                    reasons.append("部分工件存在：" + ", ".join(present))
                else:
                    status = "ready"
                    reasons.append("尚未产出验收工件")
            else:
                status = "ready"
                reasons.append("无可机器判据")

        # 依赖传播：未完成依赖使 downstream 不得完成
        if status in {"done", "ready", "in_progress"}:
            unmet = []
            for dep in task.get("depends_on", []):
                dep_node = nodes.get(dep)
                if dep_node is None or dep_node["status"] != "done":
                    unmet.append(dep)
            if unmet:
                if status == "done":
                    # 工件已齐但依赖未完成：不能宣称完成（不变量）
                    status = "blocked"
                    reasons.append("验收工件存在但依赖未完成：" + ", ".join(unmet))
                elif status == "ready":
                    status = "blocked"
                    reasons.append("等待依赖：" + ", ".join(unmet))
                else:
                    reasons.append("仍在等待依赖：" + ", ".join(unmet))

        nodes[tid] = {
            "id": tid,
            "lane": task.get("lane"),
            "title": task.get("title"),
            "owner": task.get("owner"),
            "environment": task.get("environment"),
            "depends_on": task.get("depends_on", []),
            "invalidates_downstream": task.get("invalidates_downstream", []),
            "acceptance": task.get("acceptance"),
            "acceptance_check": task.get("acceptance_check"),
            "authorization": task.get("authorization"),
            "status": status,
            "reasons": reasons,
            "evidence": evidence,
            "risk": task.get("risk"),
        }

    lanes: dict[str, list[str]] = {}
    for node in nodes.values():
        lanes.setdefault(node["lane"], []).append(node["id"])
    done = [n["id"] for n in nodes.values() if n["status"] == "done"]
    ready = [n["id"] for n in nodes.values() if n["status"] == "ready"]
    blocked = [n["id"] for n in nodes.values() if n["status"] in {"blocked", "gated", "stale", "failed"}]
    return {
        "nodes": nodes,
        "order": [t["id"] for t in tasks],
        "lanes": lanes,
        "summary": {
            "total": len(nodes),
            "done": len(done),
            "ready": len(ready),
            "blocked": len(blocked),
            "done_ids": done,
            "ready_ids": ready,
            "blocked_ids": blocked,
        },
    }


def active_frontier(dag: dict) -> list[dict]:
    """当前可并行的前沿：ready 任务（可直接交给 Agent）。"""
    return [dag["nodes"][tid] for tid in dag["summary"]["ready_ids"]]
