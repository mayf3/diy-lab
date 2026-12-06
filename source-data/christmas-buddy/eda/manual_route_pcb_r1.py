#!/usr/bin/env python3
"""R1 手工布线试点：按网络 MST 边做 L 形走线，几何避让 + 逐段检查 + DRC 复验。

范围与边界：
- 只对“两端都已放置、走线长度 ≤800mil、L 路径无碰撞”的网络布线段；
- 障碍 = 其他器件焊盘包围盒（膨胀 40mil）+ 4×NPTH + 已布线段；线宽 10mil，间距要求 8mil；
- 布线后 DRC：若出现 spacing 违例则**删除本次所有线段**并保存干净板（不留违规几何）；
- 输出 eda/pcb-r1/manual-routing-receipt.json；成功时另存 PCB-r1-manual-routed.epcb2/.step。
- 不宣称完整布线/电气/EMC/可制造性；这是局部关键网络的真实走线试点。
运行：python3 source-data/christmas-buddy/eda/manual_route_pcb_r1.py
"""
from __future__ import annotations

import heapq
import json
import math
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
SNAP = OUT / "project-snapshot-r1.zip"
RECEIPT = OUT / "manual-routing-receipt.json"
W = 10            # mil
CLEAR = 8         # mil
SAFE_MARGIN = 40  # 障碍膨胀


def seg_rect_hit(x1, y1, x2, y2, rect) -> bool:
    """轴对齐线段与矩形（已含间隙）相交检测。"""
    rx1, ry1, rx2, ry2 = rect
    if abs(y1 - y2) < 1e-6:            # 水平
        y = y1
        if not (ry1 <= y <= ry2):
            return False
        lo, hi = sorted((x1, x2))
        return lo <= rx2 and hi >= rx1
    if abs(x1 - x2) < 1e-6:            # 垂直
        x = x1
        if not (rx1 <= x <= rx2):
            return False
        lo, hi = sorted((y1, y2))
        return lo <= ry2 and hi >= ry1
    return False


def seg_seg_hit(a, b, gap) -> bool:
    """轴对齐线段间最小距离 < gap（只处理水平/垂直）。"""
    x1, y1, x2, y2 = a
    x3, y3, x4, y4 = b
    a_h = abs(y1 - y2) < 1e-6
    b_h = abs(y3 - y4) < 1e-6
    if a_h and b_h:
        if abs(y1 - y3) >= gap:
            return False
        lo1, hi1 = sorted((x1, x2))
        lo2, hi2 = sorted((x3, x4))
        return lo1 < hi2 + gap and lo2 < hi1 + gap
    if (not a_h) and (not b_h):
        if abs(x1 - x3) >= gap:
            return False
        lo1, hi1 = sorted((y1, y2))
        lo2, hi2 = sorted((y3, y4))
        return lo1 < hi2 + gap and lo2 < hi1 + gap
    if a_h and not b_h:
        xh, yh = x3, y1
        x1s, x2s = sorted((x1, x2))
        y3s, y4s = sorted((y3, y4))
        return x1s - gap <= xh <= x2s + gap and y3s - gap <= yh <= y4s + gap
    if (not a_h) and b_h:
        return seg_seg_hit(b, a, gap)
    return False


def plan_path(p, q, obstacles, traces, net=None):
    """尝试两种 L 形路径，返回可行线段列表或 None。"""
    (x1, y1), (x2, y2) = p, q
    candidates = [[(x1, y1, x2, y1), (x2, y1, x2, y2)],
                  [(x1, y1, x1, y2), (x1, y2, x2, y2)]]
    for frac in (0.25, 0.5, 0.75):
        xm = x1 + (x2 - x1) * frac
        candidates.append([(x1, y1, xm, y1), (xm, y1, xm, y2), (xm, y2, x2, y2)])
    for frac in (0.25, 0.5, 0.75):
        ym = y1 + (y2 - y1) * frac
        candidates.append([(x1, y1, x1, ym), (x1, ym, x2, ym), (x2, ym, x2, y2)])
    for path in candidates:
        ok = True
        for s in path:
            if s[0] == s[2] and s[1] == s[3]:
                continue
            for rect in obstacles:
                if seg_rect_hit(*s, rect):
                    ok = False; break
            if not ok:
                break
            for t in traces:
                # 同网络走线允许接触/交叉（电气上等价），仍避让异网络走线
                tnet = t[4] if len(t) > 4 else None
                if net is not None and tnet == net:
                    continue
                if seg_seg_hit(s, t[:4], W + 24):
                    ok = False; break
            if not ok:
                break
        if ok:
            return path
    return None


BOARD_W, BOARD_H = 2283.0, 2598.0
GRID = 5.0
GRID_NX = int(BOARD_W / GRID) + 1
GRID_NY = int(BOARD_H / GRID) + 1


def _raster_rect(blocked, rect):
    x1, y1, x2, y2 = rect
    ix1 = max(0, int(math.floor(x1 / GRID)))
    ix2 = min(GRID_NX - 1, int(math.ceil(x2 / GRID)))
    iy1 = max(0, int(math.floor(y1 / GRID)))
    iy2 = min(GRID_NY - 1, int(math.ceil(y2 / GRID)))
    for iy in range(iy1, iy2 + 1):
        base = iy * GRID_NX
        for ix in range(ix1, ix2 + 1):
            blocked[base + ix] = 1


def build_base_grid(net, pad_rects, hole_rects):
    """每个网络一张基础禁布网格：异网络焊盘 + NPTH + 板边。"""
    blocked = bytearray(GRID_NX * GRID_NY)
    for rect, ref, num, pnet in pad_rects:
        if pnet != net:
            _raster_rect(blocked, rect)
    for rect in hole_rects:
        _raster_rect(blocked, rect)
    _raster_rect(blocked, (-1, -1, 20, BOARD_H + 1))
    _raster_rect(blocked, (BOARD_W - 20, -1, BOARD_W + 1, BOARD_H + 1))
    _raster_rect(blocked, (-1, -1, BOARD_W + 1, 20))
    _raster_rect(blocked, (-1, BOARD_H - 20, BOARD_W + 1, BOARD_H + 1))
    return blocked


def plan_path_astar(p, q, net, base_blocked, traces):
    """5mil 网格 A* 兜底；同网络焊盘/走线可接触，异网络按 34mil 走廊阻挡。"""
    blocked = bytearray(base_blocked)
    for t in traces:
        tnet = t[4] if len(t) > 4 else None
        if tnet == net:
            continue
        sx1, sy1, sx2, sy2 = t[:4]
        pad = W + 24
        _raster_rect(blocked, (min(sx1, sx2) - pad, min(sy1, sy2) - pad,
                               max(sx1, sx2) + pad, max(sy1, sy2) + pad))
    sx = max(0, min(GRID_NX - 1, int(round(p[0] / GRID))))
    sy = max(0, min(GRID_NY - 1, int(round(p[1] / GRID))))
    gx = max(0, min(GRID_NX - 1, int(round(q[0] / GRID))))
    gy = max(0, min(GRID_NY - 1, int(round(q[1] / GRID))))
    if blocked[sy * GRID_NX + sx]:
        blocked[sy * GRID_NX + sx] = 0
    if blocked[gy * GRID_NX + gx]:
        blocked[gy * GRID_NX + gx] = 0
    start, goal = sy * GRID_NX + sx, gy * GRID_NX + gx
    openh = [(abs(sx - gx) + abs(sy - gy), 0, sx, sy)]
    gscore = {start: 0}
    came = {}
    while openh:
        _, g, x, y = heapq.heappop(openh)
        idx = y * GRID_NX + x
        if idx == goal:
            break
        if g != gscore.get(idx):
            continue
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if not (0 <= nx < GRID_NX and 0 <= ny < GRID_NY):
                continue
            nidx = ny * GRID_NX + nx
            if blocked[nidx]:
                continue
            ng = g + 1
            if ng < gscore.get(nidx, 1 << 30):
                gscore[nidx] = ng
                came[nidx] = idx
                heapq.heappush(openh, (ng + abs(nx - gx) + abs(ny - gy), ng, nx, ny))
    if goal not in gscore:
        return None
    cells = [goal]
    while cells[-1] != start:
        cells.append(came[cells[-1]])
    cells.reverse()
    pts = [((idx % GRID_NX) * GRID, (idx // GRID_NX) * GRID) for idx in cells]
    merged = [pts[0]]
    for pt in pts[1:]:
        if pt == merged[-1]:
            continue
        if len(merged) >= 2:
            a, b = merged[-2], merged[-1]
            if (a[0] == b[0] == pt[0]) or (a[1] == b[1] == pt[1]):
                merged[-1] = pt
                continue
        merged.append(pt)
    if len(merged) < 2:
        return None
    return [(merged[i][0], merged[i][1], merged[i + 1][0], merged[i + 1][1])
            for i in range(len(merged) - 1)]


def pad_dimensions(pin):
    """从 API 回读的 pad 定义取物理宽高（mil）；未知时退回 56×56 保守值。"""
    pad = pin.get("pad")
    if isinstance(pad, (list, tuple)) and len(pad) >= 3:
        shape = str(pad[0]).upper()
        try:
            w, h = float(pad[1]), float(pad[2])
        except (TypeError, ValueError):
            return 56.0, 56.0
        if shape in ("CIRCLE", "ROUND"):
            return w, w
        if w > 0 and h > 0:
            return w, h
    return 56.0, 56.0


def main() -> int:
    receipt = {"schema": "cbu-pcb-manual-routing/1.0",
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "input": "eda/pcb-r1/project-snapshot-r1.zip",
                "rules": {"trace_width_mil": W, "clearance_mil": CLEAR,
                           "obstacle_margin_mil": SAFE_MARGIN, "max_net_span_mil": 1200},
                "result": "FAIL"}
    tmp = Path(tempfile.mkdtemp(prefix="cbu_mroute_"))
    session = None
    try:
        d = EDA.restore_snapshot(SNAP, tmp)
        proj = next(d.glob("*.eprj3"))
        idx = json.loads(proj.read_text(encoding="utf-8"))
        # 找含器件的 PCB（按索引 uuid + 文件）
        import re
        best = None
        for uuid, meta in (idx.get("profile", {}).get("pcbs") or {}).items():
            f = d / "pcb" / f"{meta.get('title', 'PCB')}.epcb2"
            if f.exists() and len(re.findall(r'"type"\s*:\s*"COMPONENT"', f.read_text(encoding="utf-8"))):
                best = (f, uuid); break
        pcb_uuid = best[1]
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        op = EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        tab = op.get("value") or pcb_uuid
        EDA.invoke(session, f'try {{ await eda.dmt_EditorControl.activateDocument("{tab}"); return 1; }}'
                            ' catch(e){ return 0; }')
        time.sleep(3)
        comps = FP.read_components(session)
        receipt["components"] = len(comps)
        receipt["pad_size_source"] = "pcb_PrimitiveComponent 回读 pad 定义"
        pads = []
        pad_rects = []
        for c in comps:
            for p in c["pins"]:
                pads.append({"ref": c["designator"], "num": p["num"], "net": p.get("net") or "",
                              "x": p["x"], "y": p["y"]})
                pw, ph = pad_dimensions(p)
                hw = max(28.0, pw / 2 + 13.0)
                hh = max(28.0, ph / 2 + 13.0)
                pad_rects.append(((p["x"] - hw, p["y"] - hh, p["x"] + hw, p["y"] + hh),
                                   c["designator"], p["num"], p.get("net") or ""))
        # NPTH 障碍（0.1mil → mil）
        hole_rects = []
        for f in d.rglob("pcb/*.epcb2"):
            for line in f.read_text(encoding="utf-8").splitlines():
                if '"type": "PAD"' in line.replace("||", "").replace('"type":"PAD"', '"type": "PAD"') \
                        and '"layerId": 12' in line:
                    try:
                        b = json.loads(line.split("||", 1)[1].rstrip("|"))
                        cx, cy = b["centerX"] * 0.1, b["centerY"] * 0.1
                        r = b["hole"]["width"] * 0.1 / 2 + W + CLEAR
                        hole_rects.append((cx - r, cy - r, cx + r, cy + r))
                    except Exception:
                        continue
        # 所有焊盘都是障碍（端点焊盘在布线时按 ref/num 排除）
        pads = [p for p in pads if p["net"]]
        nets: dict[str, list] = {}
        for p in pads:
            nets.setdefault(p["net"], []).append(p)
        routed, skipped, traces = [], [], []
        base_grids: dict[str, bytearray] = {}
        def bbox_for(ends):
            xs = [p["x"] for p in pads if any(p["ref"] == r and p["num"] == n for r, n in ends)]
            return None
        # 每网络：最短边优先的 Kruskal 森林；同网络焊盘不作为障碍
        for net, plist in sorted(nets.items()):
            if net == "GND":
                skipped.append({"net": net, "reason": "ground_plane_deferred"})
                continue
            if len(plist) < 2 or len(plist) > 12:
                skipped.append({"net": net, "reason": f"pads={len(plist)}"})
                continue
            pairs = []
            for i in range(len(plist)):
                for j in range(i + 1, len(plist)):
                    a, b = plist[i], plist[j]
                    span = abs(a["x"] - b["x"]) + abs(a["y"] - b["y"])
                    pairs.append((span, i, j))
            pairs.sort(key=lambda t: t[0])
            parent = list(range(len(plist)))

            def find(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i

            for span, ia, ib in pairs:
                a, b = plist[ia], plist[ib]
                if span > 1200:
                    skipped.append({"net": net, "reason": f"span={span}"})
                    continue
                if find(ia) == find(ib):
                    continue
                # 障碍：其他网络焊盘 + NPTH（同网络焊盘允许直接接触）
                obs = [r for r, ref, num, pnet in pad_rects if pnet != net]
                obs += hole_rects
                path = plan_path((a["x"], a["y"]), (b["x"], b["y"]), obs, traces, net)
                if not path:
                    base = base_grids.get(net)
                    if base is None:
                        base = build_base_grid(net, pad_rects, hole_rects)
                        base_grids[net] = base
                    path = plan_path_astar((a["x"], a["y"]), (b["x"], b["y"]),
                                           net, base, traces)
                if not path:
                    skipped.append({"net": net, "reason": f"blocked {a['ref']}.{a['num']}->{b['ref']}.{b['num']}"})
                    continue
                parent[find(ia)] = find(ib)
                for s in path:
                    traces.append((*s, net))
                routed.append({"net": net, "from": f"{a['ref']}.{a['num']}", "to": f"{b['ref']}.{b['num']}",
                                "path": path, "span": span})
        # 创建线段
        created = []
        if routed:
            segs = []
            for r in routed:
                for s in r["path"]:
                    if not (s[0] == s[2] and s[1] == s[3]):
                        segs.append({"net": r["net"], "s": s})
            js = json.dumps(segs)
            cr = EDA.invoke(session, f'''
const segs = {js};
const ids = [];
for (const item of segs) {{
  const s = item.s;
  const l = await eda.pcb_PrimitiveLine.create(item.net, 1, s[0], s[1], s[2], s[3], {W}, false);
  ids.push(l ? l.getState_PrimitiveId() : null);
}}
return JSON.stringify(ids);''', timeout_ms=180000, proc_timeout=240)
            created = json.loads(cr.get("value") or "[]") if cr.get("ok") else []
        time.sleep(2)
        EDA.invoke(session, 'return await eda.pcb_Document.save();')
        time.sleep(1)
        drc = EDA.invoke(session,
            'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
            ' catch(e) { return "ERR:"+String(e); }', timeout_ms=240000, proc_timeout=300)
        verdict = evaluate_drc(drc.get("value"))
        viol = verdict.get("violations") or []
        spacing = [v for v in viol if "Spacing" in str(v.get("errorType"))]
        live = [x for x in created if x]
        deletions = []
        # 只删除违例线段，保留其余：最多 3 轮
        for _round in range(3):
            if not spacing or not live:
                break
            bad = set()
            for v in spacing:
                for k in ("obj1", "obj2"):
                    if v.get(k) in live:
                        bad.add(v.get(k))
            if not bad:
                break
            bad = list(bad)
            EDA.invoke(session, f'return await eda.pcb_PrimitiveLine.delete({json.dumps(bad)});')
            EDA.invoke(session, 'return await eda.pcb_Document.save();')
            live = [x for x in live if x not in bad]
            deletions.append(len(bad))
            time.sleep(1)
            drc = EDA.invoke(session,
                'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
                ' catch(e) { return "ERR:"+String(e); }', timeout_ms=240000, proc_timeout=300)
            verdict = evaluate_drc(drc.get("value"))
            viol = verdict.get("violations") or []
            spacing = [v for v in viol if "Spacing" in str(v.get("errorType"))]
        skip_summary: dict[str, int] = {}
        for s in skipped:
            key = str(s.get("reason", "")).split(" ")[0] or "unknown"
            skip_summary[key] = skip_summary.get(key, 0) + 1
        receipt.update({"routed_edges": routed, "skipped": skipped,
                         "skipped_summary": skip_summary,
                         "segments_created": len(live),
                         "segments_deleted": deletions,
                         "drc": verdict,
                         "drc_breakdown": {"total": len(viol), "spacing": len(spacing),
                                            "no_connection": len([v for v in viol
                                                    if "Connection" in str(v.get("errorType"))])}})
        ok = bool(routed) and bool(live) and not spacing
        if not ok and live:
            # 仍有无法收敛的违例：全部删除，保存干净板
            EDA.invoke(session, f'return await eda.pcb_PrimitiveLine.delete({json.dumps(live)});')
            EDA.invoke(session, 'return await eda.pcb_Document.save();')
            receipt["rollback"] = "仍存在 spacing 违例，已删除本次全部线段"
        # GND 铺铜尝试（顶/底各一块；重建失败则删除铺铜，保留走线）
        pour_info = {"attempted": True, "layers": []}
        if ok:
            js = '''
const poly = eda.pcb_MathPolygon.createPolygon(['R', 120, 120, 2043, 2358, 0, 0]);
const out = [];
for (const layer of [1, 2]) {
  let item = {layer: layer};
  try {
    const p = await eda.pcb_PrimitivePour.create("GND", layer, poly, "solid", false,
                                                 "GND_POUR_" + layer, 5, 10, false);
    item.id = p ? p.getState_PrimitiveId() : null;
    try { const f = await p.rebuildCopperRegion(); item.rebuilt = !!f; }
    catch (e) { item.rebuild_error = String(e).slice(0, 160); }
  } catch (e) { item.error = String(e).slice(0, 160); }
  out.push(item);
}
return JSON.stringify(out);'''
            pr = EDA.invoke(session, js, timeout_ms=240000, proc_timeout=300)
            try:
                pour_info["layers"] = json.loads(pr.get("value") or "[]")
            except Exception:
                pour_info["raw"] = str(pr.get("value"))[:300]
            EDA.invoke(session, 'return await eda.pcb_Document.save();')
            time.sleep(2)
            drc2 = EDA.invoke(session,
                'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
                ' catch(e) { return "ERR:"+String(e); }', timeout_ms=240000, proc_timeout=300)
            v2 = evaluate_drc(drc2.get("value"))
            pour_info["drc_after"] = {
                "total": len(v2.get("violations") or []),
                "spacing": len([v for v in (v2.get("violations") or [])
                                  if "Spacing" in str(v.get("errorType"))]),
                "no_connection": len([v for v in (v2.get("violations") or [])
                                        if "Connection" in str(v.get("errorType"))])}
            rebuilt = any(x.get("rebuilt") for x in pour_info["layers"])
            bad = pour_info["drc_after"]["spacing"] > 0 or not rebuilt
            if bad:
                ids = [x["id"] for x in pour_info["layers"] if x.get("id")]
                if ids:
                    EDA.invoke(session, f'return await eda.pcb_PrimitivePour.delete({json.dumps(ids)});')
                    EDA.invoke(session, 'return await eda.pcb_Document.save();')
                pour_info["rolled_back"] = ("铺铜未重建成功" if not rebuilt
                                             else "铺铜引入 spacing 违例")
                drc = EDA.invoke(session,
                    'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
                    ' catch(e) { return "ERR:"+String(e); }', timeout_ms=240000, proc_timeout=300)
                v3 = evaluate_drc(drc.get("value"))
                receipt["drc"] = v3
                receipt["drc_breakdown"] = {
                    "total": len(v3.get("violations") or []),
                    "spacing": len([v for v in (v3.get("violations") or [])
                                      if "Spacing" in str(v.get("errorType"))]),
                    "no_connection": len([v for v in (v3.get("violations") or [])
                                            if "Connection" in str(v.get("errorType"))])}
            receipt["pour"] = pour_info
        if ok:
            step_bytes, variant = FP.export_step(session, OUT / "PCB-r1-manual-routed.step")
            receipt["step"] = {"bytes": step_bytes, "variant": variant}
            FP.save(session)
            EDA.close_session(session); session = None
            f = best[0]
            # 重新定位保存后的文件（同名）
            (OUT / "PCB-r1-manual-routed.epcb2").write_bytes(f.read_bytes())
            receipt["artifacts"] = ["eda/pcb-r1/PCB-r1-manual-routed.epcb2",
                                     "eda/pcb-r1/PCB-r1-manual-routed.step"]
        receipt["result"] = "PASS" if ok else "FAIL"
        edges = receipt.get("routed_edges", [])
        net_names = sorted({e.get("net") for e in edges if e.get("net")})
        receipt["coverage"] = {
            "routed_edges": len(edges), "routed_net_names": len(net_names),
            "nets": net_names, "segments": receipt.get("segments_created"),
            "note": "局部试点；PASS 仅表示本次线段无间距违例，不代表完整布线/可制造。",
        }
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        cov = receipt.get("coverage") or {}
        print(json.dumps({"result": receipt["result"],
                           "routed_edges": cov.get("routed_edges"),
                           "routed_net_names": cov.get("routed_net_names"),
                           "nets": cov.get("nets"),
                           "segments": receipt.get("segments_created"),
                           "drc": receipt.get("drc_breakdown"),
                           "rollback": receipt.get("rollback"),
                           "skipped": len(receipt.get("skipped", []))},
                          ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
