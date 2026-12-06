#!/usr/bin/env python3
"""EDA 工程受控写入入口（A3：任何写入前必须持有租约）。

只支持最小、可审计的两类操作：
  --wire "x1,y1 x2,y2 ..."     页面级导线（端点必须落在真实引脚/导线端点）
  --flag "Ground:GND@x,y"      网络符号（必须锚定导线端点）

默认 dry-run；--write 才真正调用源级 API。写入前：
1. 读取 workspace-register 的工程路径并规范化；
2. verify 租约 token/身份/scope（scope 必须允许 write-wire）；
3. 执行后打印 primitiveId，供回读与证据记录。

用法：
  python3 scripts/eda_connect.py --holder mayf3 --session <sid> --token <t> \
      --wire "20,0 380,0" --write
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from workbench.kernel import eda_lease  # noqa: E402

CLI = str(Path.home() / '.local/bin/lceda-pro')
BASE = ROOT / "source-data/christmas-buddy"


def project() -> Path:
    register = json.loads((BASE / "eda/workspace-register.json").read_text(encoding="utf-8"))
    return Path(register["project"]["path"]).expanduser()


def invoke(session: str, code: str, timeout: float = 60) -> dict:
    proc = subprocess.run([CLI, "invoke", "--session", session, "--code", code,
                           "--timeout", str(int(timeout * 1000))],
                          capture_output=True, text=True, timeout=timeout + 10)
    payload = json.loads(proc.stdout)
    if not payload.get("ok"):
        raise RuntimeError(json.dumps(payload.get("error"), ensure_ascii=False)[:300])
    return payload["value"]


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--holder", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--token", required=True)
    parser.add_argument("--project", type=Path, default=None)
    parser.add_argument("--wire", action="append", default=[],
                        help='点序列 "x1,y1 x2,y2 ..."')
    parser.add_argument("--flag", action="append", default=[],
                        help='"Ground:GND@x,y" 或 "Power:3V3_MCU@x,y"')
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv[1:])

    target = args.project or project()
    lease = eda_lease.EdaLease()
    try:
        lease.verify(target, args.token, "write-wire")
        holder = lease.status(target)
        if holder.get("holder") != args.holder:
            raise eda_lease.LeaseError("holder_mismatch",
                                       f"token 属于 {holder.get('holder')}，不是 {args.holder}")
    except eda_lease.LeaseError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "error": str(exc)}, ensure_ascii=False))
        return 1

    register = json.loads((BASE / "eda/workspace-register.json").read_text(encoding="utf-8"))
    proj_uuid = register["project"]["uuids"]["project"]
    schematic = "Schematic1"
    page = "P1"
    plan = {"project": str(target), "wires": args.wire, "flags": args.flag, "write": args.write}
    if not args.write:
        print(json.dumps({"ok": True, "dry_run": True, "plan": plan,
                          "lease": {"holder": holder["holder"], "scope": holder["scope"]}},
                         ensure_ascii=False, indent=2))
        return 0

    out = {"wires": [], "flags": []}
    for spec in args.wire:
        points = [[float(v) for v in pair.split(",")] for pair in spec.split()]
        code = (f'return await eda.sch_SourcePrimitiveWire.add({{projectId:"{proj_uuid}",'
                f'schematicName:"{schematic}",pageName:"{page}",line:{json.dumps(points)}}});')
        out["wires"].append(invoke(args.session, code))
    for spec in args.flag:
        kind_net, xy = spec.split("@", 1)
        kind, net = kind_net.split(":", 1)
        x, y = [float(v) for v in xy.split(",")]
        code = (f'return await eda.sch_SourcePrimitiveComponent.addNetFlag({{projectId:"{proj_uuid}",'
                f'schematicName:"{schematic}",pageName:"{page}",type:"{kind}",net:"{net}",'
                f'x:{x},y:{y},rotation:180}});')
        out["flags"].append(invoke(args.session, code))
    print(json.dumps({"ok": True, "plan": plan, "result": out}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
