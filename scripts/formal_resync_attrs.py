#!/usr/bin/env python3
"""正式候选 ATTRMATCHCODE 重同步（B7-E）。

根因（2026-11-29 实测）：DRC 的 ATTRMATCHCODE 是“工程内器件属性 ≠ 云库当前元数据”
（例：C49210445 的 Datasheet 属性由 atta.szlcsc.com/...pdf 漂移为 item.szlcsc.com/...html）。
处理：对每个被点名的位号，按已验证的 add 路径删除旧件 → 同位号/同坐标重放云库器件 →
按物理网表逐焊盘重连线 + 网络标签 → 关闭重开 → 复跑 DRC + 真实导出比对。

只处理 ATTRMATCHCODE 点名的位号；不碰其他任何器件。全程租约。
"""
from __future__ import annotations

import json
import subprocess
import sys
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


def load(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def invoke(session, code, args=None, timeout=120):
    cmd = [CLI, "invoke", "--session", session, "--code", code, "--timeout", str(timeout * 1000)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 20)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:400])
    return payload.get("value")


OPEN_PAGE = '''
let pages=[];for(let i=0;i<30;i++){pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();if(pages&&pages.length)break;await new Promise(r=>setTimeout(r,300));}
await eda.dmt_EditorControl.openDocument(pages[0].uuid);'''

DRC = OPEN_PAGE + "\nreturn await eda.sch_Drc.check(true,false,true);"


def main() -> int:
    receipt = load(OUT / "receipt.json")
    candidate = Path(receipt["candidate"])
    physical = {d["ref"]: d for d in load(EDA_DIR / "physical-netlist.json")["devices"]}
    selection = {r["ref"]: r for r in load(EDA_DIR / "selection-table-v2.json")["designators"]}

    lease = eda_lease.EdaLease()
    token = lease.acquire(candidate, "b7-attr-resync", "write-wire",
                          session_id=f"resync-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}")["token"]
    result = {"schema": "cbu-attr-resync/1.0",
              "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "candidate": str(candidate), "flagged": [], "resynced": [], "rewired": 0,
              "pin_mismatches": [], "drc_after": None, "result": None}
    try:
        session = EDA.open_session(proj_file := next(candidate.glob("*.eprj3")), True)
        try:
            pid = EDA.get_project_id(session)
            drc = invoke(session, DRC, timeout=120)
            flagged = []
            for item in drc or []:
                if item.get("rule") != "ATTRMATCHCODE":
                    continue
                for pr in item.get("primitives", []):
                    name = (pr.get("name") or "").split("(")[0].strip()
                    if name:
                        flagged.append(name)
            result["flagged"] = sorted(set(flagged))
            if not result["flagged"]:
                result["result"] = "NOTHING_TO_DO"
            else:
                for ref in result["flagged"]:
                    row = selection.get(ref)
                    phys = physical.get(ref)
                    if not row or not phys or not row.get("c_number"):
                        result["pin_mismatches"].append({"ref": ref, "error": "无 C 号或物理网表"})
                        continue
                    # 旧件：位置 + primitiveId
                    got = invoke(session, OPEN_PAGE + '''
                        const pid=__CLI__.args.pid; const want=__CLI__.args.want;
                        const cs=await eda.sch_PrimitiveComponent.getAll();
                        const out={};
                        for(const c of cs){ if(c.designator!==want) continue;
                          const g=await eda.sch_SourcePrimitiveComponent.get({projectId:pid,schematicName:"Schematic1",pageName:"P1",primitiveId:c.primitiveId});
                          out.pos={x:g.value.x,y:g.value.y}; out.id=c.primitiveId; }
                        return out;''', {"want": ref, "pid": pid})
                    pos = got.get("pos") or {}
                    # 删旧
                    invoke(session, '''
                        return await eda.sch_SourcePrimitiveComponent.remove({projectId:__CLI__.args.pid,
                          schematicName:"Schematic1",pageName:"P1",primitiveId:__CLI__.args.id});''',
                        {"pid": pid, "id": got["id"]})
                    # 同位号同坐标重放云库器件
                    add = invoke(session, '''
                        const list=await eda.lib_Device.getByLcscIds([__CLI__.args.cid]); const dev=list&&list[0];
                        if(!dev) return {ok:false,error:"no device"};
                        const r=await eda.sch_SourcePrimitiveComponent.add({projectId:__CLI__.args.pid,
                          schematicName:"Schematic1",pageName:"P1",libraryUuid:dev.libraryUuid,name:dev.name,
                          x:__CLI__.args.x,y:__CLI__.args.y,designator:__CLI__.args.ref});
                        return r;''', {"pid": pid, "cid": row["c_number"], "x": pos.get("x", 1000), "y": pos.get("y", 1000), "ref": ref})
                    if not (add and add.get("ok")):
                        result["pin_mismatches"].append({"ref": ref, "error": f"重放失败 {add}"})
                        continue
                    # 重连焊盘
                    comps = invoke(session, OPEN_PAGE + '''
                        const cs=await eda.sch_PrimitiveComponent.getAll(); return cs.map(c=>({id:c.primitiveId,des:c.designator}));''')
                    cid = next((c["id"] for c in comps if c["des"] == ref), None)
                    geo = invoke(session, '''
                        const g=await eda.sch_SourcePin.getGeometry({projectId:__CLI__.args.pid,schematicName:"Schematic1",pageName:"P1",primitiveId:__CLI__.args.id});
                        return g.value;''', {"pid": pid, "id": cid})
                    by_num = {str(p_.get("pinNumber")): p_ for p_ in geo}
                    for rrow in phys["pins"]:
                        net = rrow.get("net")
                        if not net:
                            continue
                        pin = by_num.get(str(rrow["pad"]))
                        if not pin:
                            result["pin_mismatches"].append({"ref": ref, "pin": rrow["pad"],
                                                             "error": "NO_GEOMETRY_PIN"})
                            continue
                        x, y = float(pin["x"]), float(pin["y"])
                        side = pin.get("side")
                        ex, ey = {"left": (x - 40, y), "right": (x + 40, y),
                                  "top": (x, y + 40)}.get(side, (x, y - 40))
                        got_w = invoke(session, '''
                            const w=await eda.sch_SourcePrimitiveWire.add({projectId:__CLI__.args.pid,
                              schematicName:"Schematic1",pageName:"P1",line:__CLI__.args.line,net:__CLI__.args.net});
                            let lab=null; try{lab=await eda.sch_SourcePrimitiveAttribute.addNetLabel({projectId:__CLI__.args.pid,
                              schematicName:"Schematic1",pageName:"P1",x:__CLI__.args.end[0],y:__CLI__.args.end[1],net:__CLI__.args.net});}catch(e){lab={ok:false};}
                            return {ok:!!(w&&w.ok),lab:lab&&lab.ok!==false};''',
                            {"pid": pid, "line": [[x, y], [ex, ey]], "net": net, "end": [ex, ey]})
                        if got_w.get("ok"):
                            result["rewired"] += 1
                        else:
                            result["pin_mismatches"].append({"ref": ref, "pin": rrow["pad"], "error": "WIRE_FAIL"})
                    result["resynced"].append({"ref": ref, "c_number": row["c_number"],
                                               "pos": [pos.get("x"), pos.get("y")]})
                if not result["pin_mismatches"]:
                    # 关闭重开 → 复跑 DRC + 导出比对
                    EDA.close_session(session)
                    session = EDA.open_session(proj_file, True)
                    pid = EDA.get_project_id(session)
                    drc2 = invoke(session, DRC, timeout=120)
                    left = [it for it in (drc2 or []) if it.get("rule") == "ATTRMATCHCODE"]
                    result["drc_after"] = {"items": len(drc2 or []),
                                           "attrmatchcode_left": len(left)}
                    export = invoke(session, OPEN_PAGE + '''
                        const f=await eda.sch_ManufactureData.getNetlistFile();
                        const n=JSON.parse(await f.text()); const pins={};
                        for(const c of Object.values(n.components||{})){
                          const des=(c.props||{}).Designator; if(!des) continue; pins[des]={};
                          for(const [k,v] of Object.entries(c.pinInfoMap||{})) pins[des][k]=v.net;
                        }
                        return {pins};''', timeout=180)
                    for rrow_list in [physical[ref]["pins"] for ref in result["resynced"] if ref in physical]:
                        pass
                    for ref in result["resynced"]:
                        exp_ref = {str(x["pad"]): x.get("net") for x in physical[ref]["pins"]}
                        act_ref = {str(k): v for k, v in (export["pins"].get(ref) or {}).items()}
                        for pad, net in exp_ref.items():
                            if net and act_ref.get(pad) != net:
                                result["pin_mismatches"].append({"ref": ref, "pin": pad,
                                                                 "expected": net, "actual": act_ref.get(pad)})
                    result["result"] = ("PASS" if not left and not result["pin_mismatches"] else "FAIL")
        finally:
            try:
                EDA.close_session(session)
            except Exception:  # noqa: BLE001
                pass
    finally:
        lease.release(candidate, token)
    (OUT / "attr-resync.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
    print(json.dumps({k: result[k] for k in ("result", "flagged", "resynced", "rewired",
                                             "pin_mismatches", "drc_after")}, ensure_ascii=False))
    return 0 if result["result"] in ("PASS", "NOTHING_TO_DO") else 1


if __name__ == "__main__":
    raise SystemExit(main())
