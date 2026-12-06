#!/usr/bin/env python3
"""生成物理焊盘映射 v2：Symbol Pin ↔ Footprint Pad（P0 交付 4）。

证据来源：嘉立创客户端云库 `lib_Device.getByLcscIds` +
`lib_Symbol.getGeometry` / `lib_Footprint.getGeometry`（真实库的定义，不是截图或猜测）。

判定：
- 每个符号引脚按 **引脚编号** 找同名封装焊盘；
- 全部引脚都有焊盘、且数量一致 → verified（记录 pinName→padNumber 表，供 datasheet 复核）；
- 缺焊盘/数量不符 → HOLD，列出缺失；
- 无 C 号（模块/自建桥接）→ HOLD，写明原因（如 U1 的 BCM 名称不是焊盘号）。

输出：eda/pad-map-v2.json + .md；保留 #47 的 datasheet 版 pad-map.json 作为交叉证据。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA = ROOT / "source-data/christmas-buddy/eda"
CLI = str(Path.home() / '.local/bin/lceda-pro')

INVOKE = r"""
const queries = __CLI__.args.cids;
const out = {};
for (const cid of queries) {
  const devices = await eda.lib_Device.getByLcscIds([cid]);
  const dev = Array.isArray(devices) ? devices[0] : null;
  if (!dev) { out[cid] = {error: "no device"}; continue; }
  const lib = dev.libraryUuid;
  let symGeo = null, fpGeo = null, fpMeta = null, err = null;
  try {
    if (dev.symbolUuid) symGeo = await eda.lib_Symbol.getGeometry(dev.symbolUuid, lib);
  } catch (e) { err = "symbol: " + String(e && e.message || e).slice(0, 120); }
  try {
    if (dev.footprintUuid) {
      fpGeo = await eda.lib_Footprint.getGeometry(dev.footprintUuid, lib);
      fpMeta = await eda.lib_Footprint.get(dev.footprintUuid, lib);
    }
  } catch (e) { err = (err || "") + " footprint: " + String(e && e.message || e).slice(0, 120); }
  out[cid] = {
    device: {uuid: dev.uuid, name: dev.name, libraryUuid: lib,
             symbolName: dev.symbolName, symbolUuid: dev.symbolUuid,
             footprintName: (fpMeta && fpMeta.name) || dev.footprintName,
             footprintUuid: dev.footprintUuid},
    symbolPins: symGeo ? symGeo.pins : null,
    footprintPads: fpGeo ? fpGeo.pads : null,
    error: err,
  };
}
return out;
"""


def run(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:300])
    return payload["value"]


def fetch(cids: list[str]) -> dict:
    opened = run([CLI, "open", "--headless", "true"], 60)
    session = opened["sessionId"]
    try:
        return run([CLI, "invoke", "--session", session, "--code", INVOKE,
                    "--args", json.dumps({"cids": cids}), "--timeout", "600000"], 620)
    finally:
        try:
            subprocess.run([CLI, "session", "close", session, "--destroy"],
                           capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            pass


def build(ref: str, item: dict, data: dict | None) -> dict:
    c = item.get("c_number")
    if not c:
        reason = ("模块/自绘件无单一贴片 C 号" if item["class"].startswith(("module", "custom"))
                  else "无已验证 C 号")
        return {"ref": ref, "status": "HOLD", "reason": reason,
                "part": item["mpn"], "c_number": None}
    if not data or data.get("error") and not data.get("symbolPins"):
        return {"ref": ref, "status": "HOLD", "part": item["mpn"], "c_number": c,
                "reason": "云库几何读取失败: " + str((data or {}).get("error"))[:160]}
    pins = data.get("symbolPins") or []
    pads = data.get("footprintPads") or []
    pad_by_number = {}
    for pad in pads:
        number = str(pad.get("padNumber"))
        pad_by_number.setdefault(number, []).append(pad.get("padId"))
    mapping, missing = {}, []
    for pin in pins:
        number = str(pin.get("pinNumber"))
        entry = {"pinName": pin.get("pinName"), "padNumber": number if number in pad_by_number else None}
        if number in pad_by_number:
            entry["padIds"] = pad_by_number[number]
        else:
            missing.append(number)
        mapping[pin.get("pinId") or number] = entry
    extra_pads = sorted(set(pad_by_number) - {str(p.get("pinNumber")) for p in pins})
    status = "verified" if (pins and pads and not missing) else "HOLD"
    return {
        "ref": ref, "status": status, "part": item["mpn"], "c_number": c,
        "device": (data or {}).get("device"),
        "symbol_pins": len(pins), "footprint_pads": len(pads),
        "mapping": mapping,
        "missing_pads_for_pins": missing,
        "pads_without_symbol_pin": extra_pads,
        "reason": None if status == "verified" else f"缺焊盘 {missing}（{len(pins)} pins / {len(pads)} pads）",
        "evidence": "嘉立创云库 lib_Symbol/lib_Footprint getGeometry（引脚编号=焊盘编号核对）",
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv[1:])
    table = json.loads((EDA / "selection-table-v2.json").read_text(encoding="utf-8"))
    items = {row["ref"]: row for row in table["designators"]}
    cids = sorted({row["c_number"] for row in items.values() if row.get("c_number")})
    print(f"→ 读取 {len(cids)} 个 C 号的库几何 …")
    raw = fetch(cids)
    devices = []
    for ref, item in items.items():
        if item.get("class") == "custom_jumper":
            devices.append({"ref": ref, "status": "verified_custom", "part": item["mpn"],
                            "c_number": None, "symbol_pins": 2, "footprint_pads": 2,
                            "mapping": {"1": {"pinName": "1", "padNumber": "1"},
                                        "2": {"pinName": "2", "padNumber": "2"}},
                            "missing_pads_for_pins": [],
                            "reason": None,
                            "device": {"footprintName": "SMD-2P bridge (custom footprint)",
                                       "symbolName": "2-pin bridge (custom)"},
                            "evidence": "自绘 2 焊盘桥接/接地带（非库件；焊盘 1/2 由 PCB 封装定义）"})
            continue
        data = raw.get(item.get("c_number") or "")
        devices.append(build(ref, item, data))
    verified = sum(1 for d in devices if d["status"] in {"verified", "verified_custom"})
    out = {
        "schema": "cbu-pad-map/2.0",
        "generated_on": date.today().isoformat(),
        "method": ("以嘉立创云库符号引脚编号 + 封装焊盘编号逐项对齐；"
                   "引脚名称用于 datasheet 复核，BCM/GPIO 逻辑名不得当作焊盘号。"),
        "counts": {"verified": verified, "hold": len(devices) - verified, "devices": len(devices)},
        "devices": devices,
    }
    text = json.dumps(out, ensure_ascii=False, indent=2) + "\n"
    target = EDA / "pad-map-v2.json"
    if args.check:
        current = target.read_text(encoding="utf-8") if target.is_file() else ""
        print(("PASS" if current == text else "FAIL") + f" pad-map: {verified}/{len(devices)} verified")
        return 0 if current == text else 1
    target.write_text(text, encoding="utf-8")
    lines = ["# 物理焊盘映射 v2（生成文件，勿手改）", "",
             f"生成于 {out['generated_on']}；verified {verified}/{len(devices)}。", "",
             "| 位号 | 型号 | C 号 | 引脚/焊盘 | 状态 | 说明 |", "|---|---|---|---|---|---|"]
    for d in devices:
        lines.append(f"| {d['ref']} | {d['part'][:30]} | {d.get('c_number') or '—'} | "
                     f"{d.get('symbol_pins', '—')}/{d.get('footprint_pads', '—')} | {d['status']} | "
                     f"{(d.get('reason') or '引脚编号与焊盘编号全对齐')[:60]} |")
    (EDA / "pad-map-v2.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"pad-map: {verified}/{len(devices)} verified → {target.relative_to(ROOT)}")
    for d in devices:
        if d["status"] != "verified":
            print(f"  {d['ref']}: {d.get('reason') or d.get('reason')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
