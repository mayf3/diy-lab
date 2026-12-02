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

V05 = "--v05" in sys.argv
OUT = HERE / ("pcb-r1-v05" if V05 else "pcb-r1")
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
           and not r["identity"].startswith("pcb_feature")]
    seen, out = set(), []
    for r in fam:
        if r["ref"] not in seen:
            seen.add(r["ref"]); out.append(r)
    return out


def main() -> int:
    OUT.mkdir(exist_ok=True)
    (HERE / "footprints/sources").mkdir(parents=True, exist_ok=True)
    model_path = HERE / ("v05/netlist.json" if V05 else "netlist.json")
    model = json.loads(model_path.read_text(encoding="utf-8"))
    devs = {d["ref"]: d for d in model["devices"]}
    fam = pick_family()
    _m = json.loads((HERE / "selection-matrix.json").read_text(encoding="utf-8"))
    pad_maps = {r["ref"]: (r.get("pad_map") or {}) for r in _m["rows"]}
    receipt: dict = {"schema": "cbu-pcb-r1/1.1" if V05 else "cbu-pcb-r1/1.0",
                      "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "inputs": {"model_sha256": sha_file(model_path),
                                  "model": str(model_path.relative_to(HERE)),
                                  "selection_matrix_sha256": sha_file(HERE / "selection-matrix.json")},
                      "family": {"count": len(fam), "refs": [r["ref"] for r in fam]},
                      "steps": {}, "result": "FAIL"}
    registry: dict = {"schema": "cbu-footprint-registry/1.0", "date": "2026-12-01",
                       "library": "嘉立创 EDA 系统库（pro-api 0.3.78）", "entries": {}}
    tmp = Path(tempfile.mkdtemp(prefix="cbu_r1_"))
    session = None
    try:
        proj, uuids = EDA.create_project(tmp / "CB-R1",
                                          "ChristmasBuddy-R1-v05" if V05 else "ChristmasBuddy-R1",
                                          "PCB R1 v0.5 候选（默认静音 R_G 上拉）" if V05
                                          else "PCB R1 官方库器件+网络")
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
        missing = [c for c in cids if c not in by_c]
        if missing:
            receipt["steps"]["missing_devices"] = missing
        placed = []
        for i, row in enumerate(fam):
            ref, c = row["ref"], row["c_number"]
            dev = by_c.get(c)
            if not dev:
                continue
            src_path = HERE / "footprints/sources" / f"{c}-footprint.txt"
            if src_path.exists():
                fp_src = src_path.read_text(encoding="utf-8")   # 证据稳定：已存档不重取
            else:
                fp_src = FP.fetch_footprint_source(session, dev["footprintUuid"], syslib)
                src_path.write_text(fp_src, encoding="utf-8")
            fp_sha = hashlib.sha256(fp_src.encode("utf-8")).hexdigest()
            props = dev.get("otherProperty") or {}
            registry["entries"][ref] = {
                "ref": ref, "c_number": c, "mpn": props.get("Manufacturer Part"),
                "manufacturer": props.get("Manufacturer"), "package": row["package"],
                "device_uuid": dev["uuid"], "symbol_uuid": dev.get("symbolUuid"),
                "footprint_uuid": dev.get("footprintUuid"),
                "model3d": (dev.get("model3D") or {}).get("name"),
                "datasheet": props.get("Datasheet"),
                "footprint_source_sha256": fp_sha,
                "source": "JLCEDA system library", "retrieved": "2026-12-01",
                "readback": None,
            }
            placed.append((row, dev))
        receipt["steps"]["resolved"] = len(placed)
        # 3-4. 放置 + 网络旗标（一个 invoke 内批量执行）
        ops = []
        for i, (row, dev) in enumerate(placed):
            col, rown = i % 8, i // 8
            x, y = 400 + col * 520, 400 + rown * 460
            pm = pad_maps.get(row["ref"], {})
            pins_phys = {}
            for k, pd in devs[row["ref"]]["pins"].items():
                phys = pm.get(k) or pd.get("pin")
                for one in (phys if isinstance(phys, list) else [phys]):
                    pins_phys[str(one)] = pd.get("net")
            ops.append({"ref": row["ref"], "dev": {"libraryUuid": syslib, "uuid": dev["uuid"]},
                        "x": x, "y": y, "pins": pins_phys})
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
let flags = 0, errs = [], bindings = {{}};
for (const p of plan) {{
  const c = byPid[pids[p.ref]];
  if (!c) {{ errs.push(p.ref + ": no comp"); continue; }}
  const pins = await c.getAllPins();
  for (const pin of pins) {{
    const num = String(pin.getState_PinNumber ? pin.getState_PinNumber() : pin.getState_Num());
    const pname = String((pin.getState_PinName && pin.getState_PinName()) || "");
    let want = p.pins[num];
    if (!want && pname) want = p.pins[pname];
    if (!want) continue;
    if (!bindings[p.ref]) bindings[p.ref] = {{}};
    const bkey = pname || num;
    if (!bindings[p.ref][bkey]) bindings[p.ref][bkey] = [];
    bindings[p.ref][bkey].push(num);
    const kind = (want === "GND") ? "Ground" : "Power";
    try {{
      await eda.sch_PrimitiveComponent.createNetFlag(kind, want,
          pin.getState_X(), pin.getState_Y());
      flags++;
    }} catch (e) {{ errs.push(p.ref + "." + num + ": " + String(e)); }}
  }}
}}
return JSON.stringify({{flags: flags, errs: errs.slice(0, 8), bindings: bindings}});'''
        r = EDA.invoke(session, flag_code, timeout_ms=180000, proc_timeout=240)
        flag_out = json.loads(r["value"]) if r.get("value") else {}
        name_bindings = flag_out.pop("bindings", {}) if isinstance(flag_out, dict) else {}
        receipt["steps"]["net_flags"] = flag_out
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
            pm = pad_maps.get(ref, {})
            nb = name_bindings.get(ref, {})
            want, unresolved = {}, []
            for k, pd in d["pins"].items():
                phys = pm.get(k) or nb.get(k) or nb.get(str(k))
                if phys is None:
                    unresolved.append(f"{ref}.{k}")
                    continue
                for one in (phys if isinstance(phys, list) else [phys]):
                    want[str(one)] = pd.get("net")
            if unresolved:
                receipt.setdefault("unresolved_pins", []).extend(unresolved)
            got = exp[ref]
            bad = {p: {"model": want[p], "pcb": got.get(p)}
                   for p in sorted(want) if want[p] != got.get(p)}
            extra_nets = {p: got[p] for p in sorted(got)
                          if p not in want and got[p]}
            if bad:
                mismatch[ref] = bad
            if extra_nets:
                receipt.setdefault("unexpected_pad_nets", {}).setdefault(ref, extra_nets)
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
        # 基于真实焊盘包围盒的货架布局（大件先放，行内从左到右）
        family_refs = {r["ref"] for r in fam}
        supply = [c for c in comps if c.get("designator") in family_refs]
        items = []
        for c in supply:
            xs = [pin["x"] for pin in c.get("pins", []) if pin.get("x") is not None]
            ys = [pin["y"] for pin in c.get("pins", []) if pin.get("y") is not None]
            if not xs:
                continue
            w = max(80, max(xs) - min(xs) + 80)
            h = max(60, max(ys) - min(ys) + 60)
            items.append({"pid": c["primitiveId"], "ref": c["designator"],
                          "ox": c["x"] - min(xs), "oy": c["y"] - min(ys),
                          "w": w, "h": h})
        # 网络感知排序：按 2-4 脚网络做贪心聚类，同簇相邻，减少走线跨度
        refs = [it["ref"] for it in items]
        adj = {r: set() for r in refs}
        for d in devs.values():
            if d["ref"] not in adj:
                continue
            nets = {pd.get("net") for pd in d["pins"].values()}
            for other in devs.values():
                if other["ref"] == d["ref"] or other["ref"] not in adj:
                    continue
                onets = {pd.get("net") for pd in other["pins"].values()}
                shared = {n for n in nets & onets if n and n not in ("GND", "3V3_MCU", "5V_MAIN", "5V_LED")}
                if shared:
                    adj[d["ref"]].add(other["ref"]); adj[other["ref"]].add(d["ref"])
        by_ref = {it["ref"]: it for it in items}
        seen, clusters = set(), []
        for start in sorted(refs, key=lambda r: len(adj[r]), reverse=True):
            if start in seen:
                continue
            stack, comp = [start], []
            seen.add(start)
            while stack and len(comp) < 10:
                cur = stack.pop(0); comp.append(cur)
                for nb in sorted(adj[cur], key=lambda r: len(adj[r]), reverse=True):
                    if nb not in seen and len(comp) + len(stack) < 10:
                        seen.add(nb); stack.append(nb)
            clusters.append(comp)
        clusters.sort(key=lambda c: max((by_ref[r]["w"] * by_ref[r]["h"] for r in c), default=0),
                      reverse=True)
        # 板内安全区/安装孔禁布区（mil）：板 0..2283 x 0..2598，孔心同 NPTH
        BOARD_W, BOARD_H = 2283.0, 2598.0
        X0, Y0, X_MAX = 150.0, 150.0, 2100.0
        GAP = 40.0
        HOLE_KEEPOUT = 120.0
        holes = [(216.5, 216.5), (2066.9, 216.5), (216.5, 2381.9), (2066.9, 2381.9)]
        keepouts = [(hx - HOLE_KEEPOUT, hy - HOLE_KEEPOUT,
                     hx + HOLE_KEEPOUT, hy + HOLE_KEEPOUT) for hx, hy in holes]

        def first_keepout_hit(x1, y1, x2, y2):
            for k in keepouts:
                if x1 < k[2] and x2 > k[0] and y1 < k[3] and y2 > k[1]:
                    return k
            return None

        ordered = []
        for c in clusters:
            # 簇内按高度降序：压低货架行高，避免 58 器件时溢出板框
            ordered.extend(sorted(c, key=lambda r: by_ref[r]["h"], reverse=True))
        items = [by_ref[r] for r in ordered]
        plan = []
        x, y, row_h = X0, Y0, 0.0
        for it in items:
            w, h = it["w"], it["h"]
            for _ in range(16):
                if x + w > X_MAX:
                    x, y, row_h = X0, y + row_h + GAP, 0.0
                hit = first_keepout_hit(x, y, x + w, y + h)
                if not hit:
                    break
                # 左侧安装孔：右移避开；右侧安装孔：换行
                if hit[2] <= BOARD_W / 2 and hit[2] + GAP + w <= X_MAX:
                    x = hit[2] + GAP
                else:
                    x, y, row_h = X0, y + row_h + GAP, 0.0
            if y + h > BOARD_H - 50:
                raise RuntimeError(
                    f"布局溢出：{it['ref']} 需要 y+h={y + h:.0f} > {BOARD_H - 50:.0f}")
            plan.append({"pid": it["pid"], "ref": it["ref"],
                         "x": round(x + it["ox"]), "y": round(y + it["oy"]),
                         "rect": [round(x), round(y), round(x + w), round(y + h)]})
            x += w + GAP
            row_h = max(row_h, h)
        receipt["steps"]["layout_plan"] = {
            "board_mil": [BOARD_W, BOARD_H], "safe_origin": [X0, Y0],
            "x_max": X_MAX, "gap_mil": GAP, "hole_keepout_mil": HOLE_KEEPOUT,
            "components": len(plan),
            "max_rect_y": max(p["rect"][3] for p in plan),
            "plan": plan,
        }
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

        def comp_pad_bbox(c):
            xs = [p["x"] for p in c.get("pins", [])]
            ys = [p["y"] for p in c.get("pins", [])]
            return (min(xs), min(ys), max(xs), max(ys)) if xs else None

        pad_oob, hole_hits = {}, {}
        for c in moved:
            bb = comp_pad_bbox(c)
            if not bb:
                continue
            if bb[0] < 20 or bb[1] < 20 or bb[2] > BOARD_W - 20 or bb[3] > BOARD_H - 20:
                pad_oob[c["designator"]] = {"bbox": [round(v, 1) for v in bb]}
            for hx, hy in holes:
                if bb[0] - 40 <= hx <= bb[2] + 40 and bb[1] - 40 <= hy <= bb[3] + 40:
                    hole_hits.setdefault(c["designator"], []).append([hx, hy])
        receipt["steps"]["layout_positions"] = {
            "checked": len(pos_check), "bad": bad_pos,
            "out_of_board": pad_oob, "pad_out_of_board": pad_oob,
            "mounting_hole_hits": hole_hits,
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
        try:
            shot = FP.capture_png(session, OUT / "PCB-r1-render.png")
        except Exception as e:
            shot = 0
            receipt["steps"]["render_error"] = str(e)[:150]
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
            move_plan, skipped_moves = [], []
            seen = set()
            for v in sp:
                for key in ("obj1", "obj2"):
                    owner = pad_owner.get(v.get(key))
                    if owner and owner[1] not in seen:
                        seen.add(owner[1])
                        c = next((cc for cc in comps2
                                  if cc["primitiveId"] == owner[1]), None)
                        if not c:
                            continue
                        bb = comp_pad_bbox(c)
                        chosen = None
                        if bb:
                            for dx, dy in ((60, 0), (-60, 0), (0, 60), (0, -60),
                                           (120, 0), (-120, 0), (0, 120), (0, -120)):
                                nb = (bb[0] + dx, bb[1] + dy, bb[2] + dx, bb[3] + dy)
                                if nb[0] < 20 or nb[1] < 20 or nb[2] > BOARD_W - 20 \
                                        or nb[3] > BOARD_H - 20:
                                    continue
                                if any(nb[0] - 40 <= hx <= nb[2] + 40
                                       and nb[1] - 40 <= hy <= nb[3] + 40
                                       for hx, hy in holes):
                                    continue
                                chosen = (dx, dy); break
                        if chosen:
                            move_plan.append({"pid": owner[1], "ref": owner[0],
                                              "dx": chosen[0], "dy": chosen[1]})
                        else:
                            skipped_moves.append({"ref": owner[0],
                                                  "reason": "no_in_board_nudge"})
            if not move_plan:
                spacing_fixes.append({"moved": 0, "refs": [],
                                      "skipped": skipped_moves,
                                      "violations_before": len(sp)})
                break
            # 板内微移，禁止 +400mil 盲移导致出板
            js = json.dumps(move_plan)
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
                                   "skipped": skipped_moves,
                                   "violations_before": len(sp)})
            FP.save(session); time.sleep(1)
            comps2 = FP.read_components(session)
            verdict = run_drc()
        receipt["steps"]["spacing_fixes"] = spacing_fixes
        receipt["steps"]["final"] = {
            "components": len(comps2), "pads": sum(len(c.get("pins", [])) for c in comps2),
            "step_bytes": step_bytes, "step_variant": step_variant,
            "render_bytes": shot, "drc": verdict,
        }
        FP.save(session)
        # ---- 官方自动布线（可选 --route；作业模型，6 分钟上限）----
        route_requested = "--route" in sys.argv
        if route_requested:
            lines_before = EDA.invoke(session,
                'const l = await eda.pcb_PrimitiveLine.getAll(); return l.length;')
            try:
                job = EDA.invoke(session, 'const j = await eda.pcb_Document.startAutoRouting();'
                                          ' return JSON.stringify(j);',
                                 timeout_ms=120000, proc_timeout=180)
                job_id = json.loads(job.get("value") or "{}").get("jobId")
                state, progress, last, waited = "unknown", 0, None, 0
                while job_id and waited < 360:
                    time.sleep(6); waited += 6
                    st = EDA.invoke(session,
                        f'const s = await eda.pcb_Document.getAutoJobStatus("{job_id}");'
                        ' return JSON.stringify(s);')
                    try:
                        last = json.loads(st.get("value") or "{}")
                    except Exception:
                        last = {}
                    state = str(last.get("state", "unknown"))
                    progress = last.get("progress", 0)
                    if state in ("completed", "failed", "canceled"):
                        break
                if state != "completed" and job_id:
                    EDA.invoke(session, f'return await eda.pcb_Document.cancelAutoJob("{job_id}");')
                lines_after = EDA.invoke(session,
                    'const l = await eda.pcb_PrimitiveLine.getAll(); return l.length;')
                vias = EDA.invoke(session,
                    'const v = await eda.pcb_PrimitiveVia.getAll(); return v.length;')
                FP.save(session)
                routed_drc = run_drc()
                routed_step, routed_variant = FP.export_step(session, OUT / "PCB-r1-routed.step")
                receipt["routing"] = {
                    "requested": True, "job_id": job_id, "state": state,
                    "progress": progress, "waited_s": waited,
                    "error": (last or {}).get("error"),
                    "lines_before": lines_before.get("value"),
                    "lines_after": lines_after.get("value"),
                    "vias": vias.get("value"),
                    "drc_after": routed_drc,
                    "drc_after_breakdown": {
                        "total": len(routed_drc.get("violations") or []),
                        "spacing": len([v for v in (routed_drc.get("violations") or [])
                                          if "Spacing" in str(v.get("errorType"))]),
                        "no_connection": len([v for v in (routed_drc.get("violations") or [])
                                               if "Connection" in str(v.get("errorType"))])},
                    "step_bytes": routed_step, "step_variant": routed_variant,
                }
            except Exception as e:
                receipt["routing"] = {"requested": True, "error": str(e)[:300]}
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
            try:
                snap = EDA.snapshot(tmp / "CB-R1", OUT / "project-snapshot-r1.zip")
                receipt["snapshot"] = {"path": f"eda/{OUT.name}/project-snapshot-r1.zip",
                                        "entries": len(snap["entries"]),
                                        "bytes": snap["total_bytes"]}
            except Exception as e:
                receipt["snapshot_error"] = str(e)[:160]
            if "--route" in sys.argv:
                (OUT / "PCB-r1-routed.epcb2").write_bytes(final_file.read_bytes())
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
        unresolved = receipt.get("unresolved_pins", [])
        unexpected = receipt.get("unexpected_pad_nets", {})
        lay_pos = receipt.get("steps", {}).get("layout_positions", {})
        placement_ok = (not lay_pos.get("pad_out_of_board")
                        and not lay_pos.get("mounting_hole_hits")
                        and receipt.get("preview_out_of_board") == 0)
        ok = (c_json.get("comps", 0) == len(fam) and not mismatch
              and not unresolved and not unexpected and step_bytes > 1000
              and len(spacing) == 0 and placement_ok)
        receipt["placement_pass"] = bool(placement_ok)
        receipt["manufacturable"] = False
        receipt["result_scope"] = ("placement+net-binding only; routing not complete; "
                                   "U1/S1/S2 not in PCB; not manufacturable")
        receipt["result"] = "PLACEMENT_PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        receipt["registry"] = "eda/footprints/registry.json"
        (OUT / "receipt.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8")
        (HERE / ("footprints/registry-v05.json" if V05 else "footprints/registry.json")).write_text(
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
