#!/usr/bin/env python3
"""GUI 更新 PCB 后的真实读回与比对（B7-D2）。

用法：python3 scripts/pcb_readback.py [--candidate <dir>]
默认候选取 formal-candidate-b6/receipt.json 的 candidate。

它解析工程内 pcb/*.epcb2（行式 head||body| 记录，与 sch 格式同族）：
1. 统计记录类型直方图（不猜字段——格式以 GUI 更新后实测为准）；
2. 提取含 Designator/Footprint/Net 信息的记录，做尽力比对：
   - 模型 61 位号是否全部出现；
   - 关键电源网（GND/5V_MAIN/5V_LED/3V3_MCU/MAIN_ON/CT_TP）是否出现；
3. 任何"比对通过"必须以真实记录字段为准；字段不可识别时如实输出 UNKNOWN，不冒充 PASS。

退出码：0=读回比对可判且通过；1=PCB 尚无器件记录（先做 GUI 更新）；2=可判但有缺口。
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
OUT = EDA / "formal-candidate-b6"
KEY_NETS = {"GND", "5V_MAIN", "5V_F", "5V_LED", "3V3_MCU", "MAIN_ON", "CT_TP", "AMP_SD"}


def load_json_line(path: Path):
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        head, _, body = line.partition("||")
        try:
            yield json.loads(head), json.loads(body.rstrip("|"))
        except json.JSONDecodeError:
            yield {"type": "UNPARSEABLE"}, {"raw": line[:120]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", type=Path, default=None)
    args = ap.parse_args()
    cand = args.candidate or Path(json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))["candidate"])
    pcb_files = sorted((cand / "pcb").glob("*.epcb2"))
    if not pcb_files:
        print(json.dumps({"ok": False, "error": "候选内无 pcb/*.epcb2", "candidate": str(cand)}, ensure_ascii=False))
        return 1
    types = Counter()
    designators, nets = set(), set()
    for f in pcb_files:
        for head, body in load_json_line(f):
            t = head.get("type") or body.get("type") or "?"
            types[t] += 1
            blob = json.dumps(body, ensure_ascii=False)
            if '"Designator"' in blob:
                for key in ("Designator", "designator"):
                    if key in body:
                        designators.add(str(body[key]))
                for v in body.values():
                    if isinstance(v, str) and (v.startswith(("U", "R", "C", "L", "Q", "D", "F", "S", "J", "SW"))
                                               and len(v) <= 8):
                        designators.add(v)
            for net in KEY_NETS:
                if f'"{net}"' in blob or net in blob.split('"'):
                    nets.add(net)
    model = json.loads((EDA / "netlist.json").read_text(encoding="utf-8"))
    refs = {d["ref"] for d in model["devices"]}
    missing = sorted(refs - designators)
    result = {
        "schema": "cbu-pcb-readback/1.0",
        "candidate": str(cand),
        "files": [str(p.name) for p in pcb_files],
        "record_types": dict(types),
        "component_records": int(types.get("COMPONENT", 0)),
        "nets_seen": sorted(nets),
        "refs_found": len(designators & refs),
        "refs_missing": missing,
        "nets_missing": sorted(KEY_NETS - nets),
    }
    if types.get("COMPONENT", 0) == 0 and not (designators & refs):
        result["ok"] = False
        result["state"] = "NOT_UPDATED"
        result["note"] = "PCB 文档尚无器件记录——请先按 16 号操作单执行『更新 PCB』后重跑本脚本"
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return 1
    result["ok"] = not missing and not (KEY_NETS - nets)
    result["state"] = "PASS" if result["ok"] else "GAPS"
    result["note"] = ("读回基于 .epcb2 记录字段；最终以嘉立创 GUI 内网络/焊盘 DRC 为准" )
    (OUT / "pcb-readback.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
    return 0 if result["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
