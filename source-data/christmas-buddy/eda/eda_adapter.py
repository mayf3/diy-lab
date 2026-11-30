#!/usr/bin/env python3
"""Christmas Buddy · EDA Adapter（嘉立创EDA专业版 本地 .eprj3 工程的可复用编程接口）。

Phase 5 Batch 2：把 T11/T12 探索期的一次性手工操作固化为可复现代码，
使任何 checkout 都能：创建工程 → 构造骨架 → 写入 SYMBOL/DEVICE/COMPONENT →
网络连接 → 保存/重开 → 导出网表 → 工程快照/恢复（不依赖任何临时会话的手工操作）。

依据的实测事实（Phase 5 T11/T12，2026-11-29）：
  1. `.eprj3` 文件夹化工程：索引 JSON 是唯一需要预先存在的文件（官方 doc format）。
  2. 编辑器 `open --path <工程>.eprj3` 接受手工引导的工程（需 profile/default_sheet 一致）。
  3. **文档流顺序是硬约束**：全部 SYMBOL/DEVICE 文档必须位于图页 DOCHEAD 之前，
     否则被静默忽略（T11 第一轮失败根因）。
  4. 页内实例属性用 `parentId` = COMPONENT id 绑定（Designator/Device/Name 等）。
  5. Source API 三段寻址：`{projectId, schematicName, pageName}` + 业务字段；
     `sch_SourcePrimitiveWire.add` 支持 `net`（网络名直连）；组件放置要求
     `libraryUuid` 非空——本适配器改为**磁盘直写 COMPONENT 记录**（不依赖云库）。
  6. 双向同步：编辑器打开期间磁盘编辑自动重载，编辑器保存自动落盘；
     会话关闭后重开会重新物化。

CLI 约定（本机实测 V4.1.105）：
  LCEDA-Pro open --path <x.eprj3> [--headless true]   → 返回会话（进程保持存活）
  LCEDA-Pro session list / session close --session <id>
  LCEDA-Pro invoke --session <id> [--timeout ms] --code <async body> | --code-file <f>

运行环境：Python 3.14（Phase 5 固定验证环境，见 eda/tool-versions.json）。
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

EDA_CLI = os.environ.get(
    "CBU_EDA_CLI", "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro")
EDIT_VERSION = "4.1.105"

# ---------------- 基础工具 ----------------

def u16() -> str:
    """16 位 hex 标识（与官方样张一致）。"""
    return secrets.token_hex(8)


def rec(head: dict, body: dict) -> str:
    """一条 eprj3 线格式记录：`<head>||<body>|`。"""
    return json.dumps(head, ensure_ascii=False) + "||" + json.dumps(body, ensure_ascii=False) + "|"


def now_ms() -> int:
    return int(time.time() * 1000)

# ---------------- 工程创建与骨架 ----------------

@dataclass
class ProjectUuids:
    board: str
    schematic: str
    sheet: str
    pcb: str
    project: str = ""  # 编辑器加载后由 getCurrentProjectInfo 取得


def create_project(dest_dir: str | Path, name: str, content: str,
                   user_uuid: str = "local-user") -> tuple[Path, ProjectUuids]:
    """创建最小 .eprj3 工程（索引 JSON 是唯一需要预先存在的文件）。"""
    root = Path(dest_dir)
    root.mkdir(parents=True, exist_ok=True)
    uuids = ProjectUuids(board=u16(), schematic=u16(), sheet=u16(), pcb=u16())
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    index = {
        "name": name,
        "owner_uuid": user_uuid,
        "creator_uuid": user_uuid,
        "created_at": now,
        "updated_at": now,
        "modifier_uuid": user_uuid,
        "content": content,
        "archive": False,
        "cbb_project": 0,
        "thumb": "",
        "ticket": 1,
        "g_ticket": 1,
        "boards": [],
        "block_symbol_attrs_groups": {},
        "default_sheet": uuids.sheet,
        "branch_uuid": "",
        "pcb_count": 0,
        "format": "folder",
        "profile": {
            "boards": {uuids.board: {"uuid": uuids.board, "title": "Board1", "zIndex": 1}},
            "schematics": {uuids.schematic: {"uuid": uuids.schematic, "name": "Schematic1",
                                              "board": uuids.board, "source": "",
                                              "version": "0", "updateTime": 0}},
            "sheets": {uuids.sheet: {"uuid": uuids.sheet, "title": "P1",
                                      "schematic_uuid": uuids.schematic, "zIndex": 1,
                                      "source": "", "version": "0", "updateTime": 0}},
            "pcbs": {uuids.pcb: {"uuid": uuids.pcb, "title": "PCB1", "board": uuids.board,
                                  "parent_uuid": "", "source": "", "version": "0",
                                  "updateTime": 0}},
            "panels": {}, "blockSymbols": {},
            "owner": {"uuid": user_uuid},
            "simSchematics": {}, "simulations": {},
        },
        "config": {"defaultSheet": uuids.sheet,
                   "settings": {"UNIVERSAL": {"dataType": "UNIVERSAL",
                                              "data": {"allowLibRename": True,
                                                       "defaultNetName": True,
                                                       "wireMultipleNet": True}}},
                   },
    }
    p = root / f"{name}.eprj3"
    p.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return p, uuids


def ensure_skeleton(project_dir: str | Path, uuids: ProjectUuids,
                    client: str | None = None) -> dict[str, Path]:
    """写 sch/pcb 文档骨架（DOCHEAD+META 最小文档；与官方样张字段一致）。"""
    root = Path(project_dir)
    now = now_ms()
    client = client or u16()

    def head(doc_type: str, uuid: str) -> dict:
        return {"docType": doc_type, "client": client, "uuid": uuid,
                "updateTime": now, "version": str(now), "editVersion": EDIT_VERSION,
                "user": {}}

    sch_dir = root / "sch" / "Schematic1"
    sch_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, Path] = {}
    files["ecfg"] = sch_dir / "Schematic1.ecfg"
    files["ecfg"].write_text(rec({"type": "DOCHEAD"}, head("SCH", uuids.schematic)) + "\n" +
                             rec({"type": "META", "ticket": 2, "id": "META"},
                                 {"title": "Schematic1", "source": "",
                                  "board": uuids.board, "zIndex": None}) + "\n", encoding="utf-8")
    files["esch2"] = sch_dir / "P1.esch2"
    files["esch2"].write_text(rec({"type": "DOCHEAD"}, head("SCH_PAGE", uuids.sheet)) + "\n" +
                              rec({"type": "META", "ticket": 2, "id": "META"},
                                  {"title": "P1", "schematic": uuids.schematic,
                                   "source": "", "zIndex": 1}) + "\n", encoding="utf-8")
    pcb_dir = root / "pcb"
    pcb_dir.mkdir(exist_ok=True)
    files["epcb2"] = pcb_dir / "PCB1.epcb2"
    files["epcb2"].write_text(rec({"type": "DOCHEAD"}, head("PCB", uuids.pcb)) + "\n" +
                              rec({"type": "META", "ticket": 4, "id": "META"},
                                  {"title": "PCB1", "parent": "", "source": "",
                                   "board": uuids.board, "zIndex": None}) + "\n", encoding="utf-8")
    return files

# ---------------- 符号 / 器件 / 实例 / 导线（记录生成器） ----------------

@dataclass
class SymbolSpec:
    ref: str                     # 器件名/位号基（如 U1）
    part: str = ""               # 显示名（如 "Raspberry Pi Zero 2 W"）
    pins: list = field(default_factory=list)  # [{"name":..., "number":..., "net":...}]

def symbol_device_records(spec: SymbolSpec, sym_uuid: str, dev_uuid: str,
                          ticket_start: int = 1000) -> tuple[list[str], dict]:
    """生成一个器件的 SYMBOL + DEVICE 文档记录（矩形符号、双列引脚）。
    返回 (records, geometry)。geometry 供实例摆放与导线坐标计算。"""
    PITCH, PLEN = 10, 10
    n = len(spec.pins)
    n_l = (n + 1) // 2
    rows = max(n_l, 1)
    W = max(80, 8 * max((len(str(p["name"])) for p in spec.pins), default=4) + 20)
    H = (rows + 1) * PITCH
    part_id = f"{spec.ref}.1"
    T = [ticket_start]
    def t():
        T[0] += 1; return T[0]
    out = []
    out.append(rec({"type": "DOCHEAD"}, {"docType": "SYMBOL", "client": u16(),
                    "uuid": sym_uuid, "updateTime": now_ms(), "version": str(now_ms()),
                    "editVersion": EDIT_VERSION, "user": {}}))
    out.append(rec({"type": "META", "ticket": t(), "id": "META"},
        {"title": spec.ref, "description": "", "tags": [], "docType": 2, "source": ""}))
    out.append(rec({"type": "CANVAS", "ticket": t(), "id": "CANVAS"},
        {"originX": 0, "originY": 0, "yAxisDirection": "up"}))
    out.append(rec({"type": "PART", "ticket": t(), "id": part_id},
        {"BBOX": [-W // 2, -H // 2, W // 2, H // 2], "title": part_id}))
    base = {"partId": part_id, "groupId": "", "locked": False, "zIndex": 0, "parentId": "",
            "key": "", "value": "", "keyVisible": False, "valueVisible": False, "x": None,
            "y": None, "rotation": 0, "color": None, "fillColor": None, "fontFamily": None,
            "fontSize": None, "strikeout": False, "underline": False, "italic": False,
            "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
            "yAxisDirection": "up"}
    z = 1
    for key, val in (("Symbol", spec.ref), ("Designator", spec.ref + "?")):
        aid = u16(); z += 1
        out.append(rec({"type": "ATTR", "ticket": t(), "id": aid},
                       dict(base, zIndex=z, key=key, value=val)))
    out.append(rec({"type": "ELE_PLACEHOLDER", "ticket": t(), "id": "ph-rect"},
                   {"dataType": "RECT", "max": 2}))
    z += 1
    out.append(rec({"type": "RECT", "ticket": t(), "id": "sym-rect"},
        {"partId": part_id, "groupId": "", "locked": False, "zIndex": z,
         "dotX1": -W // 2, "dotY1": -H // 2, "dotX2": W // 2, "dotY2": H // 2,
         "radiusX": 0, "radiusY": 0, "rotation": 0, "strokeColor": None, "strokeStyle": None,
         "fillColor": None, "strokeWidth": None, "fillStyle": None, "yAxisDirection": "up"}))
    pin_geo = []
    top = (rows - 1) * PITCH / 2
    for i, p in enumerate(spec.pins):
        if i < n_l:
            px, py, rot = -(W // 2 + PLEN), top - i * PITCH, 0
        else:
            px, py, rot = (W // 2 + PLEN), top - (i - n_l) * PITCH, 180
        pin_geo.append({"name": str(p["name"]), "number": str(p.get("number", p["name"])),
                        "net": str(p.get("net", "")), "x": px, "y": py, "rot": rot})
        out.append(rec({"type": "ELE_PLACEHOLDER", "ticket": t(), "id": f"ph-{spec.ref}-{i}"},
                       {"dataType": "PIN", "max": i + 1}))
        pid = f"{spec.ref}-pin{i}"; z += 1
        out.append(rec({"type": "PIN", "ticket": t(), "id": pid},
            {"partId": part_id, "groupId": "", "locked": False, "zIndex": z, "display": True,
             "x": px, "y": py, "length": PLEN, "rotation": rot, "color": None,
             "pinShape": "NONE", "yAxisDirection": "up"}))
        for key, val, vis, align in (("Pin Name", str(p["name"]), True, "LEFT_BOTTOM"),
                                     ("Pin Number", str(p.get("number", p["name"])), True,
                                      "RIGHT_BOTTOM"),
                                     ("Pin Type", "Undefined", False, "LEFT_BOTTOM")):
            aid = u16(); z += 1
            out.append(rec({"type": "ATTR", "ticket": t(), "id": aid},
                dict(base, zIndex=z, parentId=pid, key=key, value=val, valueVisible=vis,
                     x=px - (PLEN if rot == 0 else -PLEN), y=py, align=align)))
    out.append(rec({"type": "DOCHEAD"}, {"docType": "DEVICE", "client": u16(),
                    "uuid": dev_uuid, "updateTime": now_ms(), "version": str(now_ms()),
                    "editVersion": EDIT_VERSION, "user": {}}))
    out.append(rec({"type": "META", "ticket": t(), "id": "META"},
        {"title": spec.ref, "tags": [], "source": "", "images": [],
         "attributes": {"Name": (spec.part or spec.ref)[:40], "Designator": spec.ref + "?",
                        "Symbol": sym_uuid,
                        "SymbolName": json.dumps({"name": spec.ref, "uuid": sym_uuid,
                                                  "source": ""}),
                        "Footprint": "", "FootprintName": None,
                        "Description": "custom symbol v0.1 · " + (spec.part or spec.ref)[:40]}}))
    geom = {"W": W, "H": H,
            "pins": [{"name": g["name"], "net": g["net"], "x": g["x"], "y": g["y"],
                      "rot": g["rot"]} for g in pin_geo]}
    return out, geom

def component_records(ref: str, dev_uuid: str, geom: dict, x: float, y: float,
                      part: str = "", z_index: int = 100,
                      bind: dict | None = None) -> list[str]:
    """页内组件实例 + parentId 绑定属性（Designator/Device/Name）。

    bind（可选，官方库关联，格式学自 pro-sch 源码与真实导出）：
      {"device": {name,uuid,source}, "footprint": {name,uuid,source}}
    写入 attrs.Devices / attrs.Footprints / attrs.DeviceName / attrs.FootprintName，
    并追加 ATTR(key=Footprint) 供“原理图导入变更”解析封装。
    """
    cid = u16()
    attrs = {"Footprints": "[]", "Devices": "[]",
             "DeviceName": json.dumps({"name": ref, "uuid": dev_uuid, "source": ""}),
             "FootprintName": None}
    if bind:
        dev = bind.get("device") or {}
        fp = bind.get("footprint") or {}
        if dev:
            attrs["Devices"] = json.dumps([dev])
            attrs["DeviceName"] = json.dumps(dev)
        if fp:
            attrs["Footprints"] = json.dumps([fp])
            attrs["FootprintName"] = json.dumps(fp)
    out = [rec({"type": "COMPONENT", "ticket": 5000 + int(abs(x)) % 100000, "id": cid},
        {"partId": f"{ref}.1", "x": x, "y": y, "rotation": 0, "isMirror": False,
         "attrs": attrs, "zIndex": z_index, "yAxisDirection": "up"})]
    inst = {"x": None, "y": None, "rotation": 0, "color": None, "fontFamily": None,
            "fontSize": None, "fontWeight": None, "italic": None, "underline": None,
            "align": "LEFT_BOTTOM", "keyVisible": None, "valueVisible": None,
            "fillColor": None, "parentId": cid, "locked": False, "yAxisDirection": "up"}
    pairs = [("Designator", ref), ("Device", (bind or {}).get("device", {}).get("uuid")
                                    or dev_uuid), ("Name", (part or ref)[:40])]
    if bind and (bind.get("footprint") or {}).get("uuid"):
        pairs.append(("Footprint", bind["footprint"]["uuid"]))
    for z, (key, val) in enumerate(pairs, start=1):
        out.append(rec({"type": "ATTR", "ticket": 6000 + int(abs(x)) % 100000 + z, "id": u16()},
                       dict(inst, key=key, value=val, zIndex=z)))
    return out

def wire_records(points: list[tuple[float, float]], net: str,
                 ticket_start: int, z_index: int = 2) -> list[str]:
    """连通导线 = 三条记录（schema 学自编辑器自存文件，实测有效）：
    WIRE（头，承载 wireId）→ LINE（lineGroup=wireId 的几何）→ ATTR(key=NET,
    parentId=wireId) 网络名。旧版单条 {"line":..,"net":..} 记录不产生连通性
    ——直接结果：导出网表 net=0（历史 0 网回执保留于 eda/history/）。"""
    wid = u16()
    x1, y1 = points[0]
    x2, y2 = points[-1]
    return [
        rec({"type": "WIRE", "ticket": ticket_start, "id": wid},
            {"groupId": "", "locked": False, "zIndex": z_index}),
        rec({"type": "LINE", "ticket": ticket_start + 1, "id": u16()},
            {"lineGroup": wid, "startX": float(x1), "startY": float(y1),
             "endX": float(x2), "endY": float(y2),
             "strokeColor": None, "strokeStyle": None, "fillColor": None,
             "strokeWidth": None, "fillStyle": None, "yAxisDirection": "up"}),
        rec({"type": "ATTR", "ticket": ticket_start + 2, "id": u16()},
            {"groupId": "", "locked": False, "zIndex": z_index + 1,
             "parentId": wid, "key": "NET", "value": net,
             "keyVisible": False, "valueVisible": True,
             "x": float(x1), "y": float(y1), "rotation": None, "color": None,
             "fillColor": None, "fontFamily": None, "fontSize": None,
             "strikeout": None, "underline": None, "italic": None,
             "fontWeight": None, "align": None, "yAxisDirection": "up"}),
    ]

def build_schematic_file(project_dir: str | Path, uuids: ProjectUuids,
                         specs: list[SymbolSpec], cols: int = 5,
                         col_w: float = 620, row_h: float = 420,
                         binds: dict[str, dict] | None = None) -> dict:
    """整页重建：[每器件 SYMBOL+DEVICE 文档]… + [图页 DOCHEAD+META + COMPONENT+ATTR + WIRE]。
    顺序硬约束：SYMBOL/DEVICE 必须在图页 DOCHEAD 之前（实测事实 3）。"""
    root = Path(project_dir)
    sym_dev: list[str] = []
    page: list[str] = []
    page.append(rec({"type": "DOCHEAD"}, {"docType": "SCH_PAGE", "client": u16(),
                "uuid": uuids.sheet, "updateTime": now_ms(), "version": str(now_ms()),
                "editVersion": EDIT_VERSION, "user": {}}))
    page.append(rec({"type": "META", "ticket": 2, "id": "META"},
                {"title": "P1", "schematic": uuids.schematic, "source": "", "zIndex": 1}))
    instances = []
    ticket = 2000
    for i, spec in enumerate(specs):
        sym_uuid, dev_uuid = u16(), u16()
        recs, geom = symbol_device_records(spec, sym_uuid, dev_uuid, ticket_start=ticket)
        ticket += len(recs) + 10
        sym_dev.extend(recs)
        col, row = i % cols, i // cols
        x, y = col * col_w + 100, -row * row_h
        comp = component_records(spec.ref, dev_uuid, geom, x, y, spec.part,
                                 z_index=100 + i,
                                 bind=(binds or {}).get(spec.ref))
        page.extend(comp)
        for g in geom["pins"]:
            if not g["net"]:
                continue
            ax, ay = x + g["x"], y + g["y"]
            ex = ax - 30 if g["rot"] == 0 else ax + 30
            ticket += 3
            page.extend(wire_records([(ax, ay), (ex, ay)], g["net"], ticket))
        instances.append({"ref": spec.ref, "x": x, "y": y, "pins": geom["pins"]})
    content = "\n".join(sym_dev + page) + "\n"
    p = root / "sch" / "Schematic1" / "P1.esch2"
    p.write_text(content, encoding="utf-8")
    return {"file": str(p), "records": len(sym_dev) + len(page), "instances": instances,
            "bytes": len(content.encode("utf-8"))}

# ---------------- 会话（CLI 子进程封装） ----------------

def _cli(args: list[str], timeout: int = 60) -> dict:
    r = subprocess.run([EDA_CLI, *args], capture_output=True, text=True, timeout=timeout)
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"ok": False, "error": {"message": (r.stdout + r.stderr)[:300]}}

def open_session(project_file: str | Path, headless: bool = True,
                 wait: float = 60.0) -> str:
    """打开工程并返回**就绪**的会话 id。
    实测（V4.1.105）：`open` 可以同步返回 {sessionId}（快速返回）；但工程加载是异步的，
    需轮询 getCurrentProjectInfo 直到非空；旧版行为（open 常驻阻塞）同样兼容。"""
    before = {s["sessionId"] for s in _cli(["session", "list"]).get("value", [])}
    try:
        r = subprocess.run([EDA_CLI, "open", "--path", str(project_file),
                            "--headless", "true" if headless else "false"],
                           capture_output=True, text=True, timeout=wait)
        sid = None
        try:
            payload = json.loads(r.stdout)
            sid = (payload.get("value") or {}).get("sessionId")
        except (ValueError, AttributeError):
            sid = None
    except subprocess.TimeoutExpired:
        sid = None
    if not sid:
        # 兼容阻塞式 open：等待会话表出现新 id
        deadline = time.time() + wait
        while time.time() < deadline:
            for s in _cli(["session", "list"]).get("value", []):
                if s["sessionId"] not in before and s.get("status") == "alive" \
                        and str(project_file) in (s.get("path") or ""):
                    sid = s["sessionId"]
                    break
            if sid:
                break
            time.sleep(2)
    if not sid:
        raise RuntimeError(f"会话未创建；检查 {EDA_CLI}")
    # 等待工程真正加载（beta 时序抖动，实测必须就绪再操作）
    deadline = time.time() + wait
    while time.time() < deadline:
        r2 = invoke(sid, "try { const i = await eda.dmt_Project.getCurrentProjectInfo(); "
                          "return i ? 'ready' : 'loading'; } catch (e) { return 'ERR:' + String(e).slice(0,100); }")
        if r2.get("value") == "ready":
            return sid
        time.sleep(2)
    raise RuntimeError(f"会话 {sid} 存在但工程未在 {wait}s 内就绪")

def close_session(session_id: str) -> None:
    _cli(["session", "close", "--session", session_id])

def invoke(session_id: str, code: str, timeout_ms: int = 60000,
           proc_timeout: int | None = None) -> dict:
    args = ["invoke", "--session", session_id, "--timeout", str(timeout_ms),
            "--code-file", "-"]
    r = subprocess.run([EDA_CLI, *args], input=code, capture_output=True,
                       text=True, timeout=proc_timeout or (timeout_ms / 1000 + 30))
    try:
        return json.loads(r.stdout)
    except Exception:
        return {"ok": False, "error": {"message": (r.stdout + r.stderr)[:300]}}

def get_project_id(session_id: str) -> str:
    code = ("const i = await eda.dmt_Project.getCurrentProjectInfo();"
            "if (!i) throw new Error('工程未加载'); return i.uuid;")
    r = invoke(session_id, code)
    if not r.get("ok"):
        raise RuntimeError(f"取 projectId 失败: {r.get('error')}")
    return r["value"]

def count_components(session_id: str, sheet_uuid: str, attempts: int = 5) -> int:
    """打开图页并回读组件数。beta API/渲染有时序抖动（实测），带重试与激活。"""
    invoke(session_id, f'try {{ await eda.dmt_EditorControl.openDocument("{sheet_uuid}"); '
                        f'return "opened"; }} catch (e) {{ return "ERR: " + String(e); }}')
    for i in range(attempts):
        time.sleep(4 + i * 2)
        invoke(session_id, f'try {{ await eda.dmt_EditorControl.activateDocument("{sheet_uuid}"); '
                            f'return 1; }} catch (e) {{ return 0; }}')
        r = invoke(session_id, "try { const c = await eda.sch_PrimitiveComponent.getAll(); "
                               "return c.length; } catch (e) { return -1; }")
        try:
            n = int(r.get("value"))
        except (TypeError, ValueError):
            n = -1
        if n >= 0:
            return n
    return -1

# ---------------- 真实网表导出与比较 ----------------

def export_netlist(session_id: str, out_path: str | Path,
                   proc_timeout: int = 120, attempts: int = 5) -> dict:
    """从编辑器导出**完整真实网表**（sch_ManufactureData.getNetlistFile，beta）。
    实测：netlist 的 File 是可读的（与 getPngFile 的死壳不同），但 beta API 有
    时序抖动（偶发 undefined）——带就绪重试。"""
    last = None
    for i in range(attempts):
        last = _export_netlist_once(session_id, out_path, proc_timeout)
        if last.get("ok"):
            return last
        time.sleep(4 + i * 2)
    return last


def _export_netlist_once(session_id: str, out_path: str | Path,
                         proc_timeout: int = 120) -> dict:
    code = r'''
try {
  const f = await eda.sch_ManufactureData.getNetlistFile();
  const text = await f.text();
  const CH = 0x8000; let b64 = "";
  const bytes = new Uint8Array(await f.arrayBuffer());
  for (let i = 0; i < bytes.length; i += CH) b64 += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));
  return JSON.stringify({len: text.length, text});
} catch (e) { return JSON.stringify({err: String(e).slice(0, 300)}); }
'''
    r = invoke(session_id, code, timeout_ms=int(proc_timeout * 1000) - 20000,
               proc_timeout=proc_timeout)
    result = {"ok": False, "api": {"ok": r.get("ok")}}
    v = r.get("value")
    if isinstance(v, str):
        try:
            data = json.loads(v)
            if data.get("len", 0) > 0 and not data.get("err"):
                Path(out_path).write_text(data["text"], encoding="utf-8")
                result.update(ok=True, path=str(out_path), chars=data["len"],
                              note="完整真实网表已导出")
            else:
                result["note"] = f"beta API 不可用: {data.get('err', '空')}"
        except Exception:
            result["note"] = f"解析失败: {v[:200]}"
    return result

# ---------------- 快照 / 恢复 ----------------

STRIP_KEYS = {"owner_uuid", "creator_uuid", "modifier_uuid", "user"}

def _strip_account(obj):
    """递归剥离账号/凭证字段（owner/creator/modifier uuid、DOCHEAD.user）。"""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k in STRIP_KEYS:
                if k == "user":
                    out[k] = {}
                else:
                    continue
            else:
                out[k] = _strip_account(v)
        return out
    if isinstance(obj, list):
        return [_strip_account(x) for x in obj]
    return obj

def snapshot(project_dir: str | Path, out_zip: str | Path) -> dict:
    """工程快照：仅收 .eprj3/.ecfg/.esch2/.epcb2/.epan2 与工程配置，剥离账号字段。"""
    root = Path(project_dir)
    name = None
    for f in root.glob("*.eprj3"):
        name = f.stem
    if not name:
        raise FileNotFoundError(f"{root} 下无 .eprj3 索引")
    entries = []
    total = 0
    with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(root.rglob("*")):
            if not f.is_file():
                continue
            if f.suffix not in (".eprj3", ".ecfg", ".esch2", ".epcb2", ".epan2"):
                continue  # 只收工程源文件，不含缓存/会话内容
            rel = f.relative_to(root).as_posix()
            data = f.read_bytes()
            if f.suffix in (".eprj3", ".ecfg", ".esch2", ".epcb2", ".epan2"):
                try:
                    text = data.decode("utf-8")
                    # 逐行剥离 JSON 记录中的账号字段
                    stripped = []
                    for line in text.splitlines():
                        parts = line.split("||")
                        try:
                            h = json.loads(parts[0])
                            b = json.loads(parts[1].rstrip("|")) if len(parts) > 1 else {}
                            h2 = _strip_account(h)
                            b2 = _strip_account(b)
                            stripped.append(json.dumps(h2, ensure_ascii=False) + "||" +
                                            json.dumps(b2, ensure_ascii=False) + "|")
                        except Exception:
                            stripped.append(line)
                    data = "\n".join(stripped).encode("utf-8")
                except UnicodeDecodeError:
                    pass
            z.writestr(rel, data)
            entries.append({"path": rel, "bytes": len(data)})
            total += len(data)
    return {"zip": str(out_zip), "project": name, "entries": entries, "total_bytes": total}

def restore_snapshot(zip_path: str | Path, dest_dir: str | Path) -> Path:
    """恢复快照到独立目录（不进入编辑器工程目录，避免污染）。"""
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)
    eprj = list(dest.glob("*.eprj3"))
    if not eprj:
        raise RuntimeError("恢复结果缺少 .eprj3 索引")
    return dest
