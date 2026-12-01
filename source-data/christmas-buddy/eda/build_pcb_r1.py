#!/usr/bin/env python3
"""PCB R1：官方库器件 → 原理图（网络旗标）→ 导入变更 → 真实 PCB（器件+网络）→ 板框 → 验证。

管线（2026-12-01 实测打通，关键步骤带 ※）：
1. 选标准无源族（0402/0805 R/C + C_LBULK，采购已核验 C 号）；
2. 官方库批量 getByLcscIds → Device/Symbol/Footprint/3D 与封装原文存档（sha256）；
3. 新工程骨架 → sch_PrimitiveComponent.create 放置官方器件（※先 save 再改位号，
   位号用 sch_PrimitiveAttribute.modify）；
4. 每引脚放网络标识（GND→Ground，其余→Power；实测无锚线也能成网并随导入生效）；
5. sch save → ※closeDocument(页) → createPcb → createBoard(sch,pcb) →
   open PCB → importChanges(sch, true)（※必须显式 sch uuid + force + 页已关闭）；
6. 保存/重开后读回器件与网络；焊盘数/网络逐项与模型比较（仅已放置器件）；
7. 写入 58×66mm R0 板框 + 4×NPTH（B5 已验证格式），重开验证；
8. 功能区布局（mil 坐标）；保存/重开；严格 DRC；STEP；真实截图；
9. 产出 pcb-r1/ 回执 + footprint registry（ref 级来源/焊盘/网络）。

运行：python3 source-data/christmas-buddy/eda/build_pcb_r1.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import eda_adapter as EDA  # noqa: E402
import eda_footprint_adapter as FP  # noqa: E402
from pcb_drc_r0 import evaluate_drc  # noqa: E402

OUT = HERE / "pcb-r1"
BASE = HERE.parent
R0_BOARD_LINE = ('{"type": "BOARD", "ticket": 990001, "id": "BOARD"}||'
                  '{"path": [["R", 0, 0, 22834.6, 25984.3, 0, 0]]}|')
NPTH = [("MH1", 2165, 2165), ("MH2", 20669, 2165),
        ("MH3", 2165, 23819), ("MH4", 20669, 23819)]
# 功能区（mil；板 0..2283 x 0..2598）——passives 按功能就近
# 3×2 功能区锚点（板内安全区 250..1950 × 250..1550；每个功能区 3 列×2 行）
ZONES = [(250, 250), (900, 250), (1550, 250),
         (250, 1300), (900, 1300), (1550, 1300)]
ZONE_NAMES = ["usb", "power", "mcu", "audio", "led", "other"]
ZONE_COLS = 3


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pick_family():
    m = json.loads((HERE / "selection-matrix.json").read_text(encoding="utf-8"))
    rows = m["rows"]
    fam = [r for r in rows if r["status"] == "VERIFIED" and r["c_number"]
           and (r["package"] in ("0402", "0805") or "圆柱" in r["package"]
                or r["identity"].startswith(("resistor", "capacitor")))]
    seen, out = set(), []
    for r in fam:
        if r["ref"] not in seen:
            seen.add(r["ref"]); out.append(r)
    return out


def main() -> int:
    OUT.mkdir(exist_ok=True)
    (HERE / "footprints/sources").mkdir(parents=True, exist_ok=True)
    model = json.loads((HERE / "netlist.json").read_text(encoding="utf-8"))
    devs = {d["ref"]: d for d in model["devices"]}
    fam = pick_family()
    receipt: dict = {"schema": "cbu-pcb-r1/1.1",
                      "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "inputs": {"model_sha256": sha_file(HERE / "netlist.json"),
                                  "selection_matrix_sha256": sha_file(HERE / "selection-matrix.json")},
                      "family": {"count": len(fam), "refs": [r["ref"] for r in fam]},
                      "steps": {}, "result": "FAIL",
                      # 回执口径：R1 只证明“官方器件+网络导入/放置/板框”，不是可制造板。
                      "result_scope": "placement+net-binding only; routing not done",
                      "drc_scope": "partial assembly: No Connection expected; spacing must be 0",
                      "manufacturable": False, "render_status": "not_attempted"}
    registry: dict = {"schema": "cbu-footprint-registry/1.0", "date": "2026-12-01",
                       "library": "嘉立创 EDA 系统库（pro-api 0.3.78）", "entries": {}}
    tmp = Path(tempfile.mkdtemp(prefix="cbu_r1_"))
    session = None
    try:
        proj, uuids = EDA.create_project(tmp / "CB-R1", "ChristmasBuddy-R1",
                                          "PCB R1 官方库器件+网络")
        EDA.ensure_skeleton(tmp / "CB-R1", uuids)
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{uuids.sheet}");')
        time.sleep(2)
        syslib = FP.system_library(session)
        receipt["steps"]["syslib"] = syslib
        # 2. 官方库批量取器件 + 封装原文
        cids = [r["c_number"] for r in fam]
        r = EDA.invoke(session, 'const d = await eda.lib_Device.getByLcscIds('
                                 f'{json.dumps(cids)}, "{syslib}"); return JSON.stringify(d);',
                        timeout_ms=180000, proc_timeout=240)
        entries = json.loads(r["value"] or "[]")
        by_c = {}
        for e in entries:
            props = e.get("otherProperty") or {}
            by_c[props.get("Supplier Part")] = e
        missing = sorted({c for c in cids if c not in by_c})
        if missing:
            receipt["steps"]["missing_devices"] = missing
            receipt["steps"]["resolved"] = 0
            receipt["result"] = "BLOCKED"
            receipt["blocked_reason"] = ("lib_Device.getByLcscIds 未返回全部器件；"
                                         "不写板/封装登记，避免用空板覆盖上一份有效产物")
            return 2
        # 封装原文按 C 号归档一次，重跑优先复用：原文含易变 client/ticket 字段，
        # 每次重抓会让同一封装的 sha256 变化，登记表无法稳定复核。
        # 库更新时删除对应 sources/<C>-footprint.txt 即可刷新；checker 会校验
        # 原文 DOCHEAD uuid 与当前 footprint_uuid 一致，防止静默用旧封装。
        fp_cache: dict[str, str] = {}
        placed = []
        for row in fam:
            ref, c = row["ref"], row["c_number"]
            dev = by_c[c]
            if c not in fp_cache:
                src_path = HERE / "footprints/sources" / f"{c}-footprint.txt"
                if not src_path.exists():
                    src_path.write_text(
                        FP.fetch_footprint_source(session, dev["footprintUuid"], syslib),
                        encoding="utf-8")
                fp_cache[c] = sha_file(src_path)
            props = dev.get("otherProperty") or {}
            registry["entries"][ref] = {
                "ref": ref, "c_number": c, "mpn": props.get("Manufacturer Part"),
                "manufacturer": props.get("Manufacturer"), "package": row["package"],
                "device_uuid": dev["uuid"], "symbol_uuid": dev.get("symbolUuid"),
                "footprint_uuid": dev.get("footprintUuid"),
                "model3d": (dev.get("model3D") or {}).get("name"),
                "datasheet": props.get("Datasheet"),
                "footprint_source_sha256": fp_cache[c],
                "footprint_source_file": f"footprints/sources/{c}-footprint.txt",
                "footprint_source_mode": "archived-preferred",
                "source": "JLCEDA system library", "retrieved": "2026-12-01",
                "readback": None,
            }
            placed.append((row, dev))
        receipt["steps"]["resolved"] = len(placed)
        receipt["steps"]["footprint_sources"] = dict(sorted(fp_cache.items()))
        receipt["steps"]["footprint_source_mode"] = "archived-preferred"
        # 3-4. 放置 + 网络旗标（一个 invoke 内批量执行）
        ops = []
        for i, (row, dev) in enumerate(placed):
            col, rown = i % 8, i // 8
            x, y = 400 + col * 520, 400 + rown * 460
            ops.append({"ref": row["ref"], "dev": {"libraryUuid": syslib, "uuid": dev["uuid"]},
                        "x": x, "y": y,
                        "pins": {k: {"num": pd.get("pin"), "net": pd.get("net")}
                                 for k, pd in devs[row["ref"]]["pins"].items()}})
        js = json.dumps(ops)
        code = f'''
const ops = {js};
const out = [];
for (const o of ops) {{
  const c = await eda.sch_PrimitiveComponent.create(o.dev, o.x, o.y);
  out.push({{ref: o.ref, pid: c.getState_PrimitiveId()}});
}}
return JSON.stringify(out);'''
        r = EDA.invoke(session, code, timeout_ms=180000, proc_timeout=240)
        if not r.get("ok"):
            receipt["steps"]["place_error"] = str(r.get("error"))[:300]
            return 1
        pids = {x["ref"]: x["pid"] for x in json.loads(r["value"])}
        receipt["steps"]["placed"] = len(pids)
        # 先 save（稳定 UniqueId），再设位号
        EDA.invoke(session, 'return await eda.sch_Document.save();')
        time.sleep(1)
        # 设位号
        des_code = f'''
const pids = {json.dumps(pids)};
let n = 0;
for (const [ref, pid] of Object.entries(pids)) {{
  const ids = await eda.sch_PrimitiveAttribute.getAllPrimitiveId(pid);
  const attrs = await eda.sch_PrimitiveAttribute.get(ids);
  const d = (attrs || []).find(a => a.getState_Key() === "Designator");
  if (d) {{ await eda.sch_PrimitiveAttribute.modify(d.getState_PrimitiveId(), {{value: ref}}); n++; }}
}}
return n;'''
        r = EDA.invoke(session, des_code, timeout_ms=120000, proc_timeout=180)
        receipt["steps"]["designators_set"] = r.get("value")
        EDA.invoke(session, 'return await eda.sch_Document.save();')
        time.sleep(1)
        # 4. 每引脚网络旗标
        flag_code = f'''
const plan = {json.dumps([{"ref": o["ref"], "pins": o["pins"]} for o in ops])};
const comps = {{}};
const all = await eda.sch_PrimitiveComponent.getAll();
const byPid = {{}};
for (const c of (all || [])) byPid[c.getState_PrimitiveId()] = c;
const pids = {json.dumps(pids)};
let flags = 0, errs = [];
for (const p of plan) {{
  const c = byPid[pids[p.ref]];
  if (!c) {{ errs.push(p.ref + ": no comp"); continue; }}
  const pins = await c.getAllPins();
  for (const pin of pins) {{
    const num = String(pin.getState_PinNumber ? pin.getState_PinNumber() : pin.getState_Num());
    const want = p.pins[num] && p.pins[num].net;
    if (!want) continue;
    const kind = (want === "GND") ? "Ground" : "Power";
    try {{
      await eda.sch_PrimitiveComponent.createNetFlag(kind, want,
          pin.getState_X(), pin.getState_Y());
      flags++;
    }} catch (e) {{ errs.push(p.ref + "." + num + ": " + String(e)); }}
  }}
}}
return JSON.stringify({{flags: flags, errs: errs.slice(0, 8)}});'''
        r = EDA.invoke(session, flag_code, timeout_ms=180000, proc_timeout=240)
        receipt["steps"]["net_flags"] = json.loads(r["value"]) if r.get("value") else r.get("error")
        EDA.invoke(session, 'return await eda.sch_Document.save();')
        time.sleep(1)
        snl = EDA.invoke(session, 'return await eda.sch_Netlist.getNetlist("JLCEDA");')
        try:
            sd = json.loads(snl.get("value") or "{}")
            comps_nets = sum(1 for c in sd.get("components", {}).values()
                              if any((v or {}).get("net") for v in
                                     (c.get("pins") or c.get("pinInfoMap") or {}).values()))
            receipt["steps"]["sch_netlist"] = {"components": len(sd.get("components", {})),
                                                "with_nets": comps_nets}
        except Exception as e:
            receipt["steps"]["sch_netlist"] = f"parse err {e}"
        # 5. close page → create pcb/board → import
        EDA.invoke(session, f'return await eda.dmt_EditorControl.closeDocument("{uuids.sheet}");')
        time.sleep(1)
        setup = EDA.invoke(session, '''
let out={};
out.pcb = await eda.dmt_Pcb.createPcb();
await new Promise(r=>setTimeout(r,1200));
out.board = await eda.dmt_Board.createBoard("%s", out.pcb);
await new Promise(r=>setTimeout(r,1200));
return JSON.stringify(out);''' % uuids.schematic, timeout_ms=60000, proc_timeout=120)
        setup_d = json.loads(setup["value"])
        pcb_uuid = setup_d["pcb"]
        receipt["steps"]["board"] = setup_d.get("board")
        EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        time.sleep(3)
        ic = EDA.invoke(session, f'return await eda.pcb_Document.importChanges("{uuids.schematic}", true);',
                        timeout_ms=240000, proc_timeout=300)
        receipt["steps"]["import"] = ic.get("value")
        time.sleep(6)
        counts = EDA.invoke(session, '''
const out={};
out.comps=(await eda.pcb_PrimitiveComponent.getAll()||[]).length;
out.pads=(await eda.pcb_PrimitivePad.getAll()||[]).length;
out.nets=(await eda.pcb_Net.getAllNetsName()||[]).sort();
return JSON.stringify(out);''')
        c_json = json.loads(counts["value"])
        receipt["steps"]["imported"] = c_json
        FP.save(session)
        EDA.close_session(session); session = None
        # 6. 重开读回 + 网络比较
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        time.sleep(4)
        comps = FP.read_components(session)
        nl = json.loads(FP.get_netlist_text(session))
        exp = {}
        for c in nl.get("components", {}).values():
            props = c.get("props", {}); ref = props.get("Designator")
            conn = c.get("pins") or c.get("pinInfoMap") or {}
            exp[ref] = {str(k): (v or {}).get("net") for k, v in conn.items()}
        mismatch = {}
        for ref, d in devs.items():
            if ref not in exp:
                continue
            want = {str(pd.get("pin", k)): pd.get("net") for k, pd in d["pins"].items()}
            got = exp[ref]
            bad = {p: {"model": want.get(p), "pcb": got.get(p)}
                   for p in sorted(set(want) | set(got)) if want.get(p) != got.get(p)}
            if bad:
                mismatch[ref] = bad
        receipt["steps"]["readback"] = {
            "components": len(comps), "nets_in_export": len(nl.get("components", {})),
            "pins": sum(len(c.get("pins", [])) for c in comps),
            "mismatch": mismatch,
        }
        # registry 回读
        for c in comps:
            ref = c.get("designator")
            if ref in registry["entries"]:
                registry["entries"][ref]["readback"] = {
                    "primitive_id": c["primitiveId"], "pads": c.get("pins"),
                }
        # 7. 板框 + NPTH（写文件后重开验证）
        EDA.close_session(session); session = None
        pcb_file = None
        for f in tmp.rglob("pcb/*.epcb2"):
            try:
                head = json.loads(f.read_text(encoding="utf-8").splitlines()[0].split("||")[0])
            except Exception:
                continue
            if head.get("uuid") == pcb_uuid or f.name.startswith("PCB2"):
                pcb_file = f
                break
        if not pcb_file:
            pcb_file = sorted(tmp.rglob("pcb/*.epcb2"))[-1]
        lines = pcb_file.read_text(encoding="utf-8").splitlines()
        extra = [R0_BOARD_LINE]
        for i, (num, x, y) in enumerate(NPTH):
            extra.append(json.dumps({"type": "PAD", "ticket": 990100 + i, "id": f"mh{i}"}) +
                          "||" + json.dumps({"partitionId": "", "groupId": 0, "netName": "",
                          "layerId": 12, "num": num, "centerX": x, "centerY": y,
                          "padAngle": 0, "hole": {"holeType": "ROUND", "width": 1063, "height": 1063},
                          "defaultPad": {"padType": "ELLIPSE", "width": 1063, "height": 1063},
                          "specialPad": [], "padOffsetX": 0, "padOffsetY": 0,
                          "relativeAngle": 0, "plated": False, "padType": "NORMAL"}) + "|")
        pcb_file.write_text("\n".join(lines[:2] + extra + lines[2:]) + "\n", encoding="utf-8")
        (OUT / "PCB-r1.epcb2").write_bytes(pcb_file.read_bytes())
        # 8. 布局：功能区
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        time.sleep(4)
        zoom = EDA.invoke(session, 'try { await eda.pcb_Document.zoomToBoardOutline(); return "zoom-ok"; }'
                                   ' catch(e){ return "ERR:"+String(e); }')
        pads_now = EDA.invoke(session, 'const p=await eda.pcb_PrimitivePad.getAll(); return p.length;')
        receipt["steps"]["board_verify"] = {"zoom": zoom.get("value"), "pads": pads_now.get("value")}
        # 布局：按 zone 分配（每 zone 网格 4 列）
        comps = FP.read_components(session)
        zones = list(ZONES)
        plan = []
        family_refs = {r["ref"] for r in fam}
        normal = [c for c in comps if c.get("designator") in family_refs
                  and c.get("designator") != "C_LBULK"]
        for i, c in enumerate(normal):
            zx, zy = zones[i % len(zones)]
            k = i // len(zones)
            px = zx + (k % ZONE_COLS) * 200
            py = zy + (k // ZONE_COLS) * 220
            plan.append({"pid": c["primitiveId"], "x": px, "y": py})
        # 大尺寸 470µF 固态电容单独占角（6.3×7.7mm 圆柱，避免与小件冲突）
        for c in comps:
            if c.get("designator") == "C_LBULK":
                plan.append({"pid": c["primitiveId"], "x": 1950, "y": 2350})
        lay = EDA.invoke(session, '''
const plan = %s;
for (const p of plan) {
  await eda.pcb_PrimitiveComponent.modify(p.pid, {x: p.x, y: p.y, rotation: 0});
}
return plan.length;''' % json.dumps(plan), timeout_ms=180000, proc_timeout=240)
        receipt["steps"]["layout_moved"] = lay.get("value")
        moved = FP.read_components(session)
        want_xy = {p["pid"]: (p["x"], p["y"]) for p in plan}
        pos_check = {c["designator"]: {"want": list(want_xy.get(c["primitiveId"], ())),
                                        "got": [c["x"], c["y"]]}
                     for c in moved if c["primitiveId"] in want_xy}
        bad_pos = {k: v for k, v in pos_check.items()
                   if v["want"] and (abs(v["got"][0] - v["want"][0]) > 1
                                      or abs(v["got"][1] - v["want"][1]) > 1)}
        oob = {k: v for k, v in pos_check.items()
               if not (100 <= v["got"][0] <= 2183 and 100 <= v["got"][1] <= 2498)}
        receipt["steps"]["layout_positions"] = {
            "checked": len(pos_check), "bad": bad_pos, "out_of_board": oob,
            "sample": dict(list(pos_check.items())[:4])}
        FP.save(session)
        EDA.close_session(session); session = None
        # 9. 重开最终验证 + DRC + STEP + 截图
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        time.sleep(4)
        comps2 = FP.read_components(session)
        step_bytes, step_variant = FP.export_step(session, OUT / "PCB-r1.step")
        render_path = OUT / "PCB-r1-render.png"
        try:
            shot = FP.capture_png(session, render_path)
        except Exception as e:
            shot = 0
            receipt["steps"]["render_error"] = str(e)[:150]
        if shot and render_path.exists() and render_path.stat().st_size > 0:
            receipt["render_status"] = "captured"
        else:
            # 截图失败时不留 0 字节文件冒充“有渲染图”。
            shot = 0
            render_path.unlink(missing_ok=True)
            receipt["render_status"] = "failed"
        def run_drc():
            rr = EDA.invoke(session, 'try { const r = await eda.pcb_Drc.checkDetailed({});'
                                      ' return JSON.stringify(r); } catch(e){ return "ERR:"+String(e); }',
                            timeout_ms=240000, proc_timeout=300)
            return evaluate_drc(rr.get("value"))

        verdict = run_drc()
        spacing_fixes = []
        for attempt in range(2):
            sp = [v for v in (verdict.get("violations") or [])
                  if "Spacing" in str(v.get("errorType"))]
            if not sp:
                break
            pad_owner = {}
            for c in comps2:
                for pin in c.get("pins", []):
                    pad_owner[pin.get("pid")] = (c["designator"], c["primitiveId"])
            move_plan = []
            seen = set()
            for v in sp:
                for key in ("obj1", "obj2"):
                    owner = pad_owner.get(v.get(key))
                    if owner and owner[1] not in seen:
                        seen.add(owner[1])
                        move_plan.append({"pid": owner[1], "ref": owner[0]})
            if not move_plan:
                break
            # 把涉及的组件错开：偶数 +400mil X，奇数 +400mil Y
            js = json.dumps([{"pid": m["pid"], "dx": 400 if i % 2 == 0 else 0,
                               "dy": 0 if i % 2 == 0 else 400}
                              for i, m in enumerate(move_plan)])
            mv = EDA.invoke(session, f'''
const plan = {js};
for (const p of plan) {{
  const c = (await eda.pcb_PrimitiveComponent.getAll()).find(x => x.getState_PrimitiveId() === p.pid);
  if (!c) continue;
  await eda.pcb_PrimitiveComponent.modify(p.pid, {{x: c.getState_X() + p.dx, y: c.getState_Y() + p.dy}});
}}
return plan.length;''', timeout_ms=120000, proc_timeout=180)
            spacing_fixes.append({"moved": mv.get("value"),
                                   "refs": [m["ref"] for m in move_plan],
                                   "violations_before": len(sp)})
            FP.save(session); time.sleep(1)
            comps2 = FP.read_components(session)
            verdict = run_drc()
        receipt["steps"]["spacing_fixes"] = spacing_fixes
        receipt["steps"]["final"] = {
            "components": len(comps2), "pads": sum(len(c.get("pins", [])) for c in comps2),
            "step_bytes": step_bytes, "step_variant": step_variant,
            "render_bytes": shot, "drc": verdict,
            # 空板 DRC 也可能返回 passed；只有“有器件且 0 违例”才算板级 DRC 通过。
            "drc_board_pass": bool(verdict.get("pass") and len(comps2) > 0),
        }
        FP.save(session)
        EDA.close_session(session); session = None
        # 找到最终 epcb2 并复制
        final_file, scanned = None, []
        for f in tmp.rglob("*.epcb2"):
            try:
                first = f.read_text(encoding="utf-8").splitlines()[0]
                head_s, body_s = first.split("||", 1)
                body = json.loads(body_s.rstrip("|"))
                scanned.append({"path": str(f.relative_to(tmp)), "uuid": body.get("uuid")})
                if body.get("uuid") == pcb_uuid:
                    final_file = f
            except Exception as e:
                scanned.append({"path": str(f.name), "err": str(e)[:60]})
        if not final_file:
            cands = sorted(tmp.rglob("*.epcb2"), key=lambda x: x.stat().st_mtime, reverse=True)
            final_file = cands[0] if cands else None
        receipt["pcb_files"] = scanned
        receipt["pcb_file_chosen"] = str(final_file.relative_to(tmp)) if final_file else None
        if final_file:
            (OUT / "PCB-r1.epcb2").write_bytes(final_file.read_bytes())
                # 离线间距分析 + 预览
            import math
            comps_f, pads_f, board = {}, [], None
            for line in final_file.read_text(encoding="utf-8").splitlines():
                if "||" not in line:
                    continue
                hs, bs = line.split("||", 1)
                try:
                    h, b = json.loads(hs), json.loads(bs.rstrip("|"))
                except Exception:
                    continue
                if h.get("type") == "BOARD":
                    board = b
                elif h.get("type") == "COMPONENT":
                    comps_f[h["id"]] = b
                elif h.get("type") == "PAD":
                    pads_f.append((h, b))
            # 组件焊盘：pinSwapInfo 键 = 组件ID + 焊盘ID
            pad_owner = {}
            for cid, cb in comps_f.items():
                for key in (cb.get("pinSwapInfo") or {}):
                    pad_owner[key[len(cid):]] = cid
            abs_pads, orphans = [], 0
            for h, b in pads_f:
                if b.get("layerId") != 1:
                    continue
                owner = pad_owner.get(h["id"])
                if not owner:
                    orphans += 1
                    continue
                cx = comps_f[owner]["x"] + b.get("centerX", 0)
                cy = comps_f[owner]["y"] + b.get("centerY", 0)
                abs_pads.append({"comp": owner, "num": b.get("num"), "x": cx, "y": cy,
                                  "w": b.get("defaultPad", {}).get("width", 0),
                                  "h": b.get("defaultPad", {}).get("height", 0)})
            close = []
            for i in range(len(abs_pads)):
                for j in range(i + 1, len(abs_pads)):
                    a, b2 = abs_pads[i], abs_pads[j]
                    if a["comp"] == b2["comp"]:
                        continue
                    gap_x = abs(a["x"] - b2["x"]) - (a["w"] + b2["w"]) / 2
                    gap_y = abs(a["y"] - b2["y"]) - (a["h"] + b2["h"]) / 2
                    gap = max(gap_x, gap_y)
                    if gap < 0.59843 * 39.37:  # 0.598mm → mil
                        close.append({"a": [a["comp"], a["num"]], "b": [b2["comp"], b2["num"]],
                                       "gap_mil": round(gap, 2)})
            receipt["spacing"] = {"component_pads": len(abs_pads), "orphans": orphans,
                                    "close_pairs": len(close), "sample": close[:6],
                                    "board": bool(board)}
            # 预览：用编辑器 API 回读的绝对坐标（comps2），不猜文件解析
            try:
                from PIL import Image, ImageDraw, ImageFont
                font = ImageFont.load_default(size=12)
                abs_api = [(pin["x"], pin["y"]) for c in comps2 for pin in c.get("pins", [])]
                receipt["preview_source"] = {"pads": len(abs_api), "source": "pcb_PrimitiveComponent 回读"}
                S = 0.36  # px per mil（2283mil → 822px 太宽；0.25 → 571px）
                S = 0.25
                W, H = 620, 700
                for side in ("front", "back"):
                    img = Image.new("RGB", (W, H), (245, 245, 240))
                    d = ImageDraw.Draw(img)
                    x0, y0 = 30, 30
                    bw, bh = 2283 * S, 2598 * S
                    d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=6,
                                         fill=(30, 90, 55), outline=(10, 10, 10), width=2)
                    out_of_board = 0
                    for x, y in abs_api:
                        px = x0 + (x if side == "front" else 2283 - x) * S
                        py = y0 + (2598 - y) * S
                        if not (x0 <= px <= x0 + bw and y0 <= py <= y0 + bh):
                            out_of_board += 1
                        d.rectangle([px - 1.5, py - 1.5, px + 1.5, py + 1.5], fill=(230, 190, 70))
                    d.text((30, H - 40),
                           f"{side.upper()} R1 58x66mm  {len(comps2)} parts / {len(abs_api)} pads"
                           f"  out-of-board={out_of_board}", fill=(20, 20, 20), font=font)
                    img.save(OUT / f"preview-{side}.png")
                receipt["previews"] = ["pcb-r1/preview-front.png", "pcb-r1/preview-back.png"]
                receipt["preview_out_of_board"] = out_of_board
            except Exception as e:
                receipt["preview_error"] = str(e)[:120]
        # DRC 分类：无连接属部分装配预期，间距违例必须为 0
        viol = verdict.get("violations") or []
        spacing = [v for v in viol if "Spacing" in str(v.get("errorType"))]
        noc = [v for v in viol if "Connection" in str(v.get("errorType"))]
        receipt["drc_breakdown"] = {"total": len(viol), "spacing": len(spacing),
                                      "no_connection": len(noc)}
        expected_pads = sum(len(d["pins"]) for d in devs.values()
                            if d["ref"] in {r["ref"] for r in fam})
        ok = (
            receipt["steps"].get("resolved") == len(fam)
            and c_json.get("comps", 0) == len(fam)
            and c_json.get("pads", 0) == expected_pads
            and not mismatch
            and receipt["steps"]["final"]["components"] == len(fam)
            and receipt["steps"]["final"]["pads"] == expected_pads
            and step_bytes > 1000
            and not bad_pos and not oob
            and (receipt.get("spacing") or {}).get("close_pairs") == 0
            and (receipt.get("spacing") or {}).get("orphans") == 0
            and receipt.get("preview_out_of_board") == 0
            and len(spacing) == 0
            and len(noc) == len(viol)  # 只允许“未布线”类违规，不得有其他规则违例
        )
        receipt["result"] = "PLACEMENT_PASS" if ok else "FAIL"
        receipt["result_scope"] = (
            "placement+net-binding only; unrouted; DRC No Connection expected"
            if ok else "failed: see steps/final and drc_breakdown")
        receipt["manufacturable"] = False
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
        if receipt.get("result") != "BLOCKED":
            # BLOCKED 时保留上一份有效登记表，绝不用空 entries 覆盖。
            receipt["registry"] = "eda/footprints/registry.json"
            (HERE / "footprints/registry.json").write_text(
                json.dumps(registry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"result": receipt["result"],
                           "family": receipt["family"]["count"],
                           "imported": receipt["steps"].get("imported", {}),
                           "mismatch": len(receipt["steps"].get("readback", {}).get("mismatch", {})),
                           "step": receipt["steps"].get("final", {}).get("step_bytes"),
                           "drc_pass": receipt["steps"].get("final", {}).get("drc", {}).get("pass")},
                          ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
