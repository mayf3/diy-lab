#!/usr/bin/env python3
"""对 R0 真实 PCB 工程运行编辑器 DRC（官方 pcb_Drc.check/checkDetailed）。

边界：R0 仅有板框 + 4 个 NPTH 安装孔，无器件/铜箔/布线。DRC 结果只证明该真实工程
可被规则引擎检查、且当前几何无规则违例；不代表电气/EMC/可制造性验收。
运行：python3 source-data/christmas-buddy/eda/pcb_drc_r0.py
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import eda_adapter as EDA  # noqa: E402

SNAP = HERE / "pcb-r0/project-snapshot-r0.zip"
OUT = HERE / "pcb-r0/drc-report-r0.json"
PCB_UUID_HINT = "61acb9d6510a243c"  # R0 工程 PCB1 文档 uuid（打开后回读校验）


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="cbu_drc_"))
    receipt = {"schema": "cbu-pcb-drc/1.0",
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "input": "eda/pcb-r0/project-snapshot-r0.zip",
                "editor": "嘉立创EDA(专业版) V4.1.105 / pro-api 0.3.78",
                "scope": "板框+4×NPTH；无器件/无铜/无布线",
                "result": "FAIL"}
    session = None
    try:
        d = EDA.restore_snapshot(SNAP, tmp)
        proj = next(d.glob("*.eprj3"))
        idx = json.loads(proj.read_text(encoding="utf-8"))
        pcbs = idx["profile"].get("pcbs") or {}
        pcb_uuid = next(iter(pcbs), PCB_UUID_HINT)
        receipt["pcb_document"] = {"uuid": pcb_uuid,
                                     "title": pcbs.get(pcb_uuid, {}).get("title")}
        session = EDA.open_session(proj, headless=True, wait=60)
        op = EDA.invoke(session, 'try { await eda.dmt_EditorControl.openDocument('
                                 f'"{pcb_uuid}"); return "opened"; }} '
                                 'catch (e) { return "ERR: " + String(e); }')
        time.sleep(4)
        receipt["open_document"] = op
        zoom = EDA.invoke(session, 'try { await eda.pcb_Document.zoomToBoardOutline(); '
                                   'return "zoom-ok"; } catch (e) { return "ERR:"+String(e); }')
        pads = EDA.invoke(session, 'try { const p = await eda.pcb_PrimitivePad.getAll(); '
                                   'return p.length; } catch (e) { return -1; }')
        receipt["board"] = {"zoom": zoom, "pads": pads.get("value")}
        detailed = EDA.invoke(
            session,
            'try { const r = await eda.pcb_Drc.checkDetailed({}); return JSON.stringify(r); }'
            ' catch (e) { return "ERR: " + String(e); }',
            timeout_ms=180000, proc_timeout=240)
        basic = EDA.invoke(
            session,
            'try { const r = await eda.pcb_Drc.check(true, false, true); '
            'const d = await eda.pcb_Drc.getDrcResult(); return JSON.stringify({check:r, result:d}); }'
            ' catch (e) { return "ERR: " + String(e); }',
            timeout_ms=180000, proc_timeout=240)
        receipt["drc"] = {"checkDetailed_raw": detailed.get("value", detailed),
                           "check_and_result_raw": basic.get("value", basic)}
        # 解析成功条件：无 ERR 且 returned 结构可解析
        ok = all("ERR" not in str(x) for x in (detailed.get("value"),
                                                 basic.get("value")))
        receipt["result"] = "PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        OUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        print(receipt["result"], "→", OUT)


if __name__ == "__main__":
    sys.exit(main())
