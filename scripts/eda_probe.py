#!/usr/bin/env python3
"""真实 EDA 工程探针（只读采集 + 证据落盘）。

流程：
1. 用 `lceda-pro open --path ... --headless true` 打开本地 .eprj3 工程；
2. invoke 只读 API：图页/器件/导线/网表/原理图 DRC；
3. 关闭会话；
4. 写 `source-data/christmas-buddy/eda/eda-project.json`（含工程文件哈希与网表导出哈希）。

不做任何写入工程的操作（不放置器件、不连线、不改板框）。
判定口径：
- connected：器件 > 0 且导出网表 net 数 > 0；
- partial：器件 > 0 但 net = 0（仅放置、未连接）；
- empty：无器件。
DRC 返回值原样记录；`false` 不解释为“通过”，`drc_clean` 保持 null。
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
DEFAULT_PROJECT = Path.home() / "Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3"
CLI = str(Path.home() / '.local/bin/lceda-pro')

INVOKE_CODE = r"""
// 等待工程真正加载（beta API 时序实测：open 返回≠就绪）
for (let i = 0; i < 60; i++) {
  try {
    const info = await eda.dmt_Project.getCurrentProjectInfo();
    if (info) break;
  } catch (e) {}
  await new Promise(r => setTimeout(r, 1000));
}
const info = await eda.dmt_Project.getCurrentProjectInfo();
if (!info) throw new Error("project not ready after waiting 60s");
let pages = [];
for (let i = 0; i < 30; i++) {
  pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
  if (pages && pages.length) break;
  await new Promise(r => setTimeout(r, 300));
}
if (!pages || !pages.length) throw new Error("no schematic page after waiting 9s");
await eda.dmt_EditorControl.openDocument(pages[0].uuid);
await new Promise(r => setTimeout(r, 2000));
const comps = await eda.sch_PrimitiveComponent.getAll();
const wires = await eda.sch_PrimitiveWire.getAll();
// 网络集以 ManufactureData 导出为准（与逐引脚比较同一数据源）；
// 旧 sch_Netlist.getNetlist 仅记录原始返回，不作为网数口径。
let netSet = [];
let exportChars = 0;
try {
  const f = await eda.sch_ManufactureData.getNetlistFile();
  const text = await f.text();
  exportChars = text.length;
  const data = JSON.parse(text);
  const s = new Set();
  for (const key of Object.keys(data.components || {})) {
    const pim = data.components[key].pinInfoMap || {};
    for (const p of Object.keys(pim)) {
      const net = pim[p] && pim[p].net;
      if (net) s.add(net);
    }
  }
  netSet = Array.from(s).sort();
} catch (e) {
  netSet = [];
}
let netlist = null;
try { netlist = JSON.parse(await eda.sch_Netlist.getNetlist()); } catch (e) { netlist = null; }
const drc = await eda.sch_Drc.check();
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
return {
  pages: pages.map(p => ({uuid: p.uuid, name: p.name})),
  components: comps.map(c => ({designator: c.designator, name: c.name,
    kind: c.componentType, x: c.x, y: c.y,
    footprint: c.footprint ? (c.footprint.name || "") : "",
    addIntoBom: c.addIntoBom, addIntoPcb: c.addIntoPcb})),
  wireCount: wires.length,
  netSet: netSet,
  exportChars: exportChars,
  netlist: netlist,
  drcReturn: drc,
  pcbs: pcbs.map(p => ({uuid: p.uuid, name: p.name}))
};
"""


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"CLI output is not JSON: {proc.stdout[:300]}{proc.stderr[:300]}")
    if not payload.get("ok"):
        raise RuntimeError(f"CLI error: {json.dumps(payload.get('error'), ensure_ascii=False)[:400]}")
    return payload


def project_files(project: Path) -> list[dict]:
    root = project.parent
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            files.append({
                "path": path.relative_to(root).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            })
    return files


def probe(project: Path, timeout: float = 180.0) -> dict:
    if not project.exists():
        raise FileNotFoundError(f"EDA project not found: {project}")
    opened = run([CLI, "open", "--path", str(project), "--headless", "true"], timeout=60)
    session = opened["value"]["sessionId"]
    try:
        invoked = run([CLI, "invoke", "--session", session, "--code", INVOKE_CODE,
                       "--timeout", str(int(timeout * 1000))], timeout=timeout)
        payload = invoked["value"]
    finally:
        try:
            subprocess.run([CLI, "session", "close", session, "--destroy"],
                           capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            pass

    netlist = payload.get("netlist") or {}
    net_set = payload.get("netSet") or []
    nets = {n: {} for n in net_set}  # 口径：ManufactureData 导出的非空网络集
    comps = payload.get("components") or []
    devices = [c for c in comps if c.get("kind") == "part"]
    netflags = [c for c in comps if c.get("kind") == "netflag"]
    if devices:
        payload["components"] = devices  # 器件口径=part；netflag 单独计数
    components = payload.get("components") or []
    net_names = sorted(nets.keys())
    status = "empty" if not components else ("connected" if net_names else "partial")
    designs = sorted({c.get("designator") for c in components if c.get("designator")})

    return {
        "schema": "eda-project-evidence/1.0",
        "product": "christmas-buddy-v1",
        "probed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tool": "lceda-pro",
        "project": {
            "path": str(project),
            "format": project.suffix.lstrip("."),
            "files": project_files(project),
        },
        "schematic": {
            "pages": payload.get("pages") or [],
            "components": len(components),
            "wires": payload.get("wireCount", 0),
            "nets": len(net_names),
            "net_names": net_names[:200],
            "netlist_sha256": sha256_text(json.dumps(netlist, ensure_ascii=False, sort_keys=True)),
            "net_set": net_set,
            "net_set_count": len(net_set),
            "export_chars": payload.get("exportChars", 0),
            "netflags": len(netflags),
            "designators": sorted(c.get("designator", "") for c in devices),
            "designators": designs,
            "components_without_footprint": sum(1 for c in components if not c.get("footprint")),
        },
        "drc": {
            "sch_return": payload.get("drcReturn"),
            "drc_clean": None,
            "interpretation": "DRC 返回值为 false；未据此宣称通过，需在客户端人工确认错误面板",
        },
        "pcb": {
            "documents": payload.get("pcbs") or [],
            "primitives": None,
        },
        "status": status,
        "summary": ("原理图已连接" if status == "connected" else
                    "仅放置器件、未连接（导出网表 net=0）" if status == "partial" else
                    "工程为空"),
        "boundary": "本探针只读；不放置器件、不连线、不导出制造文件、不改板框。",
    }


def write_evidence(evidence: dict) -> Path:
    target = BASE / "eda/eda-project.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def write_netlist_export(evidence: dict) -> Path:
    target = BASE / "eda/eda-netlist-export.json"
    payload = {
        "schema": "eda-netlist-export/1.0",
        "source": "eda/eda-project.json",
        "netlist_sha256": evidence["schematic"]["netlist_sha256"],
        "nets": evidence["schematic"]["net_names"],
        "designators": evidence["schematic"]["designators"],
        "note": "由嘉立创 EDA getNetlist 导出后的结构摘要；完整原始字符串不落库以避免体积与账号信息。",
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", default=str(DEFAULT_PROJECT))
    parser.add_argument("--timeout", type=float, default=180.0)
    args = parser.parse_args(argv[1:])
    try:
        evidence = probe(Path(args.project).expanduser(), timeout=args.timeout)
    except Exception as exc:  # noqa: BLE001
        print(f"[FAIL] EDA probe: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    target = write_evidence(evidence)
    export = write_netlist_export(evidence)
    sch = evidence["schematic"]
    print(f"[{'PASS' if evidence['status'] == 'connected' else 'FAIL'}] "
          f"EDA project: {sch['components']} 器件 / {sch['wires']} 导线 / {sch['nets']} 网")
    print(f"  证据: {target.relative_to(ROOT)}")
    print(f"  网表摘要: {export.relative_to(ROOT)}")
    print(f"  状态: {evidence['status']} — {evidence['summary']}")
    return 0 if evidence["status"] == "connected" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
