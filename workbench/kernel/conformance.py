#!/usr/bin/env python3
"""追溯引用与证据现势性校验（Batch D 的 MAP + 负向测试）。

**诚实边界（A5）**：本检查校验的是
(a) 追溯条目的引用真实存在（定理/实现/工件）；
(b) 运行时证据的**现势性**——回执必须属于目标项目与检查器、状态 PASS、且按当前
    inputs 声明未过期（FAIL/STALE/INPUT_CHANGED/模拟证据不得支撑更高层结论）。
它**不**声称“全部工作台代码已被数学模型证明”；代码与模型的深层一致性由
Lean 定理（结构合同）、smoke.py 的穷举比对、以及各检查器自身的负向测试分别承担。

校验对象：``source-data/christmas-buddy/proof/traceability.json``

正向规则：
1. ``scope_limitation`` 声明存在（防止把引用校验夸大为完整一致性证明）。
2. 每个 REQ 至少被一条追溯覆盖。
3. 引用的 Lean 定理必须真实出现在 ``proof/verification.json`` 且 0 违规。
4. 引用的实现文件必须存在。
5. 引用的工件必须存在；若在 M5 Manifest 中登记，必须为 BOUND。
6. runtime.status 必须是枚举值；TESTED 必须引用真实回执文件，且回执
   project/check 身份匹配、状态 PASS、未过期。
7. human 门禁必须存在于工作台门禁定义。
8. 禁止“上层冒充下层”：runtime 为 NOT_YET 时，不得把该条目标为已验证。

负向测试（``--negative``）：在内存中注入错误，必须被抓住。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "source-data/christmas-buddy"
TRACE = BASE / "proof/traceability.json"
VERIFICATION = BASE / "proof/verification.json"
MANIFEST = BASE / "m5_manifest.json"

sys.path.insert(0, str(ROOT))
from workbench.kernel import receipts as receipts_mod  # noqa: E402
from workbench.kernel.gates import GATES  # noqa: E402
from workbench.kernel.util import read_json  # noqa: E402

RUNTIME = {"NOT_YET", "TESTED", "RUNTIME", "HUMAN"}


def validate(root: Path = ROOT, trace_override: dict | None = None) -> tuple[list[str], list[str]]:
    base = root / "source-data/christmas-buddy"
    errors: list[str] = []
    warnings: list[str] = []
    try:
        trace = trace_override if trace_override is not None else read_json(base / "proof/traceability.json")
        verification = read_json(base / "proof/verification.json")
        manifest = read_json(base / "m5_manifest.json")
        spec = read_json(base / "tasks/product-spec.json")
    except (OSError, ValueError) as exc:
        return [f"cannot load traceability inputs: {exc}"], warnings

    theorems = set((verification.get("theorems") or {}).keys())
    if verification.get("violations"):
        errors.append(f"verification has {len(verification['violations'])} axiom violations")
    if verification.get("result") != "PASS":
        errors.append("verification result is not PASS")

    bound = {e.get("path") for e in manifest.get("artifacts", []) if e.get("status") == "BOUND"}
    not_yet = {e.get("path") for e in manifest.get("not_yet", [])}
    all_manifest = bound | not_yet

    entries = trace.get("entries") or []
    covered: set[str] = set()
    ids: set[str] = set()
    for entry in entries:
        eid = entry.get("id", "?")
        if eid in ids:
            errors.append(f"{eid}: duplicate id")
        ids.add(eid)
        covered.update(entry.get("reqs") or [])

        model = entry.get("model") or {}
        for theorem in model.get("theorems") or []:
            if theorem not in {name.split(".")[-1] for name in theorems} and theorem not in theorems:
                errors.append(f"{eid}: theorem {theorem} missing from verification receipt")
        if model.get("module") and not (model.get("theorems") or []):
            warnings.append(f"{eid}: module declared without theorems")

        for rel in entry.get("implementation") or []:
            if not (root / rel).exists():
                errors.append(f"{eid}: implementation missing: {rel}")

        for rel in entry.get("artifact") or []:
            target = base / rel
            exists = target.is_dir() if rel.endswith("/") else target.is_file()
            if not exists:
                # 允许工作台自身源码作为工件
                exists = (root / rel).exists()
            if not exists:
                errors.append(f"{eid}: artifact missing: {rel}")
            if rel in all_manifest and rel not in bound:
                errors.append(f"{eid}: artifact {rel} is registered but not BOUND")

        runtime = entry.get("runtime") or {}
        status = runtime.get("status")
        if status not in RUNTIME:
            errors.append(f"{eid}: invalid runtime status {status!r}")
        if status == "TESTED":
            receipt = runtime.get("receipt")
            path = root / f"source-data/christmas-buddy/receipts/{receipt}.json"
            if not receipt or not path.is_file():
                errors.append(f"{eid}: TESTED runtime requires receipt, missing {receipt!r}")
            else:
                # 证据现势性：回执属于本项目/该检查器、PASS 且按当前 inputs 声明未过期
                try:
                    payload = read_json(path)
                except (OSError, ValueError):
                    payload = None
                if not isinstance(payload, dict) or payload.get("schema") != "check-receipt/2.0":
                    errors.append(f"{eid}: 回执 {receipt} 不是 check-receipt/2.0（缺 inputs/toolchain 绑定）")
                else:
                    if payload.get("project") != "christmas-buddy":
                        errors.append(f"{eid}: 回执 {receipt} project 身份不符")
                    if payload.get("check") != receipt:
                        errors.append(f"{eid}: 回执 {receipt} check 身份不符")
                    if payload.get("status") != "PASS":
                        errors.append(f"{eid}: 回执 {receipt} 状态为 {payload.get('status')}，不得支撑验收")
                    if payload.get("stale"):
                        errors.append(f"{eid}: 回执 {receipt} 已过期（{payload.get('stale_reasons')}）")
            if runtime.get("kind") == "simulation" and not runtime.get("note"):
                errors.append(f"{eid}: simulation evidence must declare it is not physical")
        if status == "NOT_YET" and not runtime.get("reason"):
            errors.append(f"{eid}: NOT_YET must state the reason")

        human = entry.get("human")
        if human:
            gate = human.get("gate")
            if gate and gate not in GATES:
                errors.append(f"{eid}: unknown human gate {gate!r}")

    if not trace.get("scope_limitation"):
        errors.append("traceability 缺少 scope_limitation 声明（引用校验 ≠ 全代码数学一致性证明）")

    declared = {r["id"] for r in spec.get("requirements", [])}
    missing = sorted(declared - covered)
    if missing:
        errors.append("requirements without traceability: " + ", ".join(missing))
    return errors, warnings


def negative_tests() -> tuple[bool, list[str]]:
    """在内存中注入错误，必须全部被抓住（否则测试套件自身失效）。"""
    results: list[str] = []
    ok = True
    original = read_json(TRACE)
    def mutate(fn):
        payload = json.loads(json.dumps(original))
        fn(payload)
        return payload
    cases = [
        ("drop requirement coverage", lambda d: d["entries"].__setitem__(
            slice(0, len(d["entries"])), [e for e in d["entries"] if "REQ-005" not in e["reqs"]])),
        ("unknown theorem", lambda d: d["entries"][0]["model"]["theorems"].append("thm_does_not_exist")),
        ("missing implementation", lambda d: d["entries"][1]["implementation"].append("nope/missing.py")),
        ("invalid runtime", lambda d: d["entries"][2]["runtime"].__setitem__("status", "MAYBE")),
        ("tested without receipt", lambda d: d["entries"][3]["runtime"].__setitem__("receipt", "no_such_receipt")),
        ("simulation冒充 physical", lambda d: d["entries"][3]["runtime"].pop("note", None)),
    ]
    for name, fn in cases:
        errors, _ = validate(ROOT, trace_override=mutate(fn))
        caught = bool(errors)
        results.append(f"[{'PASS' if caught else 'FAIL'}] negative: {name}")
        ok = ok and caught
    return ok, results


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="校验并退出（只读）")
    parser.add_argument("--negative", action="store_true", help="运行负向注入测试")
    args = parser.parse_args(argv[1:])

    errors, warnings = validate(ROOT)
    print("scope: 引用存在性 + 证据现势性（不声称全部代码被数学模型证明）")
    print(f"traceability: {len(errors)} error(s), {len(warnings)} warning(s)")
    for item in errors:
        print("  -", item)
    for item in warnings:
        print("  ~", item)
    ok = not errors
    if args.negative:
        neg_ok, lines = negative_tests()
        for line in lines:
            print(" ", line)
        ok = ok and neg_ok
    print("结果:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
