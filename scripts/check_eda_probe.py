#!/usr/bin/env python3
"""最小 EDA 连接实验验收（B 段）。

对独立探测工程 CB-Connectivity-Probe：
1. 打开工程、激活图页；
2. 用 `sch_ManufactureData.getNetlistFile()` + `.text()` 取**真实导出网表**；
3. 按 `components[*].pinInfoMap[*].net` 提取逐引脚网络；
4. 与登记文件里的 expected_connectivity 比较（`$WIRE` 为自动网通配：两引脚须同一非空网名且不是 GND/3V3_MCU）；
5. 落盘导出文件与结果；解析 .esch2 页面级结构作为机制证据。

退出码：0 = 完全一致；1 = 不一致；2 = 导出/工程不可用。
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
OUT = BASE / "eda/probe"
CLI = str(Path.home() / '.local/bin/lceda-pro')

INVOKE = r"""
let pages = [];
for (let i = 0; i < 30; i++) {
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (pages && pages.length) break;
  await new Promise(r => setTimeout(r, 300));
}
if (!pages || !pages.length) throw new Error("no schematic page");
await eda.dmt_EditorControl.openDocument(pages[0].uuid);
const comps = await eda.sch_PrimitiveComponent.getAll();
const f = await eda.sch_ManufactureData.getNetlistFile();
const text = await f.text();
return {fileName: f.name, size: f.size, text: text,
        designators: comps.map(c => c.designator).filter(Boolean)};
"""


def register() -> dict:
    return json.loads((BASE / "eda/workspace-register.json").read_text(encoding="utf-8"))["connectivity_probe"]


def run_cli(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"CLI 非 JSON 输出: {proc.stdout[:200]}")
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:300])
    return payload["value"]


def export(project: Path) -> dict:
    opened = run_cli([CLI, "open", "--path", str(project), "--headless", "true"], 60)
    session = opened["sessionId"]
    try:
        return run_cli([CLI, "invoke", "--session", session, "--code", INVOKE,
                        "--timeout", "120000"], 150)
    finally:
        try:
            subprocess.run([CLI, "session", "close", session, "--destroy"],
                           capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            pass


def pin_nets(text: str) -> dict[str, dict[str, str]]:
    data = json.loads(text)
    result = {}
    for comp in (data.get("components") or {}).values():
        des = (comp.get("props") or {}).get("Designator")
        if not des:
            continue
        result[des] = {str((p.get("number") or p.get("name"))): (p.get("net") or "")
                       for p in (comp.get("pinInfoMap") or {}).values()
                       if (p.get("number") or p.get("name"))}
    return result


def compare(pins: dict, expected: dict) -> list[str]:
    errors = []
    wire_nets = {net for pin, net in expected.items() if net == "$WIRE"}
    actual_wire_pins = [pin for pin in expected if expected[pin] == "$WIRE"]
    actual_wires = {pins.get(pin.rsplit(".", 1)[0], {}).get(pin.rsplit(".", 1)[1]) for pin in actual_wire_pins}
    if len(actual_wires) != 1 or None in actual_wires or any(
            not v or v in {"GND", "3V3_MCU"} for v in actual_wires):
        errors.append(f"$WIRE 组未共享同一自动网: {sorted(actual_wires)}")
    for pin, want in expected.items():
        des, num = pin.split(".", 1)
        got = pins.get(des, {}).get(num)
        if want == "$WIRE":
            continue
        if got != want:
            errors.append(f"{pin}: 期望 {want!r} 实际 {got!r}")
    for des in {p.split('.')[0] for p in expected}:
        if des not in pins:
            errors.append(f"缺少器件 {des}")
    return errors


def page_structure(project: Path) -> dict:
    """解析 .esch2 的页面级结构（区分符号内部文档与图页文档）。"""
    docs = []
    current = None
    for line in (project.parent / "sch/Schematic1/P1.esch2").open(encoding="utf-8", errors="replace"):
        line = line.rstrip("\n").rstrip("|")
        if not line:
            continue
        try:
            head, body = line.split("||", 1)
            meta, body = json.loads(head), json.loads(body)
        except Exception:  # noqa: BLE001
            continue
        if meta.get("type") == "DOCHEAD":
            current = {"docType": body.get("docType"), "records": []}
            docs.append(current)
        elif current is not None:
            current["records"].append((meta.get("type"), body))
    page = next((d for d in docs if d.get("docType") == "SCH_PAGE"), None)
    if not page:
        return {"error": "SCH_PAGE not found", "docs": len(docs)}
    wires = [b for t, b in page["records"] if t == "LINE"]
    nets = [b.get("value") for t, b in page["records"]
            if t == "ATTR" and b.get("key") == "NET" and b.get("value")]
    return {
        "documents": len(docs),
        "page_wires": len(wires),
        "page_wire_endpoints": [{"from": [w.get("startX"), w.get("startY")],
                                 "to": [w.get("endX"), w.get("endY")]} for w in wires][:20],
        "page_net_labels": nets[:20],
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-evidence", action="store_true", default=True)
    args = parser.parse_args(argv[1:])
    cfg = register()
    project = Path(cfg["path"]).expanduser()
    if not project.exists():
        print(f"[FAIL] 探测工程不存在: {project}", file=sys.stderr)
        return 2
    try:
        value = export(project)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] 导出失败: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    OUT.mkdir(parents=True, exist_ok=True)
    export_file = OUT / f"probe-{value['fileName']}"
    export_file.write_text(value["text"], encoding="utf-8")
    pins = pin_nets(value["text"])
    errors = compare(pins, cfg["expected_connectivity"])
    structure = page_structure(project)
    result = {
        "schema": "eda-connectivity-probe/1.0",
        "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": str(project),
        "export": {"file": str(export_file.relative_to(ROOT)),
                   "sha256": hashlib.sha256(value["text"].encode()).hexdigest(),
                   "name": value["fileName"], "bytes": len(value["text"])},
        "designators": sorted(value["designators"]),
        "pin_nets": pins,
        "expected": cfg["expected_connectivity"],
        "errors": errors,
        "result": "PASS" if not errors else "FAIL",
        "page_structure": structure,
        "mechanism": {
            "wire": "页面级导线端点落在两个真实引脚连接点 → 共享自动网（$1N1）",
            "net_flag": "网络符号必须锚定在导线端点（直接锚在引脚上不生效）",
            "export": "sch_ManufactureData.getNetlistFile() + .text()；sch_Netlist.getNetlist 读的是未编译文档（恒为空）",
        },
    }
    (OUT / "connectivity-result.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[{'PASS' if not errors else 'FAIL'}] 连接实验: 器件 {result['designators']} / "
          f"引脚 {pins} / 导出 {value['fileName']} ({len(value['text'])}B)")
    for e in errors:
        print("  -", e)
    print(f"  页面结构: 文档 {structure.get('documents')}，页面级导线 {structure.get('page_wires')}，"
          f"网络名 {structure.get('page_net_labels')}")
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
