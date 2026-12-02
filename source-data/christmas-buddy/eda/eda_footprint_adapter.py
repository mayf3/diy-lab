#!/usr/bin/env python3
"""官方库封装适配器（领域适配器，Christmas Buddy / Space Buddy R1 可复用）。

能力（全部走嘉立创 EDA 专业版官方扩展 API，实测 pro-api 0.3.78 / 编辑器 4.1.105）：
- 按 LCSC C 号取官方 Device（含 Symbol/Footprint/3D UUID 与属性）；
- 取官方 Footprint / Symbol 的 document source（真实库文件原文，可存档取证）；
- 在 PCB 中由官方 Device 直接创建真实器件（含 3D 模型绑定），并可设 Designator；
- 回读器件引脚（编号/坐标/旋转/层/网络）；
- 保存 / 重开持久化验证；导出 PCB 网表文件；读取/写入 PCB 网表。

单位约定（实测校准，见 footprint_pilot 回执）：API x/y 单位为 mil；
文件记录（epcb2）为 0.1mil。本模块对外一律使用 **mil**。
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import eda_adapter as EDA  # noqa: E402

# ---------------- 官方库读取 ----------------

def system_library(session_id: str) -> str:
    r = EDA.invoke(session_id, "return await eda.lib_LibrariesList.getSystemLibraryUuid();")
    if not r.get("ok"):
        raise RuntimeError(f"取系统库失败: {r.get('error')}")
    return r["value"]


def fetch_device_by_lcsc(session_id: str, lcsc: str, syslib: str) -> dict | None:
    code = (f'const d = await eda.lib_Device.getByLcscIds(["{lcsc}"], "{syslib}");'
            "return JSON.stringify(d);")
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"getByLcscIds({lcsc}) 失败: {r.get('error')}")
    data = json.loads(r["value"] or "[]")
    if isinstance(data, dict):
        data = [data]
    for entry in data or []:
        props = entry.get("otherProperty") or {}
        if props.get("Supplier Part") == lcsc:
            return entry
    return data[0] if data else None


def fetch_footprint_source(session_id: str, uuid: str, syslib: str) -> str:
    code = (f'const s = await eda.lib_Footprint.getDocumentSource("{uuid}", "{syslib}");'
            "return s;")
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"getFootprintSource({uuid}) 失败: {r.get('error')}")
    return r["value"] or ""


def fetch_symbol_source(session_id: str, uuid: str, syslib: str) -> str:
    code = (f'const s = await eda.lib_Symbol.getDocumentSource("{uuid}", "{syslib}");'
            "return s;")
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"getSymbolSource({uuid}) 失败: {r.get('error')}")
    return r["value"] or ""


# ---------------- PCB 放置与回读 ----------------

def place_component(session_id: str, device: dict, x_mil: float, y_mil: float,
                    rotation_deg: float = 0.0, layer: int = 1,
                    add_into_bom: bool = True) -> str:
    """由官方 Device 在 PCB 创建真实器件，返回 primitiveId。"""
    dev = json.dumps({"libraryUuid": device["libraryUuid"], "uuid": device["uuid"],
                       "name": device.get("name") or ""})
    # 官方包装：create(device, layer, x, y, rotation, lock) 内部即建并返回器件对象
    code = (f'const c = await eda.pcb_PrimitiveComponent.create({dev}, {layer}, '
            f'{x_mil}, {y_mil}, {rotation_deg}, false); '
            'return JSON.stringify({primitiveId: c.getState_PrimitiveId(), '
            'designator: c.getState_Designator()});')
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"place_component 失败: {r.get('error')} {str(r.get('logs'))[:200]}")
    info = json.loads(r.get("value") or "{}")
    return info["primitiveId"]


def set_designator(session_id: str, primitive_id: str, designator: str) -> None:
    code = ('const cs = await eda.pcb_PrimitiveComponent.getAll(); '
            f'const c = (cs || []).find(x => x.getState_PrimitiveId() === "{primitive_id}");'
            'if (!c) throw new Error("component 不存在"); '
            'await c.setAttribute("Designator", '
            f'"{designator}"); return "ok";')
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"set_designator 失败: {r.get('error')} {str(r.get('logs'))[:200]}")


def read_components(session_id: str) -> list[dict]:
    r = EDA.invoke(session_id,
                   'const cs = await eda.pcb_PrimitiveComponent.getAll(); '
                   'const out = []; for (const c of cs) { '
                   'const pid = c.getState_PrimitiveId(); '
                   'let pins = []; try { pins = await eda.pcb_PrimitiveComponent'
                   '.getAllPinsByPrimitiveId(pid); } catch (e) {} '
                   'out.push({primitiveId: pid, designator: c.getState_Designator(), '
                   'name: c.getState_Name(), x: c.getState_X(), y: c.getState_Y(), '
                   'rotation: c.getState_Rotation(), layer: c.getState_Layer(), '
                   'pins: (pins || []).map(p => ({pid: p.getState_PrimitiveId?.() ?? p.primitiveId, num: p.getState_PadNumber?.() ?? p.num, '
                   'x: p.getState_X?.() ?? p.center?.x, y: p.getState_Y?.() ?? p.center?.y, '
                   'rotation: p.getState_Rotation?.() ?? p.rotation, '
                   'layerId: p.getState_Layer?.() ?? p.layerId, '
                   'pad: p.pad ?? null, specialPad: p.specialPad ?? [], '
                   'net: p.getState_Net?.() ?? p.net})) }); } '
                   'return JSON.stringify(out);',
                   timeout_ms=180000, proc_timeout=240)
    if not r.get("ok"):
        raise RuntimeError(f"read_components 失败: {r.get('error')} {str(r.get('logs'))[:200]}")
    return json.loads(r["value"] or "[]")


def save(session_id: str) -> bool:
    r = EDA.invoke(session_id, 'return await eda.pcb_Document.save();',
                   timeout_ms=120000, proc_timeout=180)
    return bool(r.get("ok")) and str(r.get("value")).lower() not in ("false", "null", "")


def _fetch_large_text(session_id: str, code: str, chunk: int = 320000) -> str:
    """invoke 大字符串分块取回（G5 实测 300–400KB/次安全）。"""
    r = EDA.invoke(session_id, code + "\nglobalThis.__bigText = String(__bigText);"
                   "return __bigText.length;", timeout_ms=180000, proc_timeout=240)
    if not r.get("ok"):
        raise RuntimeError(f"大文件导出失败: {r.get('error')}")
    total = int(r["value"])
    parts = []
    for start in range(0, total, chunk):
        rr = EDA.invoke(session_id,
                        f"return globalThis.__bigText.slice({start}, {start + chunk});",
                        timeout_ms=120000, proc_timeout=180)
        if not rr.get("ok"):
            raise RuntimeError(f"分块读取失败@{start}: {rr.get('error')}")
        parts.append(rr["value"])
    text = "".join(parts)
    return text[:total]


def export_step(session_id: str, out_path: Path) -> tuple[int, str]:
    """官方 get3DFile 导出 STEP。带重试与参数变体；返回 (字节数, 使用的变体)。"""
    variants = ['[]', '["Component Model"]', '["Component"]']
    last_err = ""
    for attempt in range(3):
        for v in variants:
            code = (f'const f = await eda.pcb_ManufactureData.get3DFile("model","step",{v},'
                    '"Outfit",false); '
                    'if (!f) { __bigText = ""; return JSON.stringify({err: "no file"}); } '
                    'const t = await f.text(); __bigText = t; '
                    '__bigMeta = JSON.stringify({size: f.size, len: t.length}); '
                    'return __bigMeta;')
            try:
                r = EDA.invoke(session_id, code, timeout_ms=180000, proc_timeout=240)
                meta = json.loads(r.get("value") or "{}")
                if meta.get("err"):
                    last_err = f"{v}: {meta['err']}"
                    continue
                total = int(meta.get("len", 0))
                if total <= 0:
                    last_err = f"{v} 空（size 信息见 raw）"
                    continue
                parts = []
                for s0 in range(0, total, 320000):
                    rr = EDA.invoke(session_id,
                                    f"return globalThis.__bigText.slice({s0}, {s0 + 320000});",
                                    timeout_ms=120000, proc_timeout=180)
                    if not rr.get("ok"):
                        raise RuntimeError(f"分块读取失败@{s0}")
                    parts.append(rr["value"])
                text = "".join(parts)[:total]
                if text.startswith("ISO-10303"):
                    Path(out_path).write_bytes(text.encode("utf-8"))
                    return total, v
                last_err = f"{v} 非 STEP 内容: {text[:80]}"
            except (RuntimeError, ValueError, TypeError) as e:
                last_err = f"{v}: {e}"
        time.sleep(4)
    raise RuntimeError(f"STEP 导出失败: {last_err}")


def capture_png(session_id: str, out_path: Path) -> int:
    """当前渲染区真实截图（需先 openDocument）。返回字节数。"""
    code = ('const b = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(); '
            'if (!b) return "ERR: no image"; '
            'const buf = new Uint8Array(await b.arrayBuffer()); '
            'let s = ""; for (let i = 0; i < buf.length; i++) s += String.fromCharCode(buf[i]); '
            '__bigText = btoa(s); return 0;')
    text = _fetch_large_text(session_id, code)
    if text.startswith("ERR"):
        raise RuntimeError(f"截图失败: {text}")
    import base64
    data = base64.b64decode(text)
    Path(out_path).write_bytes(data)
    return len(data)


def get_netlist_text(session_id: str, netlist_type: str = "JLCEDA") -> str:
    code = (f'return await eda.pcb_Net.getNetlist("{netlist_type}");')
    r = EDA.invoke(session_id, code, timeout_ms=120000, proc_timeout=180)
    if not r.get("ok"):
        raise RuntimeError(f"getNetlist 失败: {r.get('error')}")
    return r["value"] or ""


def set_netlist(session_id: str, netlist_text: str, netlist_type: str = "JLCEDA") -> bool:
    payload = json.dumps(netlist_text)
    code = f'return await eda.pcb_Net.setNetlist("{netlist_type}", {payload});'
    r = EDA.invoke(session_id, code, timeout_ms=180000, proc_timeout=240)
    if not r.get("ok"):
        raise RuntimeError(f"setNetlist 失败: {r.get('error')} {str(r.get('logs'))[:200]}")
    return True


def export_netlist_file(session_id: str, out_path: Path) -> int:
    """pcb_ManufactureData.getNetlistFile（beta）导出 PCB 网表 JSON。"""
    code = ('const f = await eda.pcb_ManufactureData.getNetlistFile(); '
            'if (!f) { __bigText = "ERR: no file"; return 0; } '
            'const t = await f.text(); __bigText = t; return 0;')
    text = _fetch_large_text(session_id, code)
    if text.startswith("ERR") or not text:
        raise RuntimeError(f"PCB 网表导出失败: {text or '空文件'}")
    Path(out_path).write_text(text, encoding="utf-8")
    return len(text)


def wait_ready(session_id: str) -> None:
    for _ in range(30):
        r = EDA.invoke(session_id, "return await eda.dmt_Project.getReadyState();")
        if r.get("ok") and r.get("value") in (True, "true", "ready", 1):
            return
        time.sleep(0.5)
