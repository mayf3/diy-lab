#!/usr/bin/env python3
"""导出正式候选 PCB 的真实画布截图与 3D STEP（只读，不写工程）。

用途：把 `reports/17` 里只有参数化规划图的缺口补成 EDA 实际画布证据。
本脚本只调用 `dmt_EditorControl.getCurrentRenderedAreaImage` 与
`pcb_ManufactureData.get3DFile`，不保存工程、不改网表、不碰布局。

前置：候选工程已由一个 headless 会话打开（`lceda-pro open --path ... --headless`）。
脚本不会自动开第二个编辑器，避免同一 .eprj3 被两个会话同时同步。

用法：
  python3 scripts/pcb_eda_render.py
  python3 scripts/pcb_eda_render.py --session <id> --crop 350,0,850,804

输出：
  eda/formal-candidate-b6/render/pcb-top-full.png   原始画布（含标尺/网格）
  eda/formal-candidate-b6/render/pcb-top.png        板框裁切图（默认 1474×804 → 850×804）
  eda/formal-candidate-b6/render/pcb-eda-render.json  回执（尺寸/哈希/会话/状态）
  /tmp/cb_formal_b6_pcb.step                        32MB 3D STEP（不入 Git，回执记哈希）
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
CAND_RECEIPT = BASE / "eda/formal-candidate-b6/receipt.json"
OUT = BASE / "eda/formal-candidate-b6/render"
CLI = (os.environ.get("LCEDA_CLI") or shutil.which("lceda-pro")
       or str(Path.home() / '.local/bin/lceda-pro'))


def run(cmd: list[str], timeout: float = 120) -> subprocess.CompletedProcess:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError(f"{cmd[0]} 失败（{proc.returncode}）: {proc.stderr.strip()[:400]}")
    return proc


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"不是 PNG: {path}")
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def session_list() -> list[dict]:
    proc = run([CLI, "session", "list"])
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(f"session list 失败: {payload.get('error')}")
    return payload["value"]


def find_session(candidate: Path, wanted: str | None) -> dict:
    sessions = session_list()
    if wanted:
        hit = next((s for s in sessions if s.get("sessionId") == wanted), None)
        if not hit:
            raise SystemExit(f"会话 {wanted} 不存在；先跑 lceda-pro session list")
        if not str(hit.get("path", "")).startswith(str(candidate)):
            raise SystemExit(f"会话 {wanted} 打开的不是候选工程: {hit.get('path')}")
        return hit
    alive = [s for s in sessions
             if s.get("status") == "alive" and str(s.get("path", "")).startswith(str(candidate))]
    if not alive:
        raise SystemExit(
            "没有存活的候选会话。先执行：\n"
            f"  {CLI} open --path {candidate}/CB-Formal-B6.eprj3 --headless\n"
            "然后重跑本脚本（或把 sessionId 传给 --session）。")
    return alive[0]


def invoke(session: str, code: str, timeout_ms: int = 120000):
    proc = subprocess.run(
        [CLI, "invoke", "--session", session, "--timeout", str(timeout_ms), "--code", code],
        capture_output=True, text=True, timeout=timeout_ms / 1000 + 30)
    if proc.returncode != 0:
        raise RuntimeError(f"invoke 进程失败: {proc.stderr.strip()[:400]}")
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(f"invoke 失败: {json.dumps(payload.get('error'), ensure_ascii=False)[:500]}")
    return payload["value"]


RENDER_CODE = """
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const pcb = pcbs.find(p => p.name === "PCB1") || pcbs[0];
if (!pcb) throw new Error("工程内没有 PCB");
const tab = await eda.dmt_EditorControl.openDocument(pcb.uuid);
const ready = await eda.dmt_EditorControl.waitForDocumentReady(tab, 60000);
if (!ready) throw new Error("PCB 文档未就绪");
const zoom = await eda.dmt_EditorControl.zoomToAllPrimitives(tab);
await new Promise(r => setTimeout(r, 1500));
const blob = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(tab);
if (!blob) throw new Error("没有可导出的画布图像");
const saved = await eda.sys_FileSystem.saveFileToFileSystem({path}, blob, "pcb-top-full.png");
if (!saved) throw new Error("saveFileToFileSystem 返回 false");
return {{ pcb_uuid: pcb.uuid, ready, zoom, size: blob.size, saved }};
"""


def export_render(session: str, full: Path) -> dict:
    code = RENDER_CODE.format(path=json.dumps(str(full)))
    return invoke(session, code, 120000)


STEP_CODE = """
const f = await eda.pcb_ManufactureData.get3DFile(
  "CB-Formal-B6-pcb", "step", ["Component Model"], "Outfit", true);
if (!f) throw new Error("3D STEP 导出返回空");
const saved = await eda.sys_FileSystem.saveFileToFileSystem({path}, f, "cb_formal_b6_pcb.step");
if (!saved) throw new Error("STEP saveFileToFileSystem 返回 false");
return {{ size: f.size, saved }};
"""


def export_step(session: str, step: Path) -> dict:
    code = STEP_CODE.format(path=json.dumps(str(step)))
    return invoke(session, code, 180000)


def crop_board(full: Path, crop_path: Path, box: tuple[int, int, int, int]) -> dict | None:
    """按 EDA 画布固定版式裁到板框；尺寸不符则不裁，回执如实记录。"""
    w, h = png_size(full)
    x, y, cw, ch = box
    if (w, h) != (1474, 804):
        shutil.copy(full, crop_path)
        return None
    shutil.copy(full, crop_path)
    proc = subprocess.run(
        ["sips", "-c", str(ch), str(cw), "--cropOffset", str(y), str(x), str(crop_path)],
        capture_output=True, text=True)
    if proc.returncode != 0:
        shutil.copy(full, crop_path)
        return None
    return {"tool": "sips", "x": x, "y": y, "width": cw, "height": ch}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--session", help="已打开的候选会话 ID；缺省自动找存活会话")
    parser.add_argument("--crop", default="350,0,850,804",
                        help="裁切框 x,y,w,h（仅当原图 1474×804 时生效）")
    parser.add_argument("--step", type=Path, default=Path("/tmp/cb_formal_b6_pcb.step"),
                        help="3D STEP 输出路径（默认 /tmp，不入 Git）")
    parser.add_argument("--skip-step", action="store_true", help="只导 PNG，不导 STEP")
    args = parser.parse_args(argv[1:])

    receipt = json.loads(CAND_RECEIPT.read_text(encoding="utf-8"))
    candidate = Path(receipt["candidate"])
    sess = find_session(candidate, args.session)
    session = sess["sessionId"]
    OUT.mkdir(parents=True, exist_ok=True)

    full = OUT / "pcb-top-full.png"
    crop = OUT / "pcb-top.png"
    result = {"schema": "cbu-eda-render/1.0",
              "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "candidate": str(candidate),
              "session": session,
              "pcb_uuid": None,
              "method": ("dmt_Pcb.getAllPcbsInfo → dmt_EditorControl.openDocument → "
                         "waitForDocumentReady → zoomToAllPrimitives → "
                         "getCurrentRenderedAreaImage → sys_FileSystem.saveFileToFileSystem"),
              "notes": ["原始图含编辑器标尺/网格；蓝色飞线=未布线 No Connection，不是走线",
                        "这是画布渲染，不是制造 Gerber/贴片图；DRC 未 PASS"],
              "full": None, "crop": None, "step": None, "board_state": {}}

    info = export_render(session, full)
    result["pcb_uuid"] = info.get("pcb_uuid")
    fw, fh = png_size(full)
    result["full"] = {"path": full.relative_to(ROOT).as_posix(), "width": fw, "height": fh,
                      "bytes": full.stat().st_size, "sha256": sha256(full)}

    box = tuple(int(v) for v in args.crop.split(","))
    if len(box) != 4:
        raise SystemExit("--crop 需要 x,y,w,h 四个整数")
    crop_info = crop_board(full, crop, box)  # type: ignore[arg-type]
    cw, ch = png_size(crop)
    result["crop"] = {"path": crop.relative_to(ROOT).as_posix(), "width": cw, "height": ch,
                      "bytes": crop.stat().st_size, "sha256": sha256(crop),
                      "box": crop_info}

    drc = json.loads((BASE / "eda/formal-candidate-b6/pcb-drc.json").read_text(encoding="utf-8"))
    applied = json.loads((BASE / "eda/formal-candidate-b6/pcb-applied.json").read_text(encoding="utf-8"))
    result["board_state"] = {
        "components": applied.get("counts", {}).get("components"),
        "nets": applied.get("counts", {}).get("nets"),
        "no_connection": drc.get("no_connection"),
        "spacing_errors": drc.get("spacing_errors"),
        "drc_state": drc.get("state"),
        "state": "PLACED_UNROUTED",
    }

    if not args.skip_step:
        args.step.parent.mkdir(parents=True, exist_ok=True)
        step_info = export_step(session, args.step)
        result["step"] = {"path": str(args.step), "bytes": args.step.stat().st_size,
                          "sha256": sha256(args.step), "size_reported": step_info.get("size"),
                          "committed": False,
                          "note": "32MB 级二进制不入 Git；本回执记哈希，重建命令见脚本"}

    (OUT / "pcb-eda-render.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "crop": result["crop"], "step": result["step"],
                      "board_state": result["board_state"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
