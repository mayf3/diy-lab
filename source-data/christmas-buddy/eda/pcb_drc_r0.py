#!/usr/bin/env python3
"""对真实 PCB 工程运行编辑器 DRC 并**严格解析官方返回结构**（PR #49 Review 修复）。

#4730386569：PASS 必须由解析结果证明，而不是“没有出现 ERR 字符串”：
- checkDetailed 返回 {state, totalCount, failedItems, violations, checkedAt}；
- state!="passed"、failedItems>0、violations 非空、字段缺失、totalCount 与 violations
  数量矛盾、任何 API 报错 —— 全部 FAIL；
- selftest 覆盖：干净/含违规/字段缺失/未完成/异常 五类结构化用例。

范围声明（明确验收边界）：本脚本面向**裸板 DRC**（仅板框+安装孔）。
完整布局布线后的 DRC（铜箔间距、丝印、装配干涉等）是另一个验收范围，
必须在新布局后重跑并出独立回执，不得复用裸板结论。

运行：python3 source-data/christmas-buddy/eda/pcb_drc_r0.py [--selftest]
"""
from __future__ import annotations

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

SNAP = HERE / "pcb-r0/project-snapshot-r0.zip"
OUT = HERE / "pcb-r0/drc-report-r0.json"
HIST = HERE / "history/drc-report-r0-lenient-20261129.json"
PCB_UUID_HINT = "61acb9d6510a243c"


def evaluate_drc(raw: str) -> dict:
    """解析一条 DRC API 返回（JSON 字符串或 ERR 文本），给出结构化判定。"""
    verdict = {"pass": False, "state": None, "total_count": None,
               "failed_items": None, "violations": None, "checked_at": None,
               "reasons": []}
    add = verdict["reasons"].append
    if raw is None:
        add("API 无返回值")
        return verdict
    text = str(raw)
    if text.startswith("ERR") or "error" in text[:64].lower():
        add(f"API 报错: {text[:160]}")
        return verdict
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        add(f"返回不是可解析 JSON: {text[:160]}")
        return verdict
    if not isinstance(data, dict):
        add("返回不是 JSON 对象")
        return verdict
    state = data.get("state")
    total = data.get("totalCount")
    failed = data.get("failedItems")
    violations = data.get("violations")
    checked_at = data.get("checkedAt")
    verdict.update({"state": state, "total_count": total, "failed_items": failed,
                     "violations": violations, "checked_at": checked_at})
    if state != "passed":
        add(f"state={state!r} != 'passed'")
    if failed is None:
        add("缺 failedItems")
    elif not isinstance(failed, int) or failed < 0:
        add(f"failedItems 非法: {failed!r}")
    elif failed > 0:
        add(f"failedItems={failed}（检查未完成）")
    if violations is None:
        add("缺 violations")
    elif not isinstance(violations, list):
        add(f"violations 非列表: {type(violations).__name__}")
    elif violations:
        add(f"存在 {len(violations)} 条规则违规")
    if checked_at is None:
        add("缺 checkedAt")
    if total is None:
        add("缺 totalCount")
    elif isinstance(total, int) and isinstance(violations, list) and total != len(violations):
        add(f"totalCount={total} 与 violations={len(violations)} 数量矛盾")
    verdict["pass"] = not verdict["reasons"]
    return verdict


def main() -> int:
    if "--selftest" in sys.argv:
        cases = [
            ('{"state":"passed","totalCount":0,"failedItems":0,"violations":[],"checkedAt":1}', True),
            ('{"state":"passed","totalCount":2,"failedItems":0,"violations":[{"a":1},{"b":2}],"checkedAt":1}', False),
            ('{"state":"failed","totalCount":1,"failedItems":0,"violations":[{"a":1}],"checkedAt":1}', False),
            ('{"state":"passed","totalCount":0,"failedItems":3,"violations":[],"checkedAt":1}', False),
            ('{"state":"passed","totalCount":0,"violations":[],"checkedAt":1}', False),
            ('{"state":"passed","failedItems":0,"violations":[],"checkedAt":1}', False),
            ('ERR: timeout', False),
            (None, False),
        ]
        ok = True
        for raw, expect in cases:
            got = evaluate_drc(raw)["pass"]
            ok &= (got == expect)
            label = "None" if raw is None else repr(raw[:52])
            print(f"[{'PASS' if got == expect else 'FAIL'}] evaluate_drc({label}…) → {got}")
        return 0 if ok else 1

    tmp = Path(tempfile.mkdtemp(prefix="cbu_drc_"))
    receipt = {"schema": "cbu-pcb-drc/1.1",
                "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "input": "eda/pcb-r0/project-snapshot-r0.zip",
                "editor": "嘉立创EDA(专业版) V4.1.105 / pro-api 0.3.78",
                "scope": "裸板 DRC：板框+4×NPTH；无器件/无铜/无布线。"
                          "完整布局布线 DRC 属另一验收范围，须重跑新回执。",
                "criteria": "state=='passed' 且 failedItems==0 且 violations==[] 且字段齐全"
                             "且 totalCount==len(violations)；任一不满足即 FAIL。",
                "superseded": "history/drc-report-r0-lenient-20261129.json（旧宽松口径回执，保留）",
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
            'const d = await eda.pcb_Drc.getDrcResult(); '
            'return JSON.stringify({check: r, result: d}); }'
            ' catch (e) { return "ERR: " + String(e); }',
            timeout_ms=180000, proc_timeout=240)
        receipt["raw"] = {"checkDetailed": detailed.get("value"),
                           "check_and_result": basic.get("value")}
        v_detailed = evaluate_drc(detailed.get("value"))
        v_basic = {"pass": False, "reasons": [], "result": None, "check": None}
        try:
            data = json.loads(basic.get("value"))
            v_result = evaluate_drc(json.dumps(data.get("result")))
            check_ok = isinstance(data.get("check"), list)
            v_basic = {"pass": v_result["pass"] and check_ok,
                        "reasons": v_result["reasons"] + ([] if check_ok
                                                          else ["check() 返回非列表"]),
                        "result": v_result, "check": data.get("check")}
        except (ValueError, TypeError):
            v_basic["reasons"].append(f"check_and_result 不可解析: {str(basic.get('value'))[:160]}")
        receipt["evaluation"] = {"checkDetailed": v_detailed, "check_and_result": v_basic}
        ok = v_detailed["pass"] and v_basic["pass"] and op.get("value") == "opened"
        receipt["result"] = "PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        if OUT.exists() and not HIST.exists():
            HIST.parent.mkdir(exist_ok=True)
            shutil.copy2(OUT, HIST)
        OUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        print(receipt["result"], "→", OUT)


if __name__ == "__main__":
    sys.exit(main())
