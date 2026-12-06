#!/usr/bin/env python3
"""正式库器件替换（P0 交付 4/5）：在独立候选工程里把自绘符号替换为嘉立创云库器件。

安全边界：
- 只改**独立候选工程**（快照恢复出的 CB-Formal-Candidate），不碰已通过 150/150 的基准工程；
- 全程持有 EDA 租约（kernel/eda_lease），单写入者；
- 替换后关闭会话、重新打开、再次真实导出，逐引脚比较（不以器件数判完成）。

输入：
- 基准快照 eda/project-snapshot/*.zip
- eda/selection-table-v2.json（位号 → C 号）
- 嘉立创云库 lib_Device.getByLcscIds（取库内器件名/库 UUID）

输出：
- ~/Documents/LCEDA-Pro/projects/CB-Formal-Candidate/（候选工程，仓库外）
- eda/formal-candidate/receipt.json（逐位号替换与逐引脚比较）
- eda/formal-candidate/project-snapshot.zip（候选工程脱敏快照）
- eda/formal-candidate/formal-netlist.enet（真实导出）

判定：
- replaced：成功替换的位号
- pin_net_mismatches：替换后 (ref,pinName) 的网名与模型不一致的项
- skipped：无 C 号/无库器件/模块（写明原因，不以“已替换”冒充）
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
OUT = EDA / "formal-candidate"
CANDIDATE = Path.home() / "Documents/LCEDA-Pro/projects/CB-Formal-Candidate"
CLI = str(Path.home() / '.local/bin/lceda-pro')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EDA))

import eda_adapter as EDA_ADAPTER  # noqa: E402
from workbench.kernel import eda_lease  # noqa: E402

GET_DEVICES = r"""
const cids = __CLI__.args.cids;
const out = {};
for (const cid of cids) {
  const list = await eda.lib_Device.getByLcscIds([cid]);
  const dev = Array.isArray(list) ? list[0] : null;
  out[cid] = dev ? {uuid: dev.uuid, name: dev.name, libraryUuid: dev.libraryUuid,
                    symbolName: dev.symbolName, footprintName: dev.footprintName} : null;
}
return out;
"""


def run(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:300])
    return payload["value"]


def inv(session: str, code: str, timeout_ms: int = 60000):
    payload = EDA_ADAPTER.invoke(session, code, timeout_ms)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:300])
    return payload.get("value")


def export_pins(session: str, project_id: str) -> dict:
    code = f'''
    let pages=[]; for(let i=0;i<30;i++){{pages=await eda.dmt_Schematic.getAllSchematicPagesInfo(); if(pages&&pages.length)break; await new Promise(r=>setTimeout(r,300));}}
    await eda.dmt_EditorControl.openDocument(pages[0].uuid);
    const f=await eda.sch_ManufactureData.getNetlistFile();
    const n=JSON.parse(await f.text());
    const pins={{}};
    for(const c of Object.values(n.components||{{}})){{
      const des=(c.props||{{}}).Designator; if(!des) continue;
      pins[des]={{}};
      for(const [k,v] of Object.entries(c.pinInfoMap||{{}})) pins[des][k]=v.net;
    }}
    return {{pins, text: await f.text(), file: f.name}};
    '''
    return inv(session, code, 120000)


def main(argv: list[str]) -> int:
    table = json.loads((EDA / "selection-table-v2.json").read_text(encoding="utf-8"))
    padmap = json.loads((EDA / "pad-map-v2.json").read_text(encoding="utf-8"))
    model = json.loads((EDA / "netlist.json").read_text(encoding="utf-8"))
    model_pins = {}
    for dev in model.get("devices", []):
        model_pins[dev["ref"]] = {str(spec.get("pin")): spec.get("net")
                                  for spec in dev["pins"].values()}
    pad_ok = {d["ref"] for d in padmap["devices"] if d["status"] == "verified"}
    items = {row["ref"]: row for row in table["designators"]}

    # 1) 资源所有权先于一切写入：每次试验用唯一目录，绝不复用/删除已有候选
    snapshot_zip = next((EDA / "project-snapshot").glob("*.zip"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    candidate = Path.home() / f"Documents/LCEDA-Pro/projects/CB-Formal-{stamp}"
    candidate.mkdir(parents=True)  # 目录存在但不覆盖任何已有工程
    lease = eda_lease.EdaLease()
    # 先对“目录资源”取锁（路径已存在），再恢复/写入
    token = lease.acquire(candidate, "workbench-v2-formal", "write-wire",
                          session_id=f"formal-{stamp}")["token"]
    EDA_ADAPTER.restore_snapshot(snapshot_zip, candidate)
    project_file = next(candidate.glob("*.eprj3"))

    receipt = {"schema": "cbu-formal-replace/1.0",
               "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "base_snapshot": str(snapshot_zip.relative_to(ROOT)),
               "candidate": str(candidate),
               "replaced": [], "skipped": [], "pin_net_mismatches": [],
               "result": None}
    try:
        session = EDA_ADAPTER.open_session(project_file, True)
        try:
            project_id = EDA_ADAPTER.get_project_id(session)
            # 2) 批量取库器件
            cids = sorted({items[r]["c_number"] for r in pad_ok
                           if items[r].get("c_number")})
            devices = run([CLI, "invoke", "--session", session, "--code", GET_DEVICES,
                           "--args", json.dumps({"cids": cids}), "--timeout", "120000"], 150)
            # 3) 逐位号替换
            comps = inv(session, r'''
            let pages=[]; for(let i=0;i<30;i++){pages=await eda.dmt_Schematic.getAllSchematicPagesInfo(); if(pages&&pages.length)break; await new Promise(r=>setTimeout(r,300));}
            await eda.dmt_EditorControl.openDocument(pages[0].uuid);
            const cs=await eda.sch_PrimitiveComponent.getAll();
            return cs.map(c=>({id:c.primitiveId, des:c.designator}));
            ''', 60000)
            id_by_ref = {c["des"]: c["id"] for c in comps if c.get("des")}
            for ref, item in items.items():
                if ref not in pad_ok:
                    receipt["skipped"].append({"ref": ref, "reason": "焊盘映射未验证（pad-map HOLD）"})
                    continue
                device = devices.get(item.get("c_number") or "")
                if not device:
                    receipt["skipped"].append({"ref": ref, "reason": "云库无对应库器件（无 C 或检索失败）"})
                    continue
                if ref not in id_by_ref:
                    receipt["skipped"].append({"ref": ref, "reason": "工程中未找到该图元"})
                    continue
                code = f'''
                return await eda.sch_SourcePrimitiveComponent.replace({{
                  projectId: "{project_id}", schematicName: "Schematic1", pageName: "P1",
                  primitiveId: "{id_by_ref[ref]}",
                  libraryUuid: "{device['libraryUuid']}", name: {json.dumps(device['name'])}}});
                '''
                try:
                    inv(session, code, 60000)
                    receipt["replaced"].append({"ref": ref, "device": device["name"],
                                                "c_number": item["c_number"]})
                except Exception as exc:  # noqa: BLE001
                    receipt["skipped"].append({"ref": ref, "reason": f"replace 失败: {exc}"[:160]})
            # 4) 关闭重开 → 真实导出 → 逐引脚比较
            EDA_ADAPTER.close_session(session)
            session = EDA_ADAPTER.open_session(project_file, True)
            exported = export_pins(session, project_id)
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "formal-netlist.enet").write_text(exported["text"], encoding="utf-8")
            for ref, pins in exported["pins"].items():
                expected = model_pins.get(ref) or {}
                for pin, net in pins.items():
                    want = expected.get(pin)
                    if want is not None and net != want:
                        receipt["pin_net_mismatches"].append(
                            {"ref": ref, "pin": pin, "expected": want, "actual": net})
        finally:
            try:
                EDA_ADAPTER.close_session(session)
            except Exception:  # noqa: BLE001
                pass
        # 5) 候选工程快照（脱敏、可恢复）
        zip_path = OUT / "project-snapshot.zip"
        if zip_path.exists():
            zip_path.unlink()
        EDA_ADAPTER.snapshot(candidate, zip_path)
        receipt["candidate_snapshot"] = str(zip_path.relative_to(ROOT))
        receipt["result"] = "PASS" if not receipt["pin_net_mismatches"] else "FAIL"
    finally:
        lease.release(project_file, token)

    (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    print(f"[{receipt['result']}] 正式替换: replaced={len(receipt['replaced'])} "
          f"skipped={len(receipt['skipped'])} pin-net mismatches={len(receipt['pin_net_mismatches'])}")
    for s in receipt["skipped"]:
        print(f"  skip {s['ref']}: {s['reason']}")
    for m in receipt["pin_net_mismatches"][:8]:
        print(f"  mismatch {m['ref']}.{m['pin']}: 模型 {m['expected']!r} ≠ 候选 {m['actual']!r}")
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
