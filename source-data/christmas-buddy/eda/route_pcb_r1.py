#!/usr/bin/env python3
"""PCB R1 自动布线（官方 autoRouting，阻塞式）并记录原始结果。

输入：eda/pcb-r1/project-snapshot-r1.zip（46 器件/188 焊盘/47 网络，未布线）
输出：eda/pcb-r1/routing-receipt.json + PCB-r1-routed.epcb2/.step（成功时）
边界：autoroute 的布通率与几何仅按官方返回记录；布线后 DRC 原始回执另行保存，
不宣称电气/EMC/可制造性通过。失败/超时保留未布线工程与失败回执。
运行：python3 source-data/christmas-buddy/eda/route_pcb_r1.py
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
SNAP = OUT / "project-snapshot-r1.zip"
RECEIPT = OUT / "routing-receipt.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def find_board_pcb(root: Path) -> tuple[Path, str, int]:
    """用工程索引的 PCB uuid（编辑器可打开）+ 对应文件（含器件）。"""
    import re as _re
    proj = next(root.glob("*.eprj3"))
    idx = json.loads(proj.read_text(encoding="utf-8"))
    best = None
    for uuid, meta in (idx.get("profile", {}).get("pcbs") or {}).items():
        f = root / "pcb" / f"{meta.get('title', 'PCB')}.epcb2"
        if not f.exists():
            continue
        text = f.read_text(encoding="utf-8")
        n = len(_re.findall(r'"type"\s*:\s*"COMPONENT"', text))
        if n and (best is None or n > best[2]):
            best = (f, uuid, n)
    if not best:
        raise RuntimeError("快照中没有含器件的 PCB")
    return best


def main() -> int:
    receipt = {"schema": "cbu-pcb-routing/1.0",
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "input": "eda/pcb-r1/project-snapshot-r1.zip",
                "input_sha256": sha(SNAP),
                "editor": "嘉立创EDA(专业版) V4.1.105 / pro-api 0.3.78",
                "scope": "官方 autoRouting 默认参数（全部未布线网络、可用信号层）；"
                          "布线后 DRC 原始保存；不宣称电气/EMC/可制造性通过。",
                "result": "FAIL"}
    tmp = Path(tempfile.mkdtemp(prefix="cbu_route_"))
    session = None
    try:
        d = EDA.restore_snapshot(SNAP, tmp)
        proj = next(d.glob("*.eprj3"))
        pcb_file, pcb_uuid, ncomp = find_board_pcb(d)
        receipt["board"] = {"file": str(pcb_file.relative_to(d)), "uuid": pcb_uuid,
                             "components": ncomp}
        session = EDA.open_session(proj, headless=True, wait=60)
        FP.wait_ready(session)
        # 先打开任一原理图页让工程树/文档服务就绪，再开 PCB（实测首开后 PCB 可能 notLoaded）
        idx0 = json.loads(proj.read_text(encoding="utf-8"))
        sheets = idx0.get("profile", {}).get("sheets") or {}
        if sheets:
            first_sheet = next(iter(sheets))
            EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{first_sheet}");')
            time.sleep(3)
        op = EDA.invoke(session, f'return await eda.dmt_EditorControl.openDocument("{pcb_uuid}");')
        receipt["open_document"] = op.get("value")
        tab_id = op.get("value") or pcb_uuid
        act = EDA.invoke(session, 'try { const r = await eda.dmt_EditorControl.activateDocument('
                                  f'"{tab_id}"); return JSON.stringify(r); }} '
                                  'catch(e){ return "ERR:"+String(e); }')
        receipt["activate_document"] = {"by_tab": act.get("value")}
        act2 = EDA.invoke(session, f'try {{ const r = await eda.dmt_EditorControl.activateDocument("{pcb_uuid}");'
                                   ' return JSON.stringify(r); } catch(e){ return "ERR:"+String(e); }')
        receipt["activate_document"]["by_uuid"] = act2.get("value")
        cur = EDA.invoke(session, 'try { const i = await eda.dmt_Pcb.getCurrentPcbInfo();'
                                  ' return JSON.stringify(i); } catch(e){ return "ERR:"+String(e); }')
        receipt["current_pcb"] = cur.get("value")
        ready_val, ready_tries = None, 0
        for _ in range(24):
            ready = EDA.invoke(session,
                f'const s = await eda.dmt_EditorControl.getDocumentReadyState("{pcb_uuid}");'
                ' return JSON.stringify(s);')
            ready_val = ready.get("value")
            ready_tries += 1
            if str(ready_val).strip('"') in ("loaded", "ready", "True", "true"):
                break
            time.sleep(1.5)
        receipt["document_ready"] = {"value": ready_val, "tries": ready_tries}
        time.sleep(2)
        before = EDA.invoke(session, '''
const out={};
out.comps=(await eda.pcb_PrimitiveComponent.getAll()||[]).length;
out.pads=(await eda.pcb_PrimitivePad.getAll()||[]).length;
out.lines=(await eda.pcb_PrimitiveLine.getAll()||[]).length;
out.vias=(await eda.pcb_PrimitiveVia.getAll()||[]).length;
out.nets=(await eda.pcb_Net.getAllNetsName()||[]).length;
return JSON.stringify(out);''')
        receipt["before"] = json.loads(before["value"])
        t0 = time.time()
        # 官方阻塞式自动布线（900s 硬上限；这里给 10 分钟 invoke 预算）
        r = EDA.invoke(session,
            'try { const r = await eda.pcb_Document.autoRouting({layers:[1,2]});'
            ' return JSON.stringify(r); } catch(e) { return "ERR: " + String(e); }',
            timeout_ms=600000, proc_timeout=660)
        receipt["raw"] = r.get("value")
        if not r.get("ok") or "ERR" in str(r.get("value")) or \
                not (json.loads(r.get("value") or "{}").get("success")):
            r2 = EDA.invoke(session,
                'try { const r = await eda.pcb_Document.autoRouting();'
                ' return JSON.stringify(r); } catch(e) { return "ERR: " + String(e); }',
                timeout_ms=600000, proc_timeout=660)
            receipt["raw_default_props"] = r2.get("value")
            if r2.get("ok") and r2.get("value") and "ERR" not in str(r2.get("value")):
                try:
                    if json.loads(r2["value"]).get("success") or \
                            json.loads(r2["value"]).get("successNetsCount"):
                        r = r2
                except Exception:
                    pass
        receipt["elapsed_s"] = round(time.time() - t0, 1)
        if not str(receipt["raw"]).startswith("ERR") and r.get("ok"):
            try:
                receipt["auto"] = json.loads(receipt["raw"])
            except Exception:
                receipt["auto"] = None
        time.sleep(2)
        EDA.invoke(session, 'return await eda.pcb_Document.save();')
        time.sleep(2)
        after = EDA.invoke(session, '''
const out={};
out.lines=(await eda.pcb_PrimitiveLine.getAll()||[]).length;
out.vias=(await eda.pcb_PrimitiveVia.getAll()||[]).length;
out.comps=(await eda.pcb_PrimitiveComponent.getAll()||[]).length;
out.pads=(await eda.pcb_PrimitivePad.getAll()||[]).length;
return JSON.stringify(out);''')
        receipt["after"] = json.loads(after["value"])
        drc = EDA.invoke(session,
            'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
            ' catch(e) { return "ERR:"+String(e); }', timeout_ms=240000, proc_timeout=300)
        verdict = evaluate_drc(drc.get("value"))
        receipt["drc"] = verdict
        receipt["drc_breakdown"] = {
            "total": len(verdict.get("violations") or []),
            "spacing": len([v for v in (verdict.get("violations") or [])
                              if "Spacing" in str(v.get("errorType"))]),
            "no_connection": len([v for v in (verdict.get("violations") or [])
                                    if "Connection" in str(v.get("errorType"))])}
        routed_lines = receipt["after"].get("lines", 0)
        if routed_lines > 0:
            step_bytes, variant = FP.export_step(session, OUT / "PCB-r1-routed.step")
            receipt["step"] = {"bytes": step_bytes, "variant": variant}
        FP.save(session)
        EDA.close_session(session); session = None
        # 复制布线后的真实 epcb2
        _f, _u, _n = find_board_pcb(d)
        if routed_lines > 0:
            (OUT / "PCB-r1-routed.epcb2").write_bytes(_f.read_bytes())
            receipt["artifacts"] = ["eda/pcb-r1/PCB-r1-routed.epcb2",
                                     "eda/pcb-r1/PCB-r1-routed.step"]
        auto = receipt.get("auto") or {}
        ok = bool(auto.get("success")) and routed_lines > 0
        receipt["result"] = "PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print(json.dumps({"result": receipt["result"],
                           "auto": receipt.get("auto"),
                           "lines": (receipt.get("after") or {}).get("lines"),
                           "vias": (receipt.get("after") or {}).get("vias"),
                           "drc": receipt.get("drc_breakdown"),
                           "elapsed_s": receipt.get("elapsed_s")},
                          ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
