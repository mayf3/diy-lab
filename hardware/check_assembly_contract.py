#!/usr/bin/env python3
"""装配契约校验器：状态机门禁 + 零件身份/步骤完备/占位门禁/免焊约束/授权。

用法：python3 hardware/check_assembly_contract.py [--json]
退出码：0=通过（当前可处于的状态已尽可能推进），2=失败。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "hardware/assembly-contract.json"
PROJECT = ROOT / "hardware/space-buddy-r1/project.json"
ASM = ROOT / "source-data/agent-button-deck/pcba-v1/assembly"
OUT = ASM / "renders/assembly-g4"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    contract = json.loads(CONTRACT.read_text(encoding="utf-8"))
    project = json.loads(PROJECT.read_text(encoding="utf-8"))
    draft = json.loads((OUT / "assembly-draft.json").read_text(encoding="utf-8"))
    checks = json.loads((OUT / "checks.json").read_text(encoding="utf-8"))
    steps = json.loads((OUT / "steps.json").read_text(encoding="utf-8"))
    receipt = json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))
    dims = json.loads((ASM / "assembly-dims.json").read_text(encoding="utf-8"))

    failures, facts = [], {}

    def expect(cond: bool, label: str, detail: str = ""):
        if not cond:
            failures.append(f"{label}{('：' + detail) if detail else ''}")

    # 1) 零件身份与回执新鲜度
    manifest = contract["manifest"]["parts"]
    expect(all((OUT / f"{p}.step").is_file() for p in manifest),
           "manifest 零件 STEP 齐全",
           str([p for p in manifest if not (OUT / f"{p}.step").is_file()]))
    fresh = True
    for p in manifest:
        if receipt["outputs"].get(f"step_sha256::{p}") != sha(OUT / f"{p}.step"):
            fresh = False
    for key, rel in (("model_script_sha256", ASM / "g4-assembly-r4.py"),
                     ("checker_sha256", ASM / "check_assembly.py"),
                     ("dims_sha256", ASM / "assembly-dims.json")):
        if receipt["inputs"].get(key) != sha(rel):
            fresh = False
    expect(fresh, "装配回执新鲜（脚本/注册表/STEP 哈希一致）")
    facts["receipt_fresh"] = fresh

    # 2) 步骤 DAG 与覆盖
    ids = [s["id"] for s in steps["steps"]]
    expect(len(ids) == len(set(ids)), "步骤 id 唯一")
    order = {sid: i for i, sid in enumerate(ids)}
    dag_ok = True
    for s in steps["steps"]:
        for pre in s.get("pre", []):
            if pre not in order or order[pre] >= order[s["id"]]:
                dag_ok = False
    expect(dag_ok, "步骤 DAG 先序一致")
    covered = set()
    for s in steps["steps"]:
        covered |= set(s.get("present", []))
    missing = [p for p in manifest if p not in covered]
    expect(not missing, "无遗漏零件（manifest ⊆ ∪present）", str(missing))

    # 3) 免焊约束：步骤不得含专业工序；用户操作仅限契约允许
    forbidden_words = ("焊接", "热熔", "胶接", "焊锡", "点焊")
    bad_steps = [s["id"] for s in steps["steps"]
                 if any(w in json.dumps(s, ensure_ascii=False) for w in forbidden_words)]
    expect(not bad_steps, "步骤中无专业工序（焊接/热熔/胶接）", str(bad_steps))
    allowed_ops = contract["user_solder_free"]["allowed_user_ops"]
    user_ops = ["插入 DevKitC", "放入底座", "拧 M3×20 ×4", "压键帽 ×4", "合上壳", "插 USB"]
    expect(set(user_ops) == set(allowed_ops), "用户操作清单与契约一致")
    facts["user_ops"] = user_ops

    # 4) 占位门禁：关键尺寸的 confidence / measure
    blocking = []
    for path in contract["critical_dims_required_confirmed"]:
        cur = dims["parts"]
        try:
            for k in path.split("."):
                cur = cur[k]
        except KeyError:
            blocking.append(path + "（注册表缺项）")
            continue
        conf = cur.get("confidence", "")
        meas = cur.get("measure", "")
        if conf in ("placeholder", "assumed") or meas in ("awaiting", "pending-factory"):
            blocking.append(f"{path}:{conf}/{meas}")
    facts["manufacturing_blockers"] = blocking
    expect(bool(blocking), "占位门禁生效（制造评审前必须消除占位/待实测项）")
    # 注意：断言为 True 表示门禁存在——这是期望状态（当前不可进入制造评审）

    # 5) 授权：项目未授权下单/未冻结
    auth = contract["authorization"]
    guard = project["domains"]["manufacturing"]
    expect(auth["order_authorized"] == guard.get("order_authorized") is False,
           "契约与项目授权状态一致（均未授权）")
    expect(project["version_contract"]["revisions"]["pcb"] is None, "PCB 版本未冻结")
    gerber = [p for p in ROOT.rglob("*") if p.suffix.lower() in
              (".gbr", ".gtl", ".gbl", ".gts", ".gbs", ".gko", ".gml", ".drl")]
    expect(not gerber, "仓库内无 Gerber/钻孔文件", str(gerber[:3]))

    # 6) 状态推导（只升到证据允许的最高态）
    state = "draft"
    if checks.get("ok") and fresh:
        state = "geom-validated"
    if state == "geom-validated" and not blocking:
        state = "manufacturing-candidate"
    facts["contract_state"] = state
    expect(state in [s["id"] for s in contract["states"]], "状态为契约已知值")

    out = {"ok": not failures, "failed": failures, "facts": facts,
           "note": "机器契约：身份/顺序/完备/门禁/授权；物理验证见 checks.json 与实物试验"}
    print(json.dumps(out, ensure_ascii=False, indent=1))
    sys.exit(0 if not failures else 2)


if __name__ == "__main__":
    main()
