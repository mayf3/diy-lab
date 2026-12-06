#!/usr/bin/env python3
"""EDA 工程写锁 CLI（薄封装，核心在 kernel/eda_lease.py）。

用法：
  python3 workbench/eda_lease.py status
  python3 workbench/eda_lease.py acquire --holder mayf3 --session <id> --scope write
  python3 workbench/eda_lease.py verify --token <token> --scope write-wire
  python3 workbench/eda_lease.py renew  --token <token>
  python3 workbench/eda_lease.py release --token <token>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from workbench.kernel import eda_lease  # noqa: E402

if __name__ == "__main__":
    sys.exit(eda_lease.main(sys.argv))
