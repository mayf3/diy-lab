#!/usr/bin/env python3
"""B6 正式原理图重建（add 路径，先租约）。

- 唯一输入：eda/netlist.json + eda/physical-netlist.json（焊盘级网络）+ eda/selection-table-v2.json（C 号）
- 不调用已证伪的 replace；每个器件用 sch_SourcePrimitiveComponent.add 放真实云库器件，
  并按 physical-netlist 的每个焊盘网络画带 net 的短导线。
- 关闭重开 → 真实导出 getNetlistFile → 逐位号/逐焊盘比较；不宣称“替换成功”。
- 输出 eda/formal-candidate-b6/（不回写旧 B5 INVALID 证据）。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA_DIR = ROOT / "source-data/christmas-buddy/eda"
OUT = EDA_DIR / "formal-candidate-b6"
CLI = str(Path.home() / '.local/bin/lceda-pro')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EDA_DIR))

import eda_adapter as EDA  # noqa: E402
from workbench.kernel import eda_lease  # noqa: E402


def load(name: str):
    return json.loads((EDA_DIR / name).read_text(encoding="utf-8"))


def invoke(session: str, code: str, args: dict | None = None, timeout: int = 120):
    cmd = [CLI, "invoke", "--session", session, "--code", code, "--timeout", str(timeout * 1000)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 20)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"CLI 非 JSON: {proc.stdout[-400:]} / {proc.stderr[-300:]}") from exc
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:500])
    return payload.get("value")


def grid(i: int) -> tuple[float, float]:
    col, row = i % 8, i // 8
    return 900 + col * 620, -700 - row * 520


def main() -> int:
    netlist = load("netlist.json")
    physical = load("physical-netlist.json")
    selection = load("selection-table-v2.json")
    rows = {r["ref"]: r for r in selection["designators"]}
    phys = {d["ref"]: d for d in physical["devices"]}
    refs = [d["ref"] for d in netlist["devices"]]
    missing = [r for r in refs if r not in phys or not rows.get(r, {}).get("c_number")]
    if missing:
        raise SystemExit(f"缺少物理网表或 C 号: {missing}")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    candidate = Path.home() / f"Documents/LCEDA-Pro/projects/CB-Formal-B6-{stamp}"
    candidate.mkdir(parents=True, exist_ok=False)
    lease = eda_lease.EdaLease()
    token = lease.acquire(candidate, "b6-formal-build", "write-wire",
                          session_id=f"b6-formal-{stamp}")["token"]
    receipt = {"schema": "cbu-formal-b6/1.0",
               "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
               "candidate": str(candidate), "lease": token,
               "method": "add + wire(net) per physical pad; no replace",
               "devices": len(refs), "wired_pads": 0, "nc_pads": 0,
               "add_failures": [], "pin_mismatches": [], "missing_export_pins": [],
               "unexpected_export_nets": [], "result": None}
    try:
        proj, uuids = EDA.create_project(candidate, "CB-Formal-B6", "B6 正式候选")
        EDA.ensure_skeleton(candidate, uuids)
        session = EDA.open_session(proj, True)
        try:
            pid = EDA.get_project_id(session)
            items = []
            for i, ref in enumerate(refs):
                x, y = grid(i)
                items.append({"ref": ref, "cid": rows[ref]["c_number"], "x": x, "y": y})
            add_code = r'''
            const items = __CLI__.args.items; const out = {};
            for (const it of items) {
              try {
                const list = await eda.lib_Device.getByLcscIds([it.cid]);
                const dev = list && list[0];
                if (!dev) { out[it.ref] = {ok:false, error:"no device " + it.cid}; continue; }
                const r = await eda.sch_SourcePrimitiveComponent.add({
                  projectId: __CLI__.args.pid, schematicName:"Schematic1", pageName:"P1",
                  libraryUuid: dev.libraryUuid, name: dev.name, x: it.x, y: it.y,
                  designator: it.ref});
                out[it.ref] = {ok: !!(r && r.ok), value: r && r.value,
                               device: {name: dev.name, uuid: dev.uuid, lib: dev.libraryUuid,
                                        fp: dev.footprintName}};
              } catch (e) { out[it.ref] = {ok:false, error:String(e && e.message || e).slice(0,200)}; }
            }
            return out;'''
            added = invoke(session, add_code, {"items": items, "pid": pid}, 240)
            for ref, res in added.items():
                if not res.get("ok"):
                    receipt["add_failures"].append({"ref": ref, "error": res.get("error")})
            if receipt["add_failures"]:
                raise RuntimeError(f"add 失败 {len(receipt['add_failures'])} 个")
            comps = invoke(session, r'''
              let pages=[]; for(let i=0;i<30;i++){pages=await eda.dmt_Schematic.getAllSchematicPagesInfo(); if(pages&&pages.length)break; await new Promise(r=>setTimeout(r,300));}
              await eda.dmt_EditorControl.openDocument(pages[0].uuid);
              const cs=await eda.sch_PrimitiveComponent.getAll();
              return cs.map(c=>({id:c.primitiveId, des:c.designator}));
            ''', timeout=90)
            id_by_ref = {c["des"]: c["id"] for c in comps if c.get("des")}
            geo_code = r'''
              const ids = __CLI__.args.ids; const out = {};
              for (const [ref,id] of Object.entries(ids)) {
                try {
                  out[ref] = await eda.sch_SourcePin.getGeometry({projectId:__CLI__.args.pid,
                    schematicName:"Schematic1", pageName:"P1", primitiveId:id});
                } catch(e) { out[ref] = {ok:false, error:String(e && e.message || e).slice(0,200)}; }
              }
              return out;'''
            geo = invoke(session, geo_code, {"ids": id_by_ref, "pid": pid}, 180)
            # 按物理网表逐焊盘画 net 短线
            wires = []
            for ref in refs:
                pins = geo.get(ref) or []
                if isinstance(pins, dict) and "value" in pins:
                    pins = pins["value"]
                if not isinstance(pins, list):
                    raise RuntimeError(f"{ref} 引脚几何失败: {str(pins)[:300]}")
                by_num = {str(p.get("pinNumber")): p for p in pins}
                for row in phys[ref]["pins"]:
                    pad = str(row["pad"])
                    net = row.get("net")
                    if not net:
                        receipt["nc_pads"] += 1
                        continue
                    pin = by_num.get(pad)
                    if not pin:
                        receipt["pin_mismatches"].append({"ref": ref, "pin": pad,
                                                          "expected": net,
                                                          "actual": "NO_GEOMETRY_PIN"})
                        continue
                    x, y = float(pin["x"]), float(pin["y"])
                    side = pin.get("side")
                    if side == "left":
                        ex, ey = x - 40, y
                    elif side == "right":
                        ex, ey = x + 40, y
                    elif side == "top":
                        ex, ey = x, y + 40
                    else:
                        ex, ey = x, y - 40
                    wires.append({"ref": ref, "pad": pad, "net": net,
                                  "line": [[x, y], [ex, ey]], "end": [ex, ey]})
            for start in range(0, len(wires), 25):
                batch = wires[start:start + 25]
                code = r'''
                  const ws=__CLI__.args.wires; const out=[];
                  for(const w of ws){
                    try{ const r=await eda.sch_SourcePrimitiveWire.add({projectId:__CLI__.args.pid,
                      schematicName:"Schematic1",pageName:"P1",line:w.line,net:w.net});
                      let lab=null; try{lab=await eda.sch_SourcePrimitiveAttribute.addNetLabel({projectId:__CLI__.args.pid,
                        schematicName:"Schematic1",pageName:"P1",x:w.end[0],y:w.end[1],net:w.net});}catch(e){lab={ok:false,error:String(e&&e.message||e).slice(0,120)};}
                      out.push({ref:w.ref,pad:w.pad,net:w.net,ok:!!(r&&r.ok),value:r&&r.value,label:lab});
                    }catch(e){out.push({ref:w.ref,pad:w.pad,net:w.net,ok:false,error:String(e&&e.message||e).slice(0,160)});}
                  }
                  return out;'''
                got = invoke(session, code, {"wires": batch, "pid": pid}, 120)
                for g in got:
                    if not g.get("ok"):
                        receipt["pin_mismatches"].append({"ref": g["ref"], "pin": g["pad"],
                                                          "expected": g["net"], "actual": "WIRE_FAIL"})
                    else:
                        receipt["wired_pads"] += 1
            EDA.close_session(session)
            session = EDA.open_session(proj, True)
            export = invoke(session, r'''
              let pages=[]; for(let i=0;i<30;i++){pages=await eda.dmt_Schematic.getAllSchematicPagesInfo(); if(pages&&pages.length)break; await new Promise(r=>setTimeout(r,300));}
              await eda.dmt_EditorControl.openDocument(pages[0].uuid);
              const f=await eda.sch_ManufactureData.getNetlistFile();
              const n=JSON.parse(await f.text()); const pins={};
              for(const c of Object.values(n.components||{})){
                const des=(c.props||{}).Designator; if(!des) continue; pins[des]={};
                for(const [k,v] of Object.entries(c.pinInfoMap||{})) pins[des][k]=v.net;
              }
              return {pins, text: await f.text(), file: f.name};
            ''', timeout=180)
            OUT.mkdir(parents=True, exist_ok=True)
            (OUT / "formal-netlist.enet").write_text(export["text"], encoding="utf-8")
            actual = export["pins"]
            for ref in refs:
                exp = {str(r["pad"]): r.get("net") for r in phys[ref]["pins"]}
                act = {str(k): v for k, v in (actual.get(ref) or {}).items()}
                for pad, net in exp.items():
                    if net:
                        got = act.get(pad) or ""
                        if got != net:
                            receipt["pin_mismatches"].append(
                                {"ref": ref, "pin": pad, "expected": net, "actual": got})
                    else:
                        got = act.get(pad) or ""
                        if got:
                            receipt["unexpected_export_nets"].append(
                                {"ref": ref, "pin": pad, "expected": "NC", "actual": got})
                for pad, got in act.items():
                    if pad not in exp and got:
                        receipt["unexpected_export_nets"].append(
                            {"ref": ref, "pin": pad, "expected": "NO_SUCH_PAD", "actual": got})
        finally:
            try:
                EDA.close_session(session)
            except Exception:  # noqa: BLE001
                pass
        zip_path = OUT / "project-snapshot.zip"
        if zip_path.exists():
            zip_path.unlink()
        EDA.snapshot(candidate, zip_path)
        receipt["candidate_snapshot"] = str(zip_path.relative_to(ROOT))
        receipt["result"] = "PASS" if not (receipt["add_failures"] or receipt["pin_mismatches"]
                                           or receipt["unexpected_export_nets"]) else "FAIL"
    finally:
        lease.release(candidate, token)

    (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8")
    print(f"[{receipt['result']}] formal B6: devices={receipt['devices']} "
          f"wired={receipt['wired_pads']} nc={receipt['nc_pads']} "
          f"add_fail={len(receipt['add_failures'])} pin_mismatch={len(receipt['pin_mismatches'])} "
          f"unexpected={len(receipt['unexpected_export_nets'])}")
    for m in receipt["pin_mismatches"][:12]:
        print("  mismatch", m)
    for m in receipt["unexpected_export_nets"][:8]:
        print("  unexpected", m)
    return 0 if receipt["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
