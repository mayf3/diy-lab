"""保留项目和检查的证据来源、时效及原始结果。"""
from __future__ import annotations

from . import verify
from .sources import Fact, ProjectSources

ALLOWED_STATUS = {"done", "in_progress", "ready", "blocked", "gated", "failed", "unknown", "stale"}


def derived(value, fact: Fact | None, *, stale: bool | None = False, status: str | None = None,
            detail: str | None = None, evidence: str | None = None) -> dict:
    payload = {
        "value": value,
        "source": fact.source if fact else None,
        "source_sha256": fact.sha256 if fact else None,
        "as_of": fact.as_of if fact else None,
        "evidence": evidence or (fact.evidence if fact else "NOT_YET"),
        "stale": stale if isinstance(stale, bool) else None,
        "detail": detail,
    }
    if status:
        if status not in ALLOWED_STATUS:
            raise ValueError(f"invalid status: {status}")
        payload["status"] = status
    return payload


def _lean_currency(receipt_map: dict) -> tuple[bool, str | None]:
    """仅判断 Lean 检查的输入时效。展示证明时还需单独核对报告归属。"""
    receipt = receipt_map.get("lean_proof")
    if receipt is None:
        return False, "尚无 lean_proof 回执"
    if receipt.get("status") != "PASS":
        return False, f"lean_proof 回执状态 {receipt.get('status')}"
    if receipt.get("stale"):
        return False, "lean_proof 回执已过期: " + "; ".join(receipt.get("stale_reasons") or [])
    if receipt.get("stale") is not False:
        return False, "lean_proof 回执时效未知"
    return True, None


def derive_evidence(src: ProjectSources, receipt_map: dict) -> dict:
    verification = src.get("verification") or {}
    lean_current, lean_reason = _lean_currency(receipt_map)
    lean_theorems = verification.get("theorems") or {}

    receipt_values = {}
    for name, item in receipt_map.items():
        stale_reasons = item.get("stale_reasons") or []
        detail = "；".join(stale_reasons) if stale_reasons else (
            f"{(item.get('counts') or {}).get('total', '')} 用例; {item.get('duration_s')}s"
            if item.get("counts") else f"{item.get('duration_s')}s")
        receipt_values[name] = derived(item.get("status"),
                                       Fact(True, f"{src.base}/receipts/{name}.json",
                                            item.get("started_at"), "TESTED"),
                                       stale=item.get("stale"), detail=detail)
        if name == "lean_proof":
            receipt_values[name]["report_sha256"] = item.get("report_sha256")

    project = {
        "id": src.project_id,
        "title": src.title,
        "sources": {"verification": src.fact("verification", None, evidence="PROVEN").as_dict()},
        "checks": {"receipts": receipt_values},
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
            "currency_basis": "lean_proof 回执核对输入时效和报告字节",
        },
    }
    verify.check_report_summary(project)
    return project
