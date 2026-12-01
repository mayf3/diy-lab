#!/usr/bin/env python3
"""PCB R1 回执与封装登记一致性门禁。

R1 的验收范围是“官方器件 + 网络导入 + 放置 + 板框”，不是可制造板：
- 回执必须是 PLACEMENT_PASS，且 manufacturable=false、scope 明示未布线；
- DRC 只允许 No Connection（部分装配），任何 Spacing/其他违例都 FAIL；
- 空板（0 器件）即使 DRC 返回 passed 也 FAIL；
- 33 个 ref 的封装原文 sha256 必须与登记表逐条一致（同一 C 号只抓一次）。

运行：python3 scripts/check_pcb_r1.py
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"


def sha_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def source_uuid(p: Path) -> str | None:
    """取封装原文 DOCHEAD 的 uuid，用于确认归档原文与当前库器件是同一封装。"""
    try:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        _, body = first.split("||", 1)
        return json.loads(body.rstrip("|")).get("uuid")
    except (IndexError, ValueError, json.JSONDecodeError):
        return None


def expected_family(matrix: dict) -> list[str]:
    rows = matrix["rows"]
    fam = [r for r in rows if r["status"] == "VERIFIED" and r["c_number"]
           and (r["package"] in ("0402", "0805") or "圆柱" in r["package"]
                or r["identity"].startswith(("resistor", "capacitor")))]
    seen, out = set(), []
    for r in fam:
        if r["ref"] not in seen:
            seen.add(r["ref"])
            out.append(r["ref"])
    return out


def main() -> int:
    r = json.loads((EDA / "pcb-r1/receipt.json").read_text(encoding="utf-8"))
    g = json.loads((EDA / "footprints/registry.json").read_text(encoding="utf-8"))
    n = json.loads((EDA / "netlist.json").read_text(encoding="utf-8"))
    m = json.loads((EDA / "selection-matrix.json").read_text(encoding="utf-8"))
    errors: list[str] = []

    def want(cond: bool, label: str) -> None:
        if not cond:
            errors.append(label)

    fam = expected_family(m)
    fam_set = set(fam)
    count = len(fam)
    model_pads = {d["ref"]: len(d["pins"]) for d in n["devices"]}
    expected_pads = sum(model_pads[ref] for ref in fam if ref in model_pads)

    # 1. 回执口径
    want(r.get("schema") == "cbu-pcb-r1/1.1", f"schema={r.get('schema')!r}")
    want(r.get("result") == "PLACEMENT_PASS", f"result={r.get('result')!r}")
    want(r.get("manufacturable") is False, "manufacturable 必须为 false")
    scope = str(r.get("result_scope") or "")
    want("unrouted" in scope and "No Connection" in scope, "result_scope 未声明未布线")
    drc_scope = str(r.get("drc_scope") or "")
    want("No Connection" in drc_scope and "spacing" in drc_scope, "drc_scope 未声明 No Connection/spacing")
    want(r.get("inputs", {}).get("model_sha256") == sha_file(EDA / "netlist.json"),
         "model_sha256 与当前 eda/netlist.json 不一致")
    want(r.get("inputs", {}).get("selection_matrix_sha256") == sha_file(EDA / "selection-matrix.json"),
         "selection_matrix_sha256 与当前矩阵不一致")

    # 2. 数量与逐引脚
    want(r.get("family", {}).get("count") == count, f"family.count != {count}")
    want(set(r.get("family", {}).get("refs") or []) == fam_set, "family.refs 与选型矩阵无源族不一致")
    want(set(g.get("entries") or {}) == fam_set, "registry 条目与 family.refs 不一致")
    steps = r.get("steps") or {}
    want(steps.get("resolved") == count, f"resolved={steps.get('resolved')} != {count}")
    imp = steps.get("imported") or {}
    want(imp.get("comps") == count, f"imported.comps={imp.get('comps')} != {count}")
    want(imp.get("pads") == expected_pads, f"imported.pads={imp.get('pads')} != {expected_pads}")
    final = steps.get("final") or {}
    want(final.get("components") == count, f"final.components={final.get('components')} != {count}")
    want(final.get("pads") == expected_pads, f"final.pads={final.get('pads')} != {expected_pads}")
    want((steps.get("readback") or {}).get("mismatch") == {}, "readback.mismatch 非空")
    want((steps.get("readback") or {}).get("components") == count, "readback.components 不一致")
    want(final.get("step_bytes", 0) > 1000, f"STEP 过小: {final.get('step_bytes')}")

    # 3. 布局/间距/预览
    lay = steps.get("layout_positions") or {}
    want(lay.get("checked") == count, f"layout.checked={lay.get('checked')} != {count}")
    want(lay.get("bad") == {}, "layout.bad 非空")
    want(lay.get("out_of_board") == {}, "layout.out_of_board 非空")
    sp = r.get("spacing") or {}
    want(sp.get("close_pairs") == 0, f"spacing.close_pairs={sp.get('close_pairs')}")
    want(sp.get("orphans") == 0, f"spacing.orphans={sp.get('orphans')}")
    want(sp.get("board") is True, "spacing.board 未确认板框")
    want(r.get("preview_out_of_board") == 0, f"preview_out_of_board={r.get('preview_out_of_board')}")

    # 4. DRC：只允许 No Connection
    drc = final.get("drc") or {}
    viol = drc.get("violations")
    want(isinstance(viol, list), "DRC violations 缺失")
    viol = viol if isinstance(viol, list) else []
    other = [v for v in viol if "Connection" not in str((v or {}).get("errorType"))]
    want(not other, f"DRC 存在 No Connection 之外的违例: {other[:2]}")
    br = r.get("drc_breakdown") or {}
    want(br.get("total") == len(viol), f"drc_breakdown.total={br.get('total')} != {len(viol)}")
    want(br.get("spacing") == 0, f"drc_breakdown.spacing={br.get('spacing')}")
    want(br.get("no_connection") == len(viol), "drc_breakdown.no_connection 与违例数不一致")
    want(final.get("drc_board_pass") == bool(drc.get("pass") and count > 0),
         "drc_board_pass 口径不一致（空板不得算板级 DRC 通过）")
    if count == 0:
        errors.append("空板：0 器件不得出回执")

    # 5. 封装登记：sha/回读/来源
    src_dir = EDA / "footprints/sources"
    fp_sources = steps.get("footprint_sources") or {}
    want(steps.get("footprint_source_mode") == "archived-preferred",
         "steps.footprint_source_mode 未声明 archived-preferred")
    for ref in sorted(fam_set):
        e = g["entries"].get(ref) or {}
        c = e.get("c_number")
        want(e.get("c_number") == next((x["c_number"] for x in m["rows"] if x["ref"] == ref), None),
             f"{ref}: c_number 与矩阵不一致")
        src = src_dir / f"{c}-footprint.txt"
        want(src.exists(), f"{ref}: 缺封装原文 {src.name}")
        if src.exists():
            sha = sha_file(src)
            want(e.get("footprint_source_sha256") == sha, f"{ref}: 封装 sha256 与原文不一致")
            want(fp_sources.get(c) == sha, f"{ref}: steps.footprint_sources[{c}] 不一致")
            want(e.get("footprint_source_file") == f"footprints/sources/{c}-footprint.txt",
                 f"{ref}: footprint_source_file 不一致")
            want(e.get("footprint_source_mode") == "archived-preferred",
                 f"{ref}: footprint_source_mode 未声明 archived-preferred")
            want(source_uuid(src) == e.get("footprint_uuid"),
                 f"{ref}: 归档原文 uuid 与当前 footprint_uuid 不一致（库已更新，"
                 f"删除 sources/{c}-footprint.txt 刷新）")
        for key in ("device_uuid", "symbol_uuid", "footprint_uuid", "source", "retrieved"):
            want(bool(e.get(key)), f"{ref}: 缺 {key}")
        rb = e.get("readback") or {}
        pads = rb.get("pads") or []
        want(len(pads) == model_pads.get(ref, -1), f"{ref}: 回读焊盘数 {len(pads)} != 模型")
        want(all(str(p.get("net") or "").strip() for p in pads), f"{ref}: 存在空网络焊盘")

    # 6. 渲染状态：失败不得留 0 字节文件
    render = r.get("render_status")
    want(render in ("captured", "failed"), f"render_status={render!r}")
    render_file = EDA / "pcb-r1/PCB-r1-render.png"
    if render == "failed":
        want(final.get("render_bytes") == 0, "render_status=failed 但 render_bytes 非 0")
        want(not render_file.exists(), "render_status=failed 但仍有渲染文件")
    else:
        want(render_file.exists() and render_file.stat().st_size > 0, "render_status=captured 但文件缺失")
    for p in (EDA / "pcb-r1").glob("*"):
        if p.is_file() and p.name != "receipt.json":
            want(p.stat().st_size > 0, f"0 字节工件: {p.name}")

    if errors:
        print(f"[FAIL] PCB R1 回执/登记一致性: {len(errors)} 项")
        for e in errors[:16]:
            print("  !", e)
        return 1
    print(f"[PASS] PCB R1：{count} 器件 / {expected_pads} 焊盘 / {br.get('no_connection', 0)} 条"
          f" No Connection（未布线，manufacturable=false）；封装登记 {len(fam_set)} ref 哈希一致")
    return 0


if __name__ == "__main__":
    sys.exit(main())
