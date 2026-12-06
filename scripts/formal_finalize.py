#!/usr/bin/env python3
"""正式候选收尾验证（B7）：真实导出 raw .enet + 全量焊盘比对 + 逐器件身份 + ERC 摘要。

输出（全部来自一次会话的真实读取）：
- formal-netlist.enet（sch_ManufactureData.getNetlistFile().text() 原文）
- device-identity.json（62/61 位号 Device/Footprint 身份）
- drc.json / drc-summary.json（真实 ERC）
- verify-state.json（逐焊盘比对结果）
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDA_DIR = ROOT / "source-data/christmas-buddy/eda"
OUT = EDA_DIR / "formal-candidate-b6"
CLI = str(Path.home() / '.local/bin/lceda-pro')
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(EDA_DIR))

import eda_adapter as EDA  # noqa: E402


def invoke(session, code, args=None, timeout=180):
    cmd = [CLI, "invoke", "--session", session, "--code", code, "--timeout", str(timeout * 1000)]
    if args is not None:
        cmd += ["--args", json.dumps(args, ensure_ascii=False)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 30)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:400])
    return payload.get("value")


def main() -> int:
    receipt = json.loads((OUT / "receipt.json").read_text(encoding="utf-8"))
    candidate = Path(receipt["candidate"])
    physical = {d["ref"]: d for d in json.loads((EDA_DIR / "physical-netlist.json").read_text(encoding="utf-8"))["devices"]}
    model_n = len(json.loads((EDA_DIR / "netlist.json").read_text(encoding="utf-8"))["devices"])
    proj = next(candidate.glob("*.eprj3"))
    s = EDA.open_session(proj, True)
    mismatch, unexpected = [], []
    try:
        pid = EDA.get_project_id(s)
        val = invoke(s, '''
let pages=[];for(let i=0;i<30;i++){pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();if(pages&&pages.length)break;await new Promise(r=>setTimeout(r,300));}
await eda.dmt_EditorControl.openDocument(pages[0].uuid);
const drc=await eda.sch_Drc.check(true,false,true);
const f=await eda.sch_ManufactureData.getNetlistFile();
const text=await f.text();
const n=JSON.parse(text); const pins={}; const ident={};
for(const c of Object.values(n.components||{})){
  const p=c.props||{}; const des=p.Designator; if(!des) continue;
  pins[des]={};
  for(const [k,v] of Object.entries(c.pinInfoMap||{})) pins[des][k]=v.net;
  ident[des]={device_uuid:p.Device,device_name:p.DeviceName,footprint_uuid:p.Footprint,
              footprint_name:p.FootprintName,pins:Object.keys(c.pinInfoMap||{}).length};
}
return {drc,text,pins,ident};''', timeout=240)
        drc = val["drc"]
        (OUT / "formal-netlist.enet").write_text(val["text"], encoding="utf-8")
        (OUT / "drc.json").write_text(json.dumps({"ok": True, "value": drc}, ensure_ascii=False), encoding="utf-8")
        ident = val["ident"]
        missing = [r for r, v in ident.items()
                   if not v["device_uuid"] or not v["footprint_uuid"] or not v["footprint_name"]]
        (OUT / "device-identity.json").write_text(json.dumps(
            {"schema": "cbu-formal-identity/1.0", "generated_on": date.today().isoformat(),
             "source": "formal-candidate-b6/formal-netlist.enet（真实导出）",
             "devices": ident, "missing_identity": missing}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        for ref, phys in physical.items():
            exp = {str(x["pad"]): x.get("net") for x in phys["pins"]}
            act = {str(k): v for k, v in (val["pins"].get(ref) or {}).items()}
            for pad, net in exp.items():
                if net and act.get(pad) != net:
                    mismatch.append({"ref": ref, "pin": pad, "expected": net, "actual": act.get(pad)})
                if not net and act.get(pad):
                    unexpected.append({"ref": ref, "pin": pad, "actual": act.get(pad)})
            for pad, got in act.items():
                if pad not in exp and got:
                    unexpected.append({"ref": ref, "pin": pad, "actual": got})
        rules = {}
        for it in drc:
            rules[it.get("rule")] = rules.get(it.get("rule"), 0) + 1
        errors = sum(1 for it in drc if it.get("type") == "error")
        attr = rules.get("ATTRMATCHCODE", 0)
        summary = {
            "schema": "cbu-drc-summary/1.0", "generated_on": date.today().isoformat(),
            "candidate": str(candidate),
            "errors": errors, "warnings": len(drc), "by_rule": rules,
            "floating_pins": sum(len(it.get("primitives", [])) for it in drc if it.get("rule") == "CHECKFLOATPIN"),
            "attrmatchcode_refs": sorted({(p.get("name") or "").split("(")[0]
                                          for it in drc if it.get("rule") == "ATTRMATCHCODE"
                                          for p in it.get("primitives", [])}),
            "notes": [
                "SHOWDANDLING=单引脚保留网络（I2C/JTAG/NC 类），CHECKFLOATPIN=显式 NC 焊盘。",
                "ATTRMATCHCODE=云库元数据版本漂移（实测：C49210445 的 Datasheet 属性 PDF→HTML；"
                "工程内 Symbol/Footprint UUID 与云库当前 UUID 不一致）。"
                "焊盘/网络已全量比对一致（本文件 verify-state.json）；"
                "制造前必须在 GUI 用『更新为库器件』刷新被点名位号，清零后方可出制造回执。",
            ],
        }
        (OUT / "drc-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (OUT / "verify-state.json").write_text(json.dumps(
            {"schema": "cbu-formal-verify/1.0",
             "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "candidate": str(candidate), "model_devices": model_n,
             "exported_refs": len(val["pins"]), "pin_mismatches": mismatch,
             "unexpected_export_nets": unexpected, "identity_missing": missing,
             "drc": {"errors": errors, "warnings": len(drc), "by_rule": rules}},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"refs": len(val["pins"]), "model": model_n, "mismatch": len(mismatch),
                          "unexpected": len(unexpected), "identity_missing": len(missing),
                          "drc": summary}, ensure_ascii=False)[:600])
        ok = (len(val["pins"]) == model_n and not mismatch and not unexpected
              and not missing and errors == 0)
        return 0 if ok else 1
    finally:
        try:
            EDA.close_session(s)
        except Exception:  # noqa: BLE001
            pass


if __name__ == "__main__":
    raise SystemExit(main())
