#!/usr/bin/env python3
"""B 试点：一个官方 0402 电阻（R_MODE / C137952）端到端打通。

流程（Phase 5 B6 · Task B）：
1. 官方库取 Device/Symbol/Footprint（含 3D 模型名与 UUID，逐项记录）；
2. 官方封装与符号 document source 存档（sha256 取证）；
3. 隔离工程（R0 板框副本）中由官方 Device 创建真实 PCB 器件；
4. 设 Designator → 回读引脚（编号/坐标/旋转/层/网络）+ 单位校准；
5. 保存 → 关闭 → 重开 → 再次回读比对（持久化验证）；
6. 官方 STEP 导出（含 Component Model）+ 当前渲染区真实截图；
7. 导出 PCB 网表并与模型网表逐引脚比较（如实记录网络绑定状态）。

运行：python3 source-data/christmas-buddy/eda/footprint_pilot.py
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import eda_adapter as EDA  # noqa: E402
import eda_footprint_adapter as FP  # noqa: E402

LCSC = "C137952"          # R_MODE 620kΩ 0402 1%（采购身份已核验）
REF = "R_MODE"
OUT = HERE / "footprints"
SNAP = HERE / "pcb-r0/project-snapshot-r0.zip"
RECEIPT = OUT / "pilot-R_MODE-receipt.json"


def sha_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main() -> int:
    OUT.mkdir(exist_ok=True)
    (OUT / "sources").mkdir(exist_ok=True)
    model = json.loads((HERE / "netlist.json").read_text(encoding="utf-8"))
    mdev = next(d for d in model["devices"] if d["ref"] == REF)
    receipt: dict = {"schema": "cbu-footprint-pilot/1.0", "ref": REF, "lcsc": LCSC,
                      "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                      "editor": "嘉立创EDA(专业版) V4.1.105 / pro-api 0.3.78",
                      "steps": {}, "result": "FAIL"}
    tmp = Path(tempfile.mkdtemp(prefix="cbu_pilot_"))
    session = None
    try:
        d = EDA.restore_snapshot(SNAP, tmp)
        proj = next(d.glob("*.eprj3"))
        idx = json.loads(proj.read_text(encoding="utf-8"))
        pcb_uuid = next(iter(idx["profile"]["pcbs"]))
        session = EDA.open_session(proj, headless=True, wait=60)
        EDA.invoke(session, f'try {{ await eda.dmt_EditorControl.openDocument("{pcb_uuid}");'
                            ' return "opened"; } catch (e) { return "ERR:"+String(e); }')
        FP.wait_ready(session)

        # 1-2. 官方库
        syslib = FP.system_library(session)
        dev = FP.fetch_device_by_lcsc(session, LCSC, syslib)
        assert dev, f"官方库未找到 {LCSC}"
        props = dev.get("otherProperty") or {}
        receipt["steps"]["device"] = {
            "uuid": dev["uuid"], "libraryUuid": dev["libraryUuid"],
            "name": dev.get("name"), "supplier_part": props.get("Supplier Part"),
            "manufacturer": props.get("Manufacturer"),
            "manufacturer_part": props.get("Manufacturer Part"),
            "supplier_footprint": props.get("Supplier Footprint"),
            "symbol_uuid": dev.get("symbolUuid"), "footprint_uuid": dev.get("footprintUuid"),
            "model3d": (dev.get("model3D") or {}).get("name"),
            "datasheet": props.get("Datasheet"),
            "convert_to_pcb": props.get("Convert to PCB")}
        assert props.get("Supplier Part") == LCSC, "供应商编号不匹配"
        fp_src = FP.fetch_footprint_source(session, dev["footprintUuid"], syslib)
        sym_src = FP.fetch_symbol_source(session, dev["symbolUuid"], syslib)
        fp_sha = sha_bytes(fp_src.encode("utf-8"))
        sym_sha = sha_bytes(sym_src.encode("utf-8"))
        (OUT / "sources" / f"{LCSC}-footprint.txt").write_text(fp_src, encoding="utf-8")
        (OUT / "sources" / f"{LCSC}-symbol.txt").write_text(sym_src, encoding="utf-8")
        receipt["steps"]["official_sources"] = {
            "footprint_sha256": fp_sha, "footprint_bytes": len(fp_src),
            "symbol_sha256": sym_sha, "symbol_bytes": len(sym_src),
            "saved": [f"eda/footprints/sources/{LCSC}-footprint.txt",
                       f"eda/footprints/sources/{LCSC}-symbol.txt"]}

        # 3-4. 放置 + Designator + 回读（单位校准）
        pid = FP.place_component(session, dev, 1000, 500, 0)
        receipt["steps"]["place"] = {"primitiveId": pid, "x_mil": 1000, "y_mil": 500}
        FP.set_designator(session, pid, REF)
        comps = FP.read_components(session)
        me = next((c for c in comps if c["primitiveId"] == pid), None)
        assert me, "放置后回读不到器件"
        receipt["steps"]["readback"] = me
        # 单位校准：API 放置 (1000,500)（输入按 mil）→ 回读器件中心
        rb = {"api_x": me["x"], "api_y": me["y"], "pin1": me["pins"][0] if me["pins"] else None}
        receipt["steps"]["unit_calibration"] = {
            "api_input_mil": [1000, 500], "readback": rb,
            "fact": "文件记录为 0.1mil；回读值与输入的比值即单位换算（记录原始值，不解释为结论）"}

        # 5. 保存 → 重开 → 持久化
        saved = FP.save(session)
        EDA.close_session(session)
        session = None
        session = EDA.open_session(proj, headless=True, wait=60)
        EDA.invoke(session, f'try {{ await eda.dmt_EditorControl.openDocument("{pcb_uuid}");'
                            ' return "opened"; } catch (e) { return "ERR:"+String(e); }')
        time_sleep_guard = 0  # wait_ready 覆盖就绪
        FP.wait_ready(session)
        comps2 = FP.read_components(session)
        me2 = next((c for c in comps2 if c["designator"] == REF), None)
        receipt["steps"]["persist"] = {
            "save": saved, "reopen_found": bool(me2),
            "pins_before": len(me["pins"]), "pins_after": len(me2["pins"]) if me2 else 0,
            "match": bool(me2) and me2["pins"] == me["pins"]}

        # 6. STEP + 真实截图
        step_bytes, step_variant = FP.export_step(session, OUT / "pilot-R_MODE.step")
        try:
            shot = FP.capture_png(session, OUT / "pilot-R_MODE-render.png")
        except Exception as e:
            receipt["steps"]["render_error"] = str(e)[:200]
            shot = 0
        receipt["steps"]["step3d"] = {"bytes": step_bytes, "variant": step_variant,
                                        "sha256": sha_bytes((OUT / "pilot-R_MODE.step").read_bytes())}
        receipt["steps"]["render"] = {"bytes": shot}

        # 7. PCB 网表导出 → 绑定网络（官方 setNetlist）→ 再导出比较
        model_pins = {pd.get("pin", k): pd.get("net", "") for k, pd in mdev["pins"].items()}
        nl_text = FP.get_netlist_text(session)
        data = json.loads(nl_text)
        exp_pins = {}
        for comp in (data.get("components") or {}).values():
            if comp.get("props", {}).get("Designator") == REF:
                for pname, pi in (comp.get("pinInfoMap") or {}).items():
                    exp_pins[str(pi.get("name", pname))] = pi.get("net", "")
        set_error = None
        try:
            for comp in (data.get("components") or {}).values():
                if comp.get("props", {}).get("Designator") != REF:
                    continue
                for pname, pi in (comp.get("pinInfoMap") or {}).items():
                    want = model_pins.get(str(pi.get("name", pname)))
                    if want is not None:
                        pi["net"] = want
            FP.set_netlist(session, json.dumps(data))
        except RuntimeError as e:
            set_error = str(e)[:200]
        nl_text2 = FP.get_netlist_text(session)
        exp_pins2 = {}
        for comp in (json.loads(nl_text2).get("components") or {}).values():
            if comp.get("props", {}).get("Designator") == REF:
                for pname, pi in (comp.get("pinInfoMap") or {}).items():
                    exp_pins2[str(pi.get("name", pname))] = pi.get("net", "")
        net_match = {p: {"model": model_pins.get(p), "pcb": exp_pins2.get(p),
                         "before": exp_pins.get(p)}
                      for p in sorted(set(model_pins) | set(exp_pins2))}
        bound = bool(exp_pins2) and all(v["pcb"] == v["model"] for v in net_match.values())
        receipt["steps"]["netlist"] = {
            "export_chars": len(nl_text2), "set_error": set_error,
            "pcb_pins": exp_pins2, "model_pins": model_pins, "compare": net_match,
            "nets_bound": bound,
            "note": "网络绑定走官方 pcb_Net.setNetlist；比较逐引脚 net 全等。"}

        ok = (receipt["steps"]["persist"]["match"]
              and receipt["steps"]["step3d"]["bytes"] > 1000
              and len(me["pins"]) >= 2)
        receipt["result"] = "PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(tmp, ignore_errors=True)
        RECEIPT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                            encoding="utf-8")
        print(json.dumps({"result": receipt["result"],
                           "pins": len(receipt["steps"].get("readback", {}).get("pins", [])),
                           "persist": receipt["steps"].get("persist", {}).get("match"),
                           "step_bytes": receipt["steps"].get("step3d", {}).get("bytes")},
                          ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
