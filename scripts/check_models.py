#!/usr/bin/env python3
"""模型层检查汇总：电源预算 / 接口 / 架构 / 机械参数。

每个脚本必须真实执行并通过；任一失败即整体失败。
本命令属于“重新生成”级操作：会写回模型 JSON。
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "source-data/christmas-buddy"
PY = sys.executable

STEPS = [
    ("电源预算", BASE / "power/power_budget.py"),
    ("接口定义", BASE / "interfaces/interfaces.py"),
    ("架构比较", BASE / "architecture/architecture.py"),
    ("机械参数", BASE / "mech/params.py"),
]

ok = True
for name, script in STEPS:
    if not script.is_file():
        print(f"[FAIL] {name}: missing {script.relative_to(ROOT)}")
        ok = False
        continue
    proc = subprocess.run([PY, str(script)], capture_output=True, text=True, cwd=str(ROOT), timeout=300)
    tail = (proc.stdout + proc.stderr).strip().splitlines()
    print(f"[{'PASS' if proc.returncode == 0 else 'FAIL'}] {name}: {tail[-1][:120] if tail else ''}")
    ok = ok and proc.returncode == 0
print("结果:", "ALL PASS" if ok else "FAIL")
sys.exit(0 if ok else 1)
