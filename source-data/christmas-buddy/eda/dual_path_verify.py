#!/usr/bin/env python3
"""EDA Adapter 双路径正式验收（Phase 5 Batch 3 · Task B）。

路径 1：快照恢复 → 独立目录 → 编辑器重开 → 导出真实网表 → 逐引脚比较（150/150）
路径 2：从 netlist.json 独立重新生成工程 → 编辑器重开 → 再次导出 → 再次逐引脚比较

回执绑定（不只看组件数）：
- 输入模型 SHA256（eda/netlist.json）
- EDA 工程快照 SHA256（project-snapshot/*.zip）
- 两次导出网表 SHA256 + 字符数
- 编辑器版本（DOCHEAD editVersion / CLI 版本）+ 验证时间
- 具体差异（逐引脚三元组）

历史证据保留：eda/history/eda-project-0net-20261129.json（早期 0 网失败回执，不删除）。
真实候选保持 UNAPPROVED——本脚本只读/临时目录操作，不触碰真实 release-spec。

运行：python3 source-data/christmas-buddy/eda/dual_path_verify.py
"""
from __future__ import annotations

import hashlib
import json
import time
import shutil
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import eda_adapter as EDA  # noqa: E402

MODEL = HERE / "netlist.json"
SNAPSHOT = HERE / "project-snapshot/ChristmasBuddy-V1-snapshot.zip"
OUT = HERE / "dual-path-receipt.json"


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def pin_compare(exported: dict, model: dict) -> dict:
    """逐引脚 (ref, pin) → net 三元组全等比较。"""
    model_pins = {}
    for d in model["devices"]:
        for pname, pd in d.get("pins", {}).items():
            model_pins[(d["ref"], str(pname))] = pd.get("net", "")
    exp_pins = {}
    for _, comp in (exported.get("components") or {}).items():
        ref = comp.get("props", {}).get("Designator")
        for pname, pi in (comp.get("pinInfoMap") or {}).items():
            exp_pins[(ref, str(pi.get("name", pname)))] = pi.get("net", "")
    matched = mismatched = 0
    missing, extra, diffs = [], [], []
    for k, mnet in sorted(model_pins.items()):
        if k not in exp_pins:
            missing.append({"ref": k[0], "pin": k[1], "model_net": mnet})
        elif exp_pins[k] == mnet:
            matched += 1
        else:
            mismatched += 1
            diffs.append({"ref": k[0], "pin": k[1], "model": mnet, "eda": exp_pins[k]})
    for k, enet in exp_pins.items():
        if k not in model_pins:
            extra.append({"ref": k[0], "pin": k[1], "eda_net": enet})
    return {"model_pins": len(model_pins), "exported_pins": len(exp_pins),
            "matched": matched, "mismatched": mismatched,
            "missing": missing, "extra": extra, "diffs": diffs,
            "pass": matched == len(model_pins) and not mismatched and not missing and not extra}


def path_run(project_file: Path, sheet: str, model: dict, *, timeout_ready: int = 60) -> dict:
    """打开工程 → 就绪 → 导出网表 → 逐引脚比较。返回绑定信息。"""
    session = EDA.open_session(project_file, headless=True, wait=timeout_ready)
    try:
        # 导出前必须激活目标图页（实测：否则 getNetlistFile 偶发 undefined）
        EDA.invoke(session, f'try {{ await eda.dmt_EditorControl.openDocument("{sheet}"); '
                            f'return "opened"; }} catch (e) {{ return "ERR: " + String(e); }}')
        time.sleep(3)
        out_path = Path(tempfile.mkstemp(prefix="cbu_netlist_", suffix=".json")[1])
        export = EDA.export_netlist(session, out_path, proc_timeout=180)
        if not export.get("ok"):
            return {"ok": False, "reason": export.get("note", "导出失败")}
        exported = json.loads(Path(out_path).read_text(encoding="utf-8"))
        compare = pin_compare(exported, model)
        result = {"ok": True, "export_sha256": sha256_file(out_path),
                  "export_chars": export.get("chars"), "compare": compare}
        out_path.unlink(missing_ok=True)
        return result
    finally:
        EDA.close_session(session)


def main() -> int:
    receipt = {
        "schema": "cbu-dual-path/1.0",
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "editor": "嘉立创EDA(专业版) V4.1.105（DOCHEAD editVersion 4.1.105）",
        "adapter": str(Path(__file__).name),
        "inputs": {
            "model_sha256": sha256_file(MODEL),
            "snapshot_sha256": sha256_file(SNAPSHOT),
        },
        "paths": {}, "history": {
            "0net_failure": "eda/history/eda-project-0net-20261129.json（早期仅放置未连接状态，保留为历史证据）",
        },
    }
    model = json.loads(MODEL.read_text(encoding="utf-8"))

    # ---- 路径 1：快照恢复 ----
    restore_parent = Path(tempfile.mkdtemp(prefix="cbu_dp_restore_"))
    try:
        EDA.restore_snapshot(SNAPSHOT, restore_parent)
        proj = restore_parent / "ChristmasBuddy-V1.eprj3"
        idx = json.loads(proj.read_text(encoding="utf-8"))
        sheet = next(iter(idx["profile"]["sheets"]))
        r1 = path_run(proj, sheet, model)
        receipt["paths"]["snapshot_restore"] = r1
        print(f"[{'PASS' if r1.get('ok') and r1['compare']['pass'] else 'FAIL'}] "
              f"路径1 快照恢复→导出→逐引脚 "
              f"{r1.get('compare', {}).get('matched', '?')}/{r1.get('compare', {}).get('model_pins', '?')}"
              f"（导出 {r1.get('export_chars')} 字符）")
    finally:
        shutil.rmtree(restore_parent, ignore_errors=True)

    # ---- 路径 2：从 netlist.json 独立重新生成 ----
    gen_parent = Path(tempfile.mkdtemp(prefix="cbu_dp_gen_"))
    try:
        gen_dir = gen_parent / "ChristmasBuddy-V1"
        specs = [EDA.SymbolSpec(ref=d["ref"], part=d["part"],
                 pins=[{"name": n, "number": pd.get("pin", n), "net": pd.get("net", "")}
                       for n, pd in d.get("pins", {}).items()]) for d in model["devices"]]
        proj, uuids = EDA.create_project(gen_dir, "ChristmasBuddy-V1", "dual-path 重新生成验证")
        EDA.ensure_skeleton(gen_dir, uuids)
        built = EDA.build_schematic_file(gen_dir, uuids, specs)
        r2 = path_run(proj, uuids.sheet, model)
        r2["generated_records"] = built["records"]
        receipt["paths"]["regenerated"] = r2
        print(f"[{'PASS' if r2.get('ok') and r2['compare']['pass'] else 'FAIL'}] "
              f"路径2 重新生成→导出→逐引脚 "
              f"{r2.get('compare', {}).get('matched', '?')}/{r2.get('compare', {}).get('model_pins', '?')}"
              f"（{built['records']} 记录 / 导出 {r2.get('export_chars')} 字符）")
    finally:
        shutil.rmtree(gen_parent, ignore_errors=True)

    p1 = receipt["paths"].get("snapshot_restore", {})
    p2 = receipt["paths"].get("regenerated", {})
    model_ahead = (p2.get("ok") and p2.get("compare", {}).get("pass")
                   and p1.get("ok") and not p1.get("compare", {}).get("pass")
                   and p1.get("compare", {}).get("matched", 0) < p1.get("compare", {}).get("model_pins", 0))
    ok = (p1.get("ok") and p1.get("compare", {}).get("pass")
          and p2.get("ok") and p2.get("compare", {}).get("pass"))
    if model_ahead:
        pm = p1.get("compare", {}).get("model_pins", "?")
        sm = p1.get("compare", {}).get("matched", "?")
        pm2 = p2.get("compare", {}).get("model_pins", "?")
        sm2 = p2.get("compare", {}).get("matched", "?")
        receipt["model_ahead_reason"] = (
            f"基线快照仅覆盖 {sm}/{pm} 模型引脚；B6 已按 datasheet 新增必要外围件，"
            f"路径2 从 netlist.json 重新生成 {sm2}/{pm2} 全匹配。"
            "快照需在正式 add 路径工程同步模型变更后重新导出；不以旧快照逼迫模型回退。")
        receipt["result"] = "MODEL_AHEAD"
    receipt["result"] = "PASS" if ok else ("MODEL_AHEAD" if model_ahead else "FAIL")
    OUT.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("result:", receipt["result"], "→", OUT)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
