#!/usr/bin/env python3
"""运行受控检查并写回执（重新生成级操作，仅 CLI）。

用法：
  python3 workbench/run_check.py christmas-buddy lean_proof
  python3 workbench/run_check.py christmas-buddy all
  python3 workbench/run_check.py --list

退出码：0 全部 PASS；1 任一 FAIL/TIMEOUT。只运行 workbench/kernel/checks.py
白名单中的命令，不执行任意输入。
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench.kernel import checks, receipts  # noqa: E402


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("project", nargs="?")
    parser.add_argument("check", nargs="?")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--timeout", type=float, default=None)
    args = parser.parse_args(argv[1:])

    if args.list or not args.project:
        for project, items in checks.CHECKS.items():
            print(project)
            for name, spec in items.items():
                print(f"  {name:<24} {spec.get('description', '')}")
        return 0
    if args.project not in checks.CHECKS:
        print(f"unknown project: {args.project}", file=sys.stderr)
        return 2
    names = list(checks.CHECKS[args.project]) if args.check in (None, "all") else [args.check]
    if args.check not in (None, "all") and args.check not in checks.CHECKS[args.project]:
        print(f"unknown check: {args.check}", file=sys.stderr)
        return 2

    failed = 0
    for name in names:
        print(f"→ {args.project}/{name} ...", flush=True)
        receipt = receipts.run_check(ROOT, args.project, name, timeout=args.timeout)
        counts = receipt.get("counts") or {}
        scale = f" ({counts['passed']}/{counts['total']})" if counts.get("total") else ""
        print(f"  {receipt['status']}{scale} in {receipt['duration_s']}s → "
              f"{receipts.receipt_dir(ROOT, args.project) / (name + '.json')}")
        if receipt["status"] != "PASS":
            failed += 1
            tail = receipt.get("output_tail", "").strip().splitlines()
            for line in tail[-8:]:
                print("   ", line)
    print("结果:", "PASS" if failed == 0 else f"{failed} FAILED")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
