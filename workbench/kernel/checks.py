"""检查命令白名单与解释器选择。

工作台**不**开放任意命令执行：HTTP 层只能读状态或记录人工决策；
运行检查必须由本机 CLI（``workbench/run_check.py``）显式发起。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

# 环境合同要求：CAD（cadquery）与 Mistune 在 3.14 上；默认 python3 已漂移到 3.15。
REQUIRED_PYTHON = "3.14"


def preferred_python() -> str:
    explicit = os.environ.get("DIY_WORKBENCH_PYTHON")
    if explicit and Path(explicit).exists():
        return explicit
    candidate = Path(f"/opt/homebrew/bin/python{REQUIRED_PYTHON}")
    if candidate.exists():
        return str(candidate)
    return sys.executable


def python_version(executable: str | None = None) -> str:
    import subprocess
    exe = executable or preferred_python()
    try:
        out = subprocess.run([exe, "-c", "import sys;print('.'.join(map(str,sys.version_info[:3])))"],
                             capture_output=True, text=True, timeout=20)
        return out.stdout.strip() or "unknown"
    except Exception:  # noqa: BLE001
        return "unknown"


# 检查定义：项目 → 检查名 → {cmd, timeout, needs_python314, description}
CHECKS: dict[str, dict[str, dict]] = {
    "christmas-buddy": {
        "lean_proof": {
            "cmd": ["{py}", "source-data/christmas-buddy/proof/verify_proof.py"],
            "timeout": 900,
            "description": "Lean 编译 + 公理白名单审计（含生成文件）",
            "scope": ["proof/"],
        },
        "m5_build": {
            "cmd": ["{py}", "source-data/christmas-buddy/m5_manifest.py", "build"],
            "timeout": 120,
            "description": "重建 M5 候选（lean_proof 改写 verification.json 后的必要步骤）",
            "scope": ["*"],
        },
        "m5_check": {
            "cmd": ["{py}", "source-data/christmas-buddy/m5_manifest.py", "check"],
            "timeout": 300,
            "description": "M5 双层哈希与真实文件绑定",
            "scope": ["*"],
        },
        "adversarial": {
            "cmd": ["{py}", "source-data/christmas-buddy/manifest_adversarial_tests.py"],
            "timeout": 1800,
            "description": "M5 对抗矩阵（清单/覆盖/Gerber/批准治理）",
            "scope": ["*"],
        },
        "models": {
            "cmd": ["{py}", "scripts/check_models.py"],
            "timeout": 600,
            "description": "电源/接口/架构/机械参数模型检查",
            "scope": ["power/", "interfaces/", "architecture/", "mech/params.py"],
        },
        "visual_specs": {
            "cmd": ["{py}", "source-data/christmas-buddy/visual/visual_specs.py"],
            "timeout": 300,
            "description": "视觉约束（四色/尺寸/披露）",
            "scope": ["visual/"],
        },
        "mech_assembly": {
            "cmd": ["{py}", "source-data/christmas-buddy/mech/build_mech.py"],
            "timeout": 900,
            "description": "机械装配 + STEP 几何复核",
            "scope": ["mech/"],
        },
        "firmware_smoke": {
            "cmd": ["{py}", "source-data/christmas-buddy/firmware/smoke.py"],
            "timeout": 300,
            "description": "软件原型：Lean↔实现穷举比对 + 端到端离线场景",
            "scope": ["firmware/", "proof/src/ChristmasBuddy/StateMachine.lean"],
        },
        "component_selection": {
            "cmd": ["{py}", "scripts/check_component_selection.py"],
            "timeout": 120,
            "description": "BOM 元件身份（C 编号/来源/HOLD）结构校验",
            "scope": ["bom.csv", "../scripts/check_component_selection.py"],
        },
        "eda_schematic": {
            "cmd": ["{py}", "scripts/eda_probe.py"],
            "timeout": 300,
            "description": "真实 EDA 工程只读探针（器件/导线/网表/DRC）",
            "scope": ["eda/netlist.py", "eda/netlist.json", "../scripts/eda_probe.py"],
        },
        "selection_matrix": {
            "cmd": ["{py}", "scripts/check_selection_matrix.py"],
            "timeout": 60,
            "description": "选型矩阵（动态器件数）与五视图 ref 级 C/封装映射一致性",
            "scope": ["eda/selection-matrix.json", "eda/pad-map.json",
                      "eda/selection-table.json", "eda/sourcing-verified.json",
                      "eda/netlist.json", "eda/gen_selection_views.py", "bom.csv",
                      "../scripts/check_selection_matrix.py",
                      "../scripts/test_selection_gate.py"],
        },
        "selection_gate_tests": {
            "cmd": ["{py}", "scripts/test_selection_gate.py"],
            "timeout": 120,
            "description": "选型门禁负向测试（交换 C 号/删 HOLD/改封装/改 BOM 组）",
            "scope": ["eda/selection-matrix.json", "eda/selection-table.json",
                      "eda/sourcing-verified.json", "eda/pad-map.json",
                      "eda/netlist.json", "eda/gen_selection_views.py", "bom.csv",
                      "../scripts/check_selection_matrix.py",
                      "../scripts/test_selection_gate.py"],
        },
        "decisions_isolation": {
            "cmd": ["{py}", "workbench/test_decisions_isolation.py"],
            "timeout": 90,
            "description": "HTTP 决策库隔离（真实库字节/条数不得变化）",
            "scope": ["../workbench/serve.py", "../workbench/kernel/gates.py",
                      "../workbench/test_decisions_isolation.py"],
        },
        "power_authority": {
            "cmd": ["{py}", "scripts/check_power_authority.py"],
            "timeout": 60,
            "description": "功率模型一致性（authority→budget/calcs/netlist）",
            "scope": ["eda/power-authority.json", "power/budget.json",
                      "eda/design-calcs.json", "eda/netlist.json",
                      "../scripts/check_power_authority.py"],
        },
        "v05_candidate": {
            "cmd": ["{py}", "source-data/christmas-buddy/eda/v05/netlist_v05.py"],
            "timeout": 120,
            "description": "v0.5 候选网表 ERC（默认静音 R_G 上拉；不触 v0.4 基线）",
            "scope": ["eda/v05/netlist_v05.py", "eda/v05/netlist.json",
                      "eda/fault-matrix.json"],
        },
        "pcb_r1": {
            "cmd": ["{py}", "scripts/check_pcb_r1.py"],
            "timeout": 60,
            "description": "PCB R1 回执/封装登记一致性（33 器件/66 焊盘/0 错配/间距 0）",
            "scope": ["eda/pcb-r1/receipt.json", "eda/footprints/registry.json",
                      "eda/footprints/sources/", "eda/netlist.json",
                      "eda/selection-matrix.json", "../scripts/check_pcb_r1.py"],
        },
        "netlist_erc": {
            "cmd": ["{py}", "source-data/christmas-buddy/eda/netlist.py"],
            "timeout": 300,
            "description": "网表 ERC（模型层，不等于 EDA 工程 ERC）",
            "scope": ["eda/netlist.py", "eda/netlist.json"],
        },
        "task_book": {
            "cmd": ["{py}", "scripts/gen_eng_tasks.py", "christmas-buddy", "v1", "--check"],
            "timeout": 120,
            "description": "任务书 DAG 生成一致性（不写文件）",
            "scope": ["tasks/", "../scripts/gen_eng_tasks.py"],
        },
        "conformance": {
            "cmd": ["{py}", "workbench/kernel/conformance.py", "--check"],
            "timeout": 300,
            "description": "模型↔实现↔工件 MAP 一致性",
            "scope": ["proof/traceability.json", "proof/verification.json", "m5_manifest.json", "tasks/"],
        },
        "site_check": {
            "cmd": ["{py}", "scripts/check.py"],
            "timeout": 300,
            "description": "教程站点内容与来源校验",
            "scope": ["../content/", "../data/", "../scripts/check.py"],
        },
    },
    "space-buddy-r1": {
        "space_buddy_check": {
            "cmd": ["{py}", "hardware/check_project.py",
                    "--project", "hardware/space-buddy-r1/project.json"],
            "timeout": 300,
            "description": "硬件工程校验器（四元组/证据失效/产品就绪）",
        },
        "site_check": {
            "cmd": ["{py}", "scripts/check.py"],
            "timeout": 300,
            "description": "教程站点内容与来源校验",
        },
    },
}


def resolve(project: str, check: str, root: Path) -> dict:
    if project not in CHECKS or check not in CHECKS[project]:
        raise KeyError(f"unknown check: {project}/{check}")
    spec = dict(CHECKS[project][check])
    spec["cmd"] = [preferred_python() if part == "{py}" else part for part in spec["cmd"]]
    spec["cwd"] = str(root)
    return spec
