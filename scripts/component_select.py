#!/usr/bin/env python3
"""B2 元件选型：用嘉立创客户端**云库检索**核实 C 编号/封装/3D，不联网猜测。

流程：
1. 读 bom.csv 非 HOLD 行，按关键词表打开 headless 会话批量 ``lib_Device.search``；
2. 规范化匹配（字母数字、大小写不敏感、前缀包含）；
3. 写 ``eda/component-selection.json``：
   - 命中 → ``verified-cloud-library``，记录 supplierId（立创编号）、封装、3D 型号；
   - 未命中/模糊 → 该行改判 HOLD（不得编造编号）；
   - 库存与价格：云库接口不返回 → 一律 ``stock: "未核（禁止据此下单）"``。
4. 回写 bom.csv：命中行在来源列追加立创编号与核验日期；未命中行状态改 HOLD。

诚实边界：supplierId 形如 C9900xxxxxx 的是嘉立创**贴片库**编号；
商城自营 C 编号可能不同——两者都不冒充“已核库存/已核价”。
"""
from __future__ import annotations

import csv
import json
import re
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
BOM = BASE / "bom.csv"
OUT = BASE / "eda/component-selection.json"
CLI = "/Users/yanfenma/.local/bin/lceda-pro"

# BOM id → 云库检索关键词（同一行可多关键词，例如连接器多种座子）
KEYWORDS: dict[str, list[str]] = {
    "B04": ["MAX98357A"],
    "B05": ["ESP32-S3-WROOM-1-N8R2"],
    "B06": ["TPS563201"],
    "B07": ["AMS1117-3.3"],
    "B08": ["INMP441"],
    "B09": ["SN74LVC1T45DBVR"],
    "B10": ["2N7002"],
    "B11": ["SMAJ5.0A"],
    "B12": ["PPTC 0805 3A", "PPTC 1206 1.6A", "PPTC 0805 0.75A"],
    "B13": ["SS-12D00"],
    "B14": ["TS-1187A"],
    "B15": ["USB-C 16Pin 母座 卧贴", "TYPE-C-31-M-12"],
    "B16": ["2x20P 2.54 排母"],
    "B17": ["PH2.0-2P 卧贴", "PH2.0-4P 卧贴", "PH2.0-6P 卧贴"],
    "B18": ["SH1.0-4P 卧贴"],
    "B19": ["4.7uH 一体成型电感 2A"],
    "B03": ["Raspberry Pi Zero 2 W"],
    "B20": ["5.1k 0402", "100k 0402", "470uF 6.3V"],
    "B21": ["470uF 6.3V 固态"],
    "B22": ["28mm 4R 3W 喇叭"],
    "B23": ["SK6812 3x3"],
    "B24": ["SK6812 星形"],
    "B25": ["M2.5 自攻螺丝"],
    "B27": ["5V 3A 电源适配器 认证"],
    "B28": ["PLA 3D打印耗材 1kg"],
}

# 明确不进云库贴片选型的行：整机/五金/声学/耗材/待定参数——诚实 HOLD，不硬凑编号
FORCE_HOLD: dict[str, str] = {
    "B03": "整机模块（Pi Zero 2 W）不经贴片库；采购渠道待核",
    "B12": "PTC 三种规格参数待定（F1/F2/F3 hold 电流），选型后核实",
    "B15": "USB-C 母座横卧型号待结构轮定稿（候选 TYPE-C-31-M-12 已记录）",
    "B16": "2×20P 排母候选 40P HDR 待封装确认",
    "B19": "电感值按 datasheet 公式核定后再选（候选未定）",
    "B22": "28mm 4Ω 3W 喇叭待声学轮定腔体",
    "B23": "SK6812 3×3 模组云库无精确匹配（星形 C9900014122 已记录）",
    "B25": "M2.5 五金件不进贴片库（云库 M2.54x2P 为 2.54mm 排针，非螺丝）",
    "B27": "外置认证电源属整机采购，不经贴片库",
    "B28": "PLA 耗材属打印材料采购，不经贴片库",
}

INVOKE_JS = r"""
const queries = __CLI__.args.queries;
const out = [];
for (const wd of queries) {
  let matches = [];
  let error = null;
  // 云库冷启动：“库列表尚未初始化完成” → 退避重试，最多 ~15s
  for (let attempt = 0; attempt < 30; attempt++) {
    error = null;
    try {
      const r = await eda.lib_Device.search(wd);
      const list = Array.isArray(r) ? r : [];
      matches = list.slice(0, 8).map(function (x) {
        return {name: x.name || "", manufacturerId: x.manufacturerId || "",
                supplier: x.supplier || "", supplierId: x.supplierId || "",
                footprint: x.footprintName || "", model3D: x.model3DName || "",
                symbol: x.symbolName || "", description: x.description || ""};
      });
      break;
    } catch (e) {
      error = String(e && e.message || e);
      if (error.indexOf("初始化") === -1) break;
      await new Promise(function (res) { setTimeout(res, 500); });
    }
  }
  out.push({wd: wd, matches: matches, error: error});
}
return out;
"""


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def run(cmd: list[str], timeout: float) -> dict:
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(f"CLI error: {json.dumps(payload.get('error'), ensure_ascii=False)[:300]}")
    return payload


def search_cloud(queries: list[str]) -> list[dict]:
    opened = run([CLI, "open", "--headless", "true"], timeout=60)
    session = opened["value"]["sessionId"]
    try:
        payload = run([CLI, "invoke", "--session", session, "--code", INVOKE_JS,
                       "--args", json.dumps({"queries": queries}), "--timeout", "180000"],
                      timeout=200)
        return payload["value"]
    finally:
        try:
            subprocess.run([CLI, "session", "close", session, "--destroy"],
                           capture_output=True, text=True, timeout=20)
        except Exception:  # noqa: BLE001
            pass


def classify(keyword: str, matches: list[dict]) -> dict:
    """规范化匹配：以厂商型号（manufacturerId）为主干，避免“螺丝匹配到排针”式假阳性。

    - 主匹配：norm(manufacturerId) 非空，且 startswith(needle) 或包含 needle；
    - 弱匹配（无厂商型号时）：norm(name) 以 needle 开头；
    - 描述字段不参与（广告词太容易假阳性）。
    """
    needle = norm(keyword)
    strong, weak = [], []
    for m in matches:
        primary = norm(m.get("manufacturerId"))
        name = norm(m.get("name"))
        if primary and (primary.startswith(needle) or needle in primary):
            strong.append(m)
        elif not primary and name.startswith(needle):
            weak.append(m)
    return {"keyword": keyword, "matched": bool(strong or weak),
            "matches": (strong or weak)[:4], "strong": bool(strong),
            "pool_size": len(matches)}


def main(argv: list[str]) -> int:
    write_back = "--write-bom" in argv[1:]
    rows = list(csv.DictReader(BOM.read_text(encoding="utf-8").splitlines()))
    needed: dict[str, list[str]] = {}
    for row in rows:
        rid = row.get("id", "")
        if (row.get("采购状态") or "").upper() == "HOLD":
            continue
        if rid in FORCE_HOLD:
            continue
        kws = KEYWORDS.get(rid)
        if kws:
            needed[rid] = kws
    all_queries = sorted({q for kws in needed.values() for q in kws})
    print(f"→ 云库检索 {len(all_queries)} 个关键词 ...")
    raw = {group["wd"]: group for group in search_cloud(all_queries)}

    today = date.today().isoformat()
    selection: dict[str, dict] = {}
    for rid, kws in needed.items():
        parts = []
        ok_all = True
        for kw in kws:
            group = raw.get(kw) or {}
            if group.get("error"):
                parts.append({"keyword": kw, "matched": False, "error": group["error"]})
                ok_all = False
                continue
            result = classify(kw, group.get("matches") or [])
            parts.append(result)
            if not result["matched"]:
                ok_all = False
        verified = ok_all and all(p.get("matches") and p.get("strong", True) for p in parts)
        best = None
        for part in parts:
            for m in part.get("matches") or []:
                best = m
                break
            if best:
                break
        selection[rid] = {
            "status": "verified-cloud-library" if verified else "HOLD",
            "force_hold_reason": FORCE_HOLD.get(rid),
            "keywords": parts,
            "chosen": best,
            "stock": "未核（禁止据此下单）",
            "pricing": "未核",
            "smt": ("云库含封装与 3D（嘉立创贴片库）" if best and best.get("footprint") else "未知"),
            "verified_at": today if verified else None,
            "evidence": "嘉立创客户端 lib_Device.search 云库检索（headless CLI）",
        }

    payload = {
        "schema": "component-selection/1.0",
        "product": "christmas-buddy-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "evidence": "嘉立创客户端云库检索；库存/价格未核，不得下单",
        "parts": selection,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for rid, reason in FORCE_HOLD.items():
        row = next((r for r in rows if r.get("id") == rid), None)
        if row is not None and (row.get("采购状态") or "").upper() == "CHECK":
            selection[rid] = {
                "status": "HOLD", "keywords": [], "chosen": None,
                "force_hold_reason": reason,
                "stock": "未核（禁止据此下单）", "pricing": "未核", "smt": "不适用/待定",
                "verified_at": None, "evidence": "人工判定：不进贴片库选型（诚实 HOLD）",
            }
    verified_count = sum(1 for v in selection.values() if v["status"] == "verified-cloud-library")
    hold_count = sum(1 for v in selection.values() if v["status"] != "verified-cloud-library")
    print(f"[{'PASS' if hold_count == 0 else 'FAIL'}] 选型核实：verified={verified_count} hold={hold_count}")
    for rid, item in selection.items():
        chosen = item.get("chosen") or {}
        print(f"  {rid}: {item['status']} → {chosen.get('supplierId') or '-'} "
              f"{chosen.get('footprint') or ''}")
    print(f"  证据: {OUT.relative_to(ROOT)}")

    if write_back:
        write_bom(rows, selection, today)
        print(f"  bom.csv 已回写（HOLD/编号、核验日期）")
    return 0 if hold_count == 0 else 1


def write_bom(rows: list[dict], selection: dict, today: str) -> None:
    for row in rows:
        rid = row.get("id", "")
        item = selection.get(rid)
        source = row.get("采购链接或来源") or ""
        if item and item["status"] == "verified-cloud-library":
            chosen = item["chosen"]
            cid = chosen.get("supplierId") or ""
            tag = f"；立创编号 {cid}（嘉立创贴片库，{today} 云库检索，库存/价格未核）"
            if cid and cid not in source:
                cleaned = source.replace("（C 编号待核）", "").replace("C 编号待核", "")
                row["采购链接或来源"] = cleaned + tag
        elif item and item["status"] == "HOLD":
            row["采购状态"] = "HOLD"
            if "云库未精确匹配" not in source:
                row["采购链接或来源"] = source + f"；云库未精确匹配 → HOLD（{today}，不得编造编号）"
    fields = list(rows[0].keys())
    with BOM.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
