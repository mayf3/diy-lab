#!/usr/bin/env python3
"""重放 B7-D 的 PCB 写回：导入（可选）→ 板框 → 安装孔 → 61 件布局 → 读回回执。

背景：B7-D 的 `pcb-applied.json` 只有方法字符串，没有可重放代码（18 号交接报告
采纳阻塞 #2）。本脚本把同一组官方 API 调用固化为代码，并在每次执行后从 PCB
画布逐项读回，而不是只打印“已写回”。

用法（默认复用已打开的候选会话，不重复导入原理图）：

  python3 scripts/pcb_layout_apply.py --verify-only        # 只读回 + 写回执
  python3 scripts/pcb_layout_apply.py --holes --place      # 修孔 + 重放布局
  python3 scripts/pcb_layout_apply.py --fresh              # 空 PCB：import + 板框 + 孔 + 布局
  python3 scripts/pcb_layout_apply.py --drc                # 附加真实 DRC

单位：嘉立创 EDA API 的 PCB 坐标/孔径单位是 **mil**（本机 4.1.105 实测；
`pcb_PrimitivePad.create` 官方示例 hole 35 = 0.889mm、pad 80 = 2.032mm）。
布局契约 `mech/outputs/pcb-placement.json` 用局部 mm，本脚本按 1mm=39.3700787mil
双向换算，并把换算后的 mil 值写进回执，避免 B7-D 的 2.2mm→8.661mil（×10 十进制）
错误再次发生。

边界：不采购、不下单、不通电、不代签、不合并 main；不覆盖布线（本脚本不布线）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
EDA = BASE / "eda"
OUT = EDA / "formal-candidate-b6"
CLI = str(Path.home() / '.local/bin/lceda-pro')
MM_PER_MIL = 0.0254

BOARD_MM = (58.0, 66.0)
BOARD_MIL = tuple(round(v / MM_PER_MIL, 2) for v in BOARD_MM)
HOLE_MM = 2.2
PAD_MM = 4.5
HOLE_MIL = round(HOLE_MM / MM_PER_MIL, 3)
PAD_MIL = round(PAD_MM / MM_PER_MIL, 1)
MOUNT_MM = [(23.0, 63.0), (48.0, 63.0)]
# 麦克风板下声孔：端口中心由真实封装 GND 环读回；孔径按 DS-000069 最小 0.5mm
ACOUSTIC_MM = (53.781, 60.0)
ACOUSTIC_HOLE_MM = 0.5
ACOUSTIC_PAD_MM = 0.8
ACOUSTIC_HOLE_MIL = round(ACOUSTIC_HOLE_MM / MM_PER_MIL, 3)
ACOUSTIC_PAD_MIL = round(ACOUSTIC_PAD_MM / MM_PER_MIL, 3)


def mm_to_mil(v: float) -> float:
    return round(v / MM_PER_MIL, 3)


def cli(args: list[str], timeout: int = 120) -> dict:
    proc = subprocess.run([CLI, *args], capture_output=True, text=True, timeout=timeout)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"CLI 非 JSON: {proc.stdout[-400:]} / {proc.stderr[-300:]}") from exc
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:500])
    return payload


def invoke(session: str, code: str, timeout: int = 180000) -> dict:
    proc = subprocess.run(
        [CLI, "invoke", "--session", session, "--timeout", str(timeout), "--code-file", "-"],
        input=code, capture_output=True, text=True, timeout=timeout / 1000 + 30)
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"invoke 非 JSON: {proc.stdout[-400:]} / {proc.stderr[-300:]}") from exc
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:500])
    return payload.get("value")


def project_file(candidate: Path) -> Path:
    files = sorted(candidate.glob("*.eprj3"))
    if not files:
        raise SystemExit(f"候选目录没有 .eprj3: {candidate}")
    return files[0]


def find_alive(candidate: Path) -> str | None:
    target = project_file(candidate).resolve()
    for s in cli(["session", "list"])["value"]:
        if s.get("status") == "alive" and s.get("path"):
            if Path(s["path"]).resolve() == target:
                return s["sessionId"]
    return None


def open_session(candidate: Path) -> tuple[str, bool]:
    sid = find_alive(candidate)
    if sid:
        return sid, False
    payload = cli(["open", "--path", str(project_file(candidate)), "--headless", "true"])
    sid = (payload.get("value") or {}).get("sessionId")
    if not sid:
        raise RuntimeError(f"open 未返回 sessionId: {payload}")
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            info = invoke(sid, "try { const i=await eda.dmt_Project.getCurrentProjectInfo(); return i?i.uuid:null; } catch(e){ return null; }")
        except Exception:  # noqa: BLE001
            info = None
        if info:
            return sid, True
        time.sleep(2)
    raise RuntimeError(f"会话 {sid} 已建立但工程 60s 内未就绪")


def load_placements() -> list[dict]:
    plan = json.loads((BASE / "mech/outputs/pcb-placement.json").read_text(encoding="utf-8"))
    by_ref = {}
    for p in plan["placements"]:
        x = p.get("x_mil", mm_to_mil(p["x"]))
        y = p.get("z_mil", mm_to_mil(p["z"]))
        layer = 2 if p.get("side") == "bottom" else 1  # through 也按顶层记录
        by_ref[p["ref"]] = {"ref": p["ref"], "x": round(x, 3), "y": round(y, 3),
                            "rot": int(p.get("rot", 0)), "layer": layer,
                            "side": p.get("side", "top")}
    return [by_ref[k] for k in sorted(by_ref)]


JS_APPLY = r"""
const args = __ARGS__;
const sleep = (ms) => new Promise(r => setTimeout(r, ms));
const out = {pcb: null, import: null, outline: null, holes: [], placement: {items: [], missing: []}, readback: {}};
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
if (!pcbs || !pcbs.length) throw new Error('工程内没有 PCB');
const pcb = pcbs[0];
out.pcb = {uuid: pcb.uuid, name: pcb.name};
await eda.dmt_EditorControl.openDocument(pcb.uuid);
await sleep(900);

if (args.import) {
  out.import = await eda.pcb_Document.importChanges(undefined, true);
  await sleep(2500);
}

// 板框：层 11 的 POLY；存在则只读回，不存在且 --outline 才创建
let outline = null;
for (const id of await eda.pcb_PrimitivePolyline.getAllPrimitiveId()) {
  const p = await eda.pcb_PrimitivePolyline.get(id);
  if (p && p.getState_Layer() === 11) {
    outline = {id, width: p.getState_LineWidth(), source: p.getState_Polygon().getSource()};
    break;
  }
}
if (!outline && args.outline) {
  const poly = eda.pcb_MathPolygon.createPolygon(
    [0, 0, 'L', 0, args.board.h_mil, args.board.w_mil, args.board.h_mil, args.board.w_mil, 0, 0, 0]);
  const pl = await eda.pcb_PrimitivePolyline.create('', 11, poly, 3.94, false);
  outline = {id: pl.getState_PrimitiveId(), width: pl.getState_LineWidth(),
             source: pl.getState_Polygon().getSource(), created: true};
}
out.outline = outline;

// 安装孔：层 12 + 非金属化 + 坐标匹配（±2mil）；错孔只 modify，不新建
const pads = [];
for (const id of await eda.pcb_PrimitivePad.getAllPrimitiveId()) {
  const p = await eda.pcb_PrimitivePad.get(id);
  if (p) pads.push({id, p});
}
for (const plan of args.holes_plan) {
  let hit = null;
  for (const {id, p} of pads) {
    if (p.getState_Layer() === 12 && p.getState_Metallization() === false) {
      if (Math.abs(p.getState_X() - plan.x) <= 2 && Math.abs(p.getState_Y() - plan.y) <= 2) {
        hit = {id, p};
        break;
      }
    }
  }
  if (hit) {
    const h = hit.p.getState_Hole();
    const before = Array.isArray(h) ? h[1] : null;
    if (args.holes_apply && (before === null || Math.abs(before - plan.hole) > 0.01)) {
      await eda.pcb_PrimitivePad.modify(hit.id, {hole: ['ROUND', plan.hole]});
      out.holes.push({action: 'modified', id: hit.id, before, after: plan.hole});
    } else {
      out.holes.push({action: 'existing', id: hit.id, hole: before});
    }
  } else if (args.holes_apply) {
    const p = await eda.pcb_PrimitivePad.create(
      12, '', plan.x, plan.y, 0, ['ELLIPSE', plan.pad, plan.pad], '',
      ['ROUND', plan.hole], 0, 0, 0, false, 0);
    out.holes.push({action: 'created', id: p.getState_PrimitiveId(), hole: plan.hole});
  } else {
    out.holes.push({action: 'missing', plan});
  }
}

// 板下声孔：复用层 12 NPTH；单独记 kind=acoustic，避免和 M2.5 安装孔混算
for (const plan of (args.acoustic_plan || [])) {
  let hit = null;
  for (const {id, p} of pads) {
    if (p.getState_Layer() === 12 && p.getState_Metallization() === false) {
      if (Math.abs(p.getState_X() - plan.x) <= 2 && Math.abs(p.getState_Y() - plan.y) <= 2) {
        hit = {id, p};
        break;
      }
    }
  }
  if (hit) {
    const h = hit.p.getState_Hole();
    const before = Array.isArray(h) ? h[1] : null;
    if (args.holes_apply && (before === null || Math.abs(before - plan.hole) > 0.01)) {
      await eda.pcb_PrimitivePad.modify(hit.id, {hole: ['ROUND', plan.hole]});
      out.holes.push({kind: 'acoustic', action: 'modified', id: hit.id, before, after: plan.hole});
    } else {
      out.holes.push({kind: 'acoustic', action: 'existing', id: hit.id, hole: before});
    }
  } else if (args.holes_apply) {
    const p = await eda.pcb_PrimitivePad.create(
      12, '', plan.x, plan.y, 0, ['ELLIPSE', plan.pad, plan.pad], '',
      ['ROUND', plan.hole], 0, 0, 0, false, 0);
    out.holes.push({kind: 'acoustic', action: 'created', id: p.getState_PrimitiveId(), hole: plan.hole});
  } else {
    out.holes.push({kind: 'acoustic', action: 'missing', plan});
  }
}

// 布局：按位号 modify；写回前记录 before，写回后统一从画布读回
const comps = [];
for (const id of await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  if (c) comps.push({id, c, des: c.getState_Designator()});
}
for (const plan of args.placements) {
  const hit = comps.find(x => x.des === plan.ref);
  if (!hit) {
    out.placement.missing.push(plan.ref);
    continue;
  }
  const before = {x: hit.c.getState_X(), y: hit.c.getState_Y(),
                  rot: hit.c.getState_Rotation(), layer: hit.c.getState_Layer()};
  if (args.place) {
    await eda.pcb_PrimitiveComponent.modify(hit.id,
      {x: plan.x, y: plan.y, rotation: plan.rot, layer: plan.layer});
  }
  out.placement.items.push({ref: plan.ref, id: hit.id, before,
                            planned: {x: plan.x, y: plan.y, rot: plan.rot, layer: plan.layer}});
}

if (args.place) await eda.pcb_Document.save();
await sleep(600);

// 读回：全部从画布重新 get，不拿 modify 的返回值当证据
const readComps = [];
for (const id of await eda.pcb_PrimitiveComponent.getAllPrimitiveId()) {
  const c = await eda.pcb_PrimitiveComponent.get(id);
  if (c) readComps.push({id, des: c.getState_Designator(), x: c.getState_X(),
                         y: c.getState_Y(), rot: c.getState_Rotation(), layer: c.getState_Layer()});
}
const readHoles = [];
for (const id of await eda.pcb_PrimitivePad.getAllPrimitiveId()) {
  const p = await eda.pcb_PrimitivePad.get(id);
  if (p && p.getState_Layer() === 12 && p.getState_Metallization() === false) {
    readHoles.push({id, x: p.getState_X(), y: p.getState_Y(), hole: p.getState_Hole(),
                    pad: p.getState_Pad(), metal: p.getState_Metallization()});
  }
}
let readOutline = null;
for (const id of await eda.pcb_PrimitivePolyline.getAllPrimitiveId()) {
  const p = await eda.pcb_PrimitivePolyline.get(id);
  if (p && p.getState_Layer() === 11) {
    readOutline = {id, width: p.getState_LineWidth(), source: p.getState_Polygon().getSource()};
    break;
  }
}
out.readback = {components: readComps, holes: readHoles, outline: readOutline};

if (args.drc) {
  const details = await eda.pcb_Drc.check(true, false, true);
  // 官方 check(...,true) 返回“分组树”（Connection Error → 网络 → 焊盘），
  // 不是平铺列表；这里递归展平，并统一取 explanation.errData 的真实 errorType。
  const flat = [];
  const walk = (nodes) => {
    for (const n of nodes || []) {
      if (n && Array.isArray(n.list)) { walk(n.list); continue; }
      if (!n || (!n.errorType && !n.ruleName)) continue;
      const e = (n.explanation && n.explanation.errData) || {};
      flat.push({
        ruleName: n.ruleName || e.name || 'unknown',
        errorType: e.errorType || n.errorType || 'unknown',
        objType: n.errorObjType || e.obj1Type || null,
        obj1: (n.obj1 && (n.obj1.suffix || n.obj1.typeName)) || e.obj1 || n.obj1 || null,
        globalIndex: e.globalIndex || n.globalIndex || null,
        position: e.position || n.pos || null,
        net: e.net || n.net || null,
        layerIds: e.layerIds || null,
      });
    }
  };
  walk(details);
  const byRule = {}, byType = {};
  for (const it of flat) {
    byRule[it.ruleName] = (byRule[it.ruleName] || 0) + 1;
    byType[it.objType || it.errorType] = (byType[it.objType || it.errorType] || 0) + 1;
  }
  out.drc = {total: flat.length, byRule, byType, violations: flat};
}
return out;
"""


def apply(candidate: Path, *, do_import: bool, outline: bool, holes: bool,
          place: bool, drc: bool) -> dict:
    sid, opened = open_session(candidate)
    try:
        args = {
            "import": do_import,
            "outline": outline,
            "holes": holes,
            "place": place,
            "drc": drc,
            "board": {"w_mil": BOARD_MIL[0], "h_mil": BOARD_MIL[1]},
            "holes_apply": holes,
            "holes_plan": [{"x": mm_to_mil(x), "y": mm_to_mil(z),
                            "hole": HOLE_MIL, "pad": PAD_MIL} for x, z in MOUNT_MM],
            "acoustic_plan": [{"x": mm_to_mil(ACOUSTIC_MM[0]), "y": mm_to_mil(ACOUSTIC_MM[1]),
                               "hole": ACOUSTIC_HOLE_MIL, "pad": ACOUSTIC_PAD_MIL}],
            "place": place,
            "placements": load_placements(),
        }
        code = JS_APPLY.replace("__ARGS__", json.dumps(args, ensure_ascii=False))
        result = invoke(sid, code)
        result["session"] = {"id": sid, "reused": not opened}
        return result
    finally:
        if opened:
            try:
                cli(["session", "close", "--session", sid])
            except Exception:  # noqa: BLE001
                pass


def summarize(result: dict) -> tuple[dict, bool]:
    plan = load_placements()
    comps = {c["des"]: c for c in result["readback"]["components"]}
    missing = [p["ref"] for p in plan if p["ref"] not in comps]
    deviations, mismatches = [], []
    for p in plan:
        c = comps.get(p["ref"])
        if not c:
            continue
        dx, dy = abs(c["x"] - p["x"]), abs(c["y"] - p["y"])
        deviations.append(max(dx, dy))
        if dx > 0.01 or dy > 0.01 or int(c["rot"]) != p["rot"] or int(c["layer"]) != p["layer"]:
            mismatches.append({"ref": p["ref"], "planned": p,
                               "actual": {"x": c["x"], "y": c["y"], "rot": c["rot"],
                                          "layer": c["layer"]}})

    outline = result["readback"].get("outline") or {}
    src = outline.get("source") or []
    xs = [src[i] for i in range(0, len(src) - 1) if isinstance(src[i], (int, float))]
    # source 形如 [x,y,'L',x,y,...]；只取数字对
    pts = []
    i = 0
    while i + 1 < len(src):
        if isinstance(src[i], (int, float)) and isinstance(src[i + 1], (int, float)):
            pts.append((src[i], src[i + 1]))
            i += 2
        else:
            i += 1
    if pts:
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        size_mil = [round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)]
        size_mm = [round(v * MM_PER_MIL, 2) for v in size_mil]
    else:
        size_mil = size_mm = None

    read_holes = result["readback"].get("holes", [])

    def nearest_hole(ex: float, ey: float):
        if not read_holes:
            return None
        return min(read_holes, key=lambda h: abs((h.get("x") or 0) - ex) + abs((h.get("y") or 0) - ey))

    holes = []
    for mx, mz in MOUNT_MM:
        ex, ey = mm_to_mil(mx), mm_to_mil(mz)
        got = nearest_hole(ex, ey) or {}
        h = got.get("hole") or []
        holes.append({"expected_xy_mil": [ex, ey],
                      "actual_xy_mil": [got.get("x"), got.get("y")],
                      "hole_mil": h[1] if len(h) > 1 else None,
                      "hole_mm": round(h[1] * MM_PER_MIL, 3) if len(h) > 1 else None,
                      "pad": got.get("pad"), "metallization": got.get("metal")})
    aex, aey = mm_to_mil(ACOUSTIC_MM[0]), mm_to_mil(ACOUSTIC_MM[1])
    agot = nearest_hole(aex, aey) or {}
    ah = agot.get("hole") or []
    acoustic = {"expected_xy_mil": [aex, aey],
                "actual_xy_mil": [agot.get("x"), agot.get("y")],
                "hole_mil": ah[1] if len(ah) > 1 else None,
                "hole_mm": round(ah[1] * MM_PER_MIL, 3) if len(ah) > 1 else None,
                "pad": agot.get("pad"), "metallization": agot.get("metal"),
                "expected_hole_mm": ACOUSTIC_HOLE_MM}

    outline_ok = bool(size_mm and abs(size_mm[0] - BOARD_MM[0]) <= 0.02
                      and abs(size_mm[1] - BOARD_MM[1]) <= 0.02)
    mount_ok = (len(holes) == 2 and all(
        h["hole_mil"] is not None and abs(h["hole_mil"] - HOLE_MIL) <= 0.01
        and all(abs(a - b) <= 2 for a, b in zip(h["actual_xy_mil"], h["expected_xy_mil"]))
        for h in holes))
    acoustic_ok = (acoustic["hole_mil"] is not None
                   and abs(acoustic["hole_mil"] - ACOUSTIC_HOLE_MIL) <= 0.01
                   and all(abs(a - b) <= 2 for a, b in zip(acoustic["actual_xy_mil"],
                                                           acoustic["expected_xy_mil"])))
    holes_ok = mount_ok and acoustic_ok and len(read_holes) == 3
    placement_ok = not missing and not mismatches and bool(deviations) and max(deviations) <= 0.01
    summary = {
        "schema": "cbu-pcb-applied/2.0",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "candidate": str(Path(result.get("candidate", "")) or ""),
        "method": {
            "import": "pcb_Document.importChanges(undefined, true) — 官方 force=true 全量导入" if result.get("import") is not None else "not run in this replay",
            "place": "pcb_PrimitiveComponent.modify per designator (x/y/rotation/layer)",
            "outline": "pcb_PrimitivePolyline.create on layer 11 (BOARD_OUTLINE)",
            "holes": "pcb_PrimitivePad.modify/create layer 12 NPTH; units=mil (2.2mm=86.614mil; 声孔 0.5mm=19.685mil)",
        },
        "session": result.get("session"),
        "pcb": result.get("pcb"),
        "import": result.get("import"),
        "outline": {**outline, "size_mil": size_mil, "size_mm": size_mm, "ok": outline_ok},
        "mount_holes": holes,
        "acoustic_hole": acoustic,
        "placement_check": {"planned": len(plan), "found": len(plan) - len(missing),
                            "missing": missing, "max_deviation_mil": round(max(deviations), 3) if deviations else None,
                            "mismatches": mismatches, "ok": placement_ok},
        "counts": {"components": len(comps), "nets": 57,
                   "placement_plan": len(plan)},
        "holes_ok": holes_ok,
        "drc": None,
        "ok": outline_ok and holes_ok and placement_ok,
    }
    if result.get("drc"):
        d = result["drc"]
        nc = [v for v in d["violations"]
              if v.get("ruleName") == "Common" and v.get("errorType") == "No Connection"]
        spacing = [v for v in d["violations"] if v not in nc]
        known_fp = []
        if spacing and all("Slot Region" in (v.get("objType") or "") for v in spacing):
            known_fp.append({
                "rule": "copperThickness1oz / Safe Spacing",
                "count": len(spacing),
                "objects": sorted({v.get("obj1") for v in spacing if v.get("obj1")}),
                "reason": ("U5 封装自带 package port slot region 与板下 Ø0.5 NPTH 声孔重叠。"
                           "DS-000069 要求 PCB 声孔大于封装端口（0.375mm），重叠是设计意图；"
                           "slot region 是封装端口表示，不是板铜。DRC 将其按铜特征查 6mil。"),
                "action": ("制造前在封装库删除/放大该 slot region，或在 GUI DRC 中对该对象加例外；"
                           "板孔与端口同心已由 53.781,60 几何读回确认。不把此条当作 DRC PASS。"),
            })
        summary["drc"] = {"state": "failed" if d["total"] else "pass",
                          "totalCount": d["total"], "byRule": d["byRule"],
                          "byType": d["byType"],
                          "no_connection": len(nc), "spacing_errors": len(spacing),
                          "known_false_positives": known_fp,
                          "interpretation": ("No Connection 为未布线；出制造回执前必须清零。"
                                             "2 条 slot-region spacing 是 U5 封装端口与板孔的已知伪冲突，"
                                             "不改变 0.5mm 板孔；制造前需库/GUI 例外。")}
        (OUT / "pcb-drc.json").write_text(json.dumps({
            "schema": "cbu-pcb-drc/1.1",
            "generated_at": summary["generated_at"],
            "candidate": summary["candidate"],
            "method": "pcb_Drc.check(true,false,true) via LCEDA-Pro CLI session",
            "state": summary["drc"]["state"],
            "totalCount": d["total"],
            "byRule": d["byRule"],
            "byType": d["byType"],
            "no_connection": len(nc),
            "spacing_errors": len(spacing),
            "known_false_positives": known_fp,
            "violations": d["violations"],
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return summary, summary["ok"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", type=Path, default=None)
    ap.add_argument("--fresh", action="store_true", help="import + outline + holes + place")
    ap.add_argument("--import", dest="do_import", action="store_true")
    ap.add_argument("--outline", action="store_true")
    ap.add_argument("--holes", action="store_true")
    ap.add_argument("--place", action="store_true")
    ap.add_argument("--drc", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    args = ap.parse_args()

    candidate = args.candidate or Path(
        json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))["candidate"])
    do_import = args.do_import or args.fresh
    outline = args.outline or args.fresh
    holes = args.holes or args.fresh
    place = args.place or args.fresh
    if args.verify_only:
        do_import = outline = holes = place = False

    result = apply(candidate, do_import=do_import, outline=outline,
                   holes=holes, place=place, drc=args.drc)
    result["candidate"] = str(candidate)
    summary, ok = summarize(result)
    # 保留原始读回，便于审计；不把 300 个焊盘塞进主回执
    summary["readback"] = {
        "components": result["readback"]["components"],
        "mount_holes": result["readback"]["holes"],
        "outline": result["readback"]["outline"],
    }
    (OUT / "pcb-applied.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: summary[k] for k in
                      ("outline", "mount_holes", "acoustic_hole", "placement_check", "counts", "holes_ok", "ok")},
                     ensure_ascii=False, indent=1)[:4000])
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
