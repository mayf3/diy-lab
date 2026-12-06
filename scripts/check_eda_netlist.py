#!/usr/bin/env python3
"""真实 EDA 网表导出 + 与设计模型逐引脚比较（C 段验收工具）。

数据来源（必须）：
- 真实编辑器导出：`sch_ManufactureData.getNetlistFile()` → File.text()（.enet JSON），
  结构为 `components[*].pinInfoMap[*].net`；**不是** `sch_Netlist.getNetlist`，
  也**不是**模型 JSON 回灌（禁止 setNetlist 冒充）。

比较口径（不是导线数量）：
- 双方都归一化为 {net_name: {(designator, pin_number), ...}}；
- 逐 net 报告：模型有而导出缺（missing）、导出有而模型无（extra）、净名不同导致的差异；
- 同时报告器件位号集合差异。

用法：
  python3 scripts/check_eda_netlist.py                 # 默认工程 + 模型
  python3 scripts/check_eda_netlist.py --project <path> --model <json>
  python3 scripts/check_eda_netlist.py --export-only   # 只导出并落盘
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
MODEL = BASE / "eda/netlist.json"
EXPORT_DIR = BASE / "eda/exports"
CLI = str(Path.home() / '.local/bin/lceda-pro')


def register_project() -> Path:
    reg = json.loads((BASE / "eda/workspace-register.json").read_text(encoding="utf-8"))
    return Path(reg["project"]["path"]).expanduser()


INVOKE = r"""
let pages = [];
for (let i = 0; i < 30; i++) {
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (pages && pages.length) break;
  await new Promise(r => setTimeout(r, 300));
}
if (!pages || !pages.length) throw new Error("no schematic page");
await eda.dmt_EditorControl.openDocument(pages[0].uuid);
const f = await eda.sch_ManufactureData.getNetlistFile();
const text = await f.text();
return {fileName: f.name, size: f.size, text: text};
"""


def run_cli(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"CLI 输出不是 JSON: {proc.stdout[:200]}{proc.stderr[:200]}")
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:400])
    return payload["value"]


def export_netlist(project: Path) -> dict:
    opened = run_cli([CLI, "open", "--path", str(project), "--headless", "true"], 60)
    session = opened["sessionId"]
    try:
        value = run_cli([CLI, "invoke", "--session", session, "--code", INVOKE,
                         "--timeout", "120000"], 150)
    finally:
        try:
            subprocess.run([CLI, "session", "close", session, "--destroy"],
                           capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            pass
    text = value["text"]
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    target = EXPORT_DIR / value["fileName"]
    target.write_text(text, encoding="utf-8")
    return {"file": target, "bytes": len(text),
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "exported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "project": str(project)}


def eda_pin_nets(export_text: str) -> tuple[dict[tuple[str, str], str], set[str], dict]:
    data = json.loads(export_text)
    comps = data.get("components") or {}
    pin_net: dict[tuple[str, str], str] = {}
    designators = set()
    stats = {"components": 0, "pins": 0, "pins_with_net": 0}
    for comp in comps.values():
        props = comp.get("props") or {}
        des = props.get("Designator")
        if not des:
            continue
        stats["components"] += 1
        designators.add(des)
        for pin in (comp.get("pinInfoMap") or {}).values():
            number = pin.get("number") or pin.get("name")
            if not number:
                continue
            stats["pins"] += 1
            net = (pin.get("net") or "").strip()
            if net:
                stats["pins_with_net"] += 1
                pin_net[(des, str(number))] = net
    return pin_net, designators, stats


def model_pin_nets(model: dict) -> tuple[dict[tuple[str, str], str], set[str]]:
    pin_net: dict[tuple[str, str], str] = {}
    for net, members in (model.get("nets") or {}).items():
        for m in members:
            pin_net[(m["ref"], str(m["pin"]))] = net
    return pin_net, {m["ref"] for members in (model.get("nets") or {}).values() for m in members}


def compare(eda: dict, model: dict) -> dict:
    nets: dict[str, dict] = {}
    for key in set(eda) | set(model):
        a, b = eda.get(key), model.get(key)
        if a == b:
            continue
        net_name = a or b
        entry = nets.setdefault(net_name, {"eda": {}, "model": {}})
        entry["eda"][f"{key[0]}.{key[1]}"] = a
        entry["model"][f"{key[0]}.{key[1]}"] = b
    by_net: dict[str, dict] = {}
    for net_name, entry in nets.items():
        by_net[net_name] = {
            "in_model_not_eda": sorted(k for k, v in entry["model"].items() if v and not entry["eda"].get(k)),
            "in_eda_not_model": sorted(k for k, v in entry["eda"].items() if v and not entry["model"].get(k)),
            "both_different_net": sorted(k for k, v in entry["eda"].items()
                                        if v and entry["model"].get(k) and entry["model"].get(k) != v),
        }
    mismatched_pins = sum(len(v["in_model_not_eda"]) + len(v["in_eda_not_model"])
                          + len(v["both_different_net"]) for v in by_net.values())
    return {"by_net": by_net, "mismatched_pins": mismatched_pins,
            "mismatched_nets": len(by_net)}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, default=None)
    parser.add_argument("--model", type=Path, default=MODEL)
    parser.add_argument("--export-only", action="store_true")
    args = parser.parse_args(argv[1:])
    project = args.project or register_project()

    try:
        exported = export_netlist(project)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 网表导出失败: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    text = exported["file"].read_text(encoding="utf-8")
    eda_pins, eda_des, stats = eda_pin_nets(text)
    print(f"[PASS] 真实导出: {exported['file'].name} "
          f"({exported['bytes']}B, sha256={exported['sha256'][:12]}…) "
          f"{stats['components']} 器件 / {stats['pins_with_net']}/{stats['pins']} 引脚有网")
    if args.export_only:
        return 0

    model = json.loads(args.model.read_text(encoding="utf-8"))
    model_pins, model_des = model_pin_nets(model)
    diff = compare(eda_pins, model_pins)
    report = {
        "schema": "eda-netlist-compare/1.0",
        "generated_at": exported["exported_at"],
        "export": {"file": str(exported["file"].relative_to(ROOT)),
                   "sha256": exported["sha256"], "bytes": exported["bytes"]},
        "eda_stats": stats,
        "designators": {
            "in_model_not_eda": sorted(model_des - eda_des),
            "in_eda_not_model": sorted(eda_des - model_des),
        },
        "eda_pin_nets": len(eda_pins),
        "model_pin_nets": len(model_pins),
        "mismatched_pins": diff["mismatched_pins"],
        "mismatched_nets": diff["mismatched_nets"],
        "detail": diff["by_net"],
        "note": ("以真实编辑器导出的 pinInfoMap.net 为准；不以 net 数>0 作为完成判据。"
                 "差异明细见 detail：in_model_not_eda / in_eda_not_model / both_different_net。"),
    }
    target = EXPORT_DIR / "netlist-compare.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[{'PASS' if diff['mismatched_pins'] == 0 else 'FAIL'}] pin 级比较: "
          f"EDA {len(eda_pins)} vs 模型 {len(model_pins)}，差异 {diff['mismatched_pins']} 引脚 / "
          f"{diff['mismatched_nets']} 网；报告 {target.relative_to(ROOT)}")
    for net, entry in list(diff["by_net"].items())[:6]:
        if any(entry.values()):
            print(f"  {net}: 模型缺 {len(entry['in_model_not_eda'])}，"
                  f"EDA 多 {len(entry['in_eda_not_model'])}，净不同 {len(entry['both_different_net'])}")
    return 0 if diff["mismatched_pins"] == 0 and not report["designators"]["in_model_not_eda"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
