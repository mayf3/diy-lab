#!/usr/bin/env python3
"""从 netlist.json 生成 v0.4 真实嘉立创 EDA 工程 → 导出网表逐引脚比较 → 快照。

v0.3 快照先归档到 history/（保留历史基线，不覆盖）。产出：
- project-snapshot/ChristmasBuddy-V1-v04-snapshot.zip（剥账号）
- v04-build-receipt.json（模型/快照/导出 SHA256、记录数、比较结果、编辑器版本）
- 不尝试 SCH ERC 自动化：官方 API `SCH_SourceDrc.check` 在本版本明确 UNSUPPORTED，
  如实记录（模型层 ERC 另由 eda/netlist.py 执行）。

运行：python3 source-data/christmas-buddy/eda/build_v04_project.py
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
from dual_path_verify import pin_compare  # noqa: E402

MODEL = HERE / "netlist.json"
OLD_SNAPSHOT = HERE / "project-snapshot/ChristmasBuddy-V1-snapshot.zip"
NEW_SNAPSHOT = HERE / "project-snapshot/ChristmasBuddy-V1-v04-snapshot.zip"
EXPORT_OUT = HERE / "exports/netlist-from-eda.json"
EXPORT_HIST = HERE / "history/netlist-from-eda-v03.json"
HIST = HERE / "history/ChristmasBuddy-V1-snapshot-v03.zip"
OUT = HERE / "v04-build-receipt.json"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    model = json.loads(MODEL.read_text(encoding="utf-8"))
    n_dev = len(model["devices"])
    n_pins = sum(len(d.get("pins", {})) for d in model["devices"])
    HIST.parent.mkdir(exist_ok=True)
    archived = None
    if OLD_SNAPSHOT.exists() and not HIST.exists():
        shutil.copy2(OLD_SNAPSHOT, HIST)
        archived = {"path": str(HIST.relative_to(HERE)), "sha256": sha(HIST)}
    receipt = {
        "schema": "cbu-v04-build/1.0",
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": {"path": "eda/netlist.json", "sha256": sha(MODEL),
                   "devices": n_dev, "pins": n_pins},
        "archived_v03_snapshot": archived,
        "editor": "嘉立创EDA(专业版) V4.1.105 / pro-api 0.3.78",
        "erc_semantics": {
            "editor_api": "SCH_SourceDrc.check 在 0.3.78 API 中抛 UNSUPPORTED（官方未实现）；"
                           "真实 ERC 仅能在 GUI 运行，本轮不作自动化宣称。",
            "model_erc": "eda/netlist.py run_erc：单网络/悬空/电源冲突等模型级检查；"
                          "不等于编辑器 ERC。",
        },
        "result": "FAIL",
    }
    gen = Path(tempfile.mkdtemp(prefix="cbu_v04_gen_"))
    session = None
    try:
        specs = [EDA.SymbolSpec(ref=d["ref"], part=d["part"],
                 pins=[{"name": n, "number": pd.get("pin", n), "net": pd.get("net", "")}
                       for n, pd in d.get("pins", {}).items()]) for d in model["devices"]]
        proj, uuids = EDA.create_project(gen / "ChristmasBuddy-V1", "ChristmasBuddy-V1",
                                          "v0.4 完整外围电路（数据手册复核后）")
        EDA.ensure_skeleton(gen / "ChristmasBuddy-V1", uuids)
        built = EDA.build_schematic_file(gen / "ChristmasBuddy-V1", uuids, specs)
        receipt["generated"] = {"records": built["records"], "bytes": built["bytes"],
                                 "file": "sch/Schematic1/P1.esch2"}
        session = EDA.open_session(proj, headless=True, wait=60)
        opened = EDA.invoke(session, 'try { await eda.dmt_EditorControl.openDocument('
                                     f'"{uuids.sheet}"); return "opened"; }} '
                                     'catch (e) { return "ERR: " + String(e); }')
        time.sleep(3)
        out_path = Path(tempfile.mkstemp(prefix="cbu_v04_net_", suffix=".json")[1])
        export = EDA.export_netlist(session, out_path, proc_timeout=180)
        if not export.get("ok"):
            receipt["error"] = export.get("note")
            return 1
        exported = json.loads(out_path.read_text(encoding="utf-8"))
        cmp = pin_compare(exported, model)
        receipt["export"] = {"sha256": sha(out_path), "chars": export.get("chars"),
                              "open_document": opened, "compare": cmp}
        EXPORT_OUT.parent.mkdir(exist_ok=True)
        if EXPORT_OUT.exists() and not EXPORT_HIST.exists():
            shutil.copy2(EXPORT_OUT, EXPORT_HIST)
        shutil.copy2(out_path, EXPORT_OUT)
        receipt["export"]["saved"] = str(EXPORT_OUT.relative_to(HERE))
        receipt["export"]["archived_v03"] = (str(EXPORT_HIST.relative_to(HERE))
                                              if EXPORT_HIST.exists() else None)
        out_path.unlink(missing_ok=True)
        snap = EDA.snapshot(gen / "ChristmasBuddy-V1", NEW_SNAPSHOT)
        receipt["snapshot"] = {"path": str(NEW_SNAPSHOT.relative_to(HERE)),
                                "sha256": sha(NEW_SNAPSHOT),
                                "entries": len(snap["entries"]),
                                "total_bytes": snap["total_bytes"]}
        ok = (cmp["pass"] and cmp["matched"] == n_pins and built["records"] > 0)
        receipt["result"] = "PASS" if ok else "FAIL"
        return 0 if ok else 1
    finally:
        if session:
            EDA.close_session(session)
        shutil.rmtree(gen, ignore_errors=True)
        OUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n",
                       encoding="utf-8")
        print(json.dumps({"result": receipt["result"],
                           "matched": receipt.get("export", {}).get("compare", {}).get("matched"),
                           "pins": n_pins,
                           "snapshot": receipt.get("snapshot", {}).get("sha256", "")[:16]},
                          ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
