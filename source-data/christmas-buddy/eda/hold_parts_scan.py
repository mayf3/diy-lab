#!/usr/bin/env python3
"""HOLD 件候选扫描（JLC 官方 SMT 检索 API，只读；不采购/下单）。

输出：eda/hold-parts-candidates.json + .md（查询词、C 号、库存、关键参数、数据手册、结论）。
运行：python3 source-data/christmas-buddy/eda/hold_parts_scan.py
"""
from __future__ import annotations

import json
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent
API = ("https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/"
       "selectSmtComponentList")
QUERIES = {
    "L1": ("4.7uH 0630", lambda c: "4.7uH" in (c["attributes"].get("Inductance") or "")),
    "F1": ("SL1206300", None),
    "F2": ("ASMD1812-160", None),
    "F3": ("nSMD075", None),
    "SW": ("TS-1187A-B-A-B", None),
    "J9": ("SH1.0 4P", None),
    "J10": ("PH2.0 6P", None),
    "U5_alt": ("ICS-43434", None),
}
NAMES = {"L1": "功率电感 4.7µH", "F1": "PTC 3A", "F2": "PTC 1.6A", "F3": "PTC 0.75A",
          "SW": "轻触开关 SW1-4/SW6（改用 5.1×5.1）", "J9": "SH1.0-4P", "J10": "PH2.0-6P",
          "U5_alt": "INMP441 替代（ICS-43434）"}
VERDICTS = {
    "L1": "候选 C207840（4.7µH/Isat 9A/Irms 5.5A/38mΩ，库存 15175）→ 可进入官方封装核验",
    "F1": "候选 SL1206300（3A hold/6A trip/6V，库存 3052）→ 进入封装/降额核验",
    "F2": "已转正 C135363 ASMD1812-160（1.6A/8V/1812，库存 3392；官方库封装+3D+导入回读）",
    "F3": "候选 nSMD075（750mA/6V/1206，库存 9702）→ 进入封装核验",
    "SW": "已转正 C318884 TS-1187A-B-A-B（库存 558579，5.1×5.1；装配维仍 HOLD 待按键帽/行程复核）",
    "J9": "候选 C53055320（SH1.0-4P，库存 20911）→ 进入封装核验",
    "J10": "候选 C722765（PH2.0-6P，库存 840）→ 进入封装核验",
    "U5_alt": "ICS-43434 C5656610 库存 8960 → 替代候选可用（引脚兼容性已有 datasheet 记录）",
    "U1": "Raspberry Pi Zero 2 W 非 LCSC 器件：官方/授权代理渠道，保持 HOLD 至采购授权",
}


def query(keyword: str, n: int = 8) -> list:
    req = urllib.request.Request(API, data=json.dumps(
        {"keyword": keyword, "currentPage": 1, "pageSize": n}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read()).get("data") or {}
    return ((data.get("componentPageInfo") or {}).get("list")) or []


def compact(item: dict) -> dict:
    return {"c_number": item.get("componentCode"),
            "model": item.get("componentModelEn"), "stock": item.get("stockCount"),
            "type": item.get("componentTypeEn"),
            "describe": (item.get("describe") or "")[:160],
            "datasheet": item.get("dataManualUrl"), "lcsc": item.get("lcscGoodsUrl"),
            "attributes": {a.get("attribute_name_en"): a.get("attribute_value_name")
                            for a in (item.get("attributes") or [])}}


def main() -> int:
    out = {"schema": "cbu-hold-part-candidates/1.2", "date": date.today().isoformat(),
            "source": API,
            "note": "仅候选检索，未采购未下单；采用前需核封装/机械/参数与官方库覆盖。",
            "verdicts": VERDICTS, "groups": {}}
    for key, (kw, flt) in QUERIES.items():
        try:
            items = query(kw)
        except Exception as e:  # 网络/接口异常如实记录
            out["groups"][key] = {"query": kw, "error": str(e)[:160]}
            continue
        cs = [compact(i) for i in items]
        if flt:
            cs = [c for c in cs if flt(c)]
        out["groups"][key] = {"query": kw, "count": len(cs), "candidates": cs[:5]}
    (HERE / "hold-parts-candidates.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    lines = [f"# HOLD 件候选检索（{date.today().isoformat()}）", "",
              "> 仅候选，未采购/下单；采用前需核封装、机械与参数，并完成官方库覆盖。", ""]
    for key, g in out["groups"].items():
        lines.append(f"## {NAMES.get(key, key)} — 查询 `{g.get('query')}`")
        lines.append(f"**结论**：{VERDICTS.get(key, '—')}")
        if g.get("error"):
            lines += ["", f"检索失败：{g['error']}", ""]; continue
        if g.get("candidates"):
            lines += ["", "| C 号 | 型号 | 库存 | 关键参数 | 数据手册 |", "|---|---|---|---|---|"]
            for c in g["candidates"]:
                a = c["attributes"]
                keys = [(k, v) for k, v in a.items() if any(
                    x in k.lower() for x in ("inductance", "current", "resistance", "voltage",
                                              "power", "rating", "contact", "trip"))]
                pk = "；".join(f"{k}={v}" for k, v in keys[:4])
                lines.append(f"| {c['c_number']} | {c['model']} | {c['stock']} | {pk} | "
                             f"[link]({c['datasheet'] or c['lcsc']}) |")
        lines.append("")
    lines += ["## 总体状态", "",
              "- 已转正并导入 R1：L1 C207840、F1 C70170、F2 C135363、F3 C70078、"
              "J9 C53055320、J10 C722765、U5 ICS-43434、SW1-4/SW6 C318884；",
              "- 剩余 HOLD：U1（Pi Zero 2 W，官方/代理渠道）与 SW1-4/SW6 的装配维"
              "（5.1×5.1 按键帽/行程机械复核）——不采购。"]
    (HERE / "hold-parts-candidates.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({k: len(v.get("candidates", [])) for k, v in out["groups"].items()},
                      ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
