"""检查命令白名单与解释器选择。

工作台**不**开放任意命令执行：HTTP 层只能读状态或记录人工决策；
运行检查必须由本机 CLI（``workbench/run_check.py``）显式发起。

回执失效模型（A4）——每个检查声明：
- ``inputs``   真实输入（哈希绑定；运行前后各算一次，变化则不得记为有效 PASS）
- ``outputs``  本检查自己写出的文件（不参与新鲜度判定，防止“自己把自己作废”）
- ``external`` 仓库外的真实工件（如 EDA 工程），按内容快照绑定
- ``toolchain`` 解释器/工具身份（版本漂移即过期）
- 特殊值 ``"m5_dynamic"``：由 M5 适配器展开为 manifest + release-spec + ARTIFACT_TABLE 全部路径
  （Manifest 是 M5 check 的真实输入，不因它是生成文件而被排除）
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


B = "source-data/christmas-buddy"

# 检查定义：项目 → 检查名 → {cmd, timeout, inputs, outputs, external, toolchain}
CHECKS: dict[str, dict[str, dict]] = {
    "christmas-buddy": {
        "lean_proof": {
            "cmd": ["{py}", f"{B}/proof/verify_proof.py"],
            "timeout": 900,
            "description": "Lean 编译 + 公理白名单审计（含生成文件）",
            "inputs": [f"{B}/proof/verify_proof.py", f"{B}/proof/src/",
                       f"{B}/proof/Axioms.lean", f"{B}/proof/lakefile.toml",
                       f"{B}/proof/lake-manifest.json", f"{B}/proof/lean-toolchain"],
            "outputs": [f"{B}/proof/verification.json"],
            "toolchain": ["python", "lean"],
        },
        "m5_check": {
            "cmd": ["{py}", f"{B}/m5_manifest.py", "check"],
            "timeout": 300,
            "description": "M5 双层哈希与真实文件绑定（权威验证入口）",
            "inputs": "m5_dynamic",
            "outputs": [],
            "toolchain": ["python"],
        },
        "adversarial": {
            "cmd": ["{py}", f"{B}/manifest_adversarial_tests.py"],
            "timeout": 1800,
            "description": "M5 对抗矩阵（清单/覆盖/Gerber/批准治理/故障注入）",
            "inputs": ["m5_dynamic", f"{B}/manifest_adversarial_tests.py",
                       f"{B}/manifest_lean_gen_tests.py",
                       f"{B}/manifest_git_lifecycle_tests.py"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "models": {
            "cmd": ["{py}", "scripts/check_models.py"],
            "timeout": 600,
            "description": "电源/接口/架构/机械参数模型检查",
            "inputs": ["scripts/check_models.py", f"{B}/power/power_budget.py",
                       f"{B}/interfaces/interfaces.py", f"{B}/architecture/architecture.py",
                       f"{B}/mech/params.py"],
            "outputs": [f"{B}/power/budget.json", f"{B}/interfaces/interfaces.json",
                        f"{B}/architecture/architecture.json", f"{B}/mech/mech_params.json",
                        f"{B}/power/budget.md", f"{B}/interfaces/interfaces.md",
                        f"{B}/architecture/architecture.md"],
            "toolchain": ["python", "cadquery"],
        },
        "visual_specs": {
            "cmd": ["{py}", f"{B}/visual/visual_specs.py"],
            "timeout": 300,
            "description": "视觉约束（四色/尺寸/披露）",
            "inputs": [f"{B}/visual/visual_specs.py"],
            "outputs": [f"{B}/visual/visual-specs.json", f"{B}/visual/visual-specs.md"],
            "toolchain": ["python"],
        },
        "mech_assembly": {
            "cmd": ["{py}", f"{B}/mech/build_mech.py"],
            "timeout": 900,
            "description": "机械装配 + STEP 几何复核",
            "inputs": [f"{B}/mech/build_mech.py", f"{B}/mech/openings.py",
                       f"{B}/mech/mech_params.json"],
            "outputs": [f"{B}/mech/outputs/", f"{B}/mech/assembly_check.json",
                        f"{B}/mech/assembly_check.md"],
            "toolchain": ["python", "cadquery"],
        },
        "eda_netlist_consistency": {
            "cmd": ["{py}", "scripts/check_eda_netlist.py"],
            "timeout": 300,
            "description": "真实 EDA 导出网表 ↔ 设计模型逐引脚比较（不以 net 数判完成）",
            "inputs": ["scripts/check_eda_netlist.py", f"{B}/eda/netlist.json",
                       f"{B}/eda/workspace-register.json"],
            "outputs": [f"{B}/eda/exports/"],
            "external": ["eda_project"],
            "toolchain": ["python"],
        },
        "eda_connectivity_probe": {
            "cmd": ["{py}", "scripts/check_eda_probe.py"],
            "timeout": 300,
            "description": "最小连接实验：真实库器件+导线+网络符号，导出后 pin 级验收",
            "inputs": ["scripts/check_eda_probe.py", f"{B}/eda/workspace-register.json"],
            "outputs": [f"{B}/eda/probe/"],
            "external": ["eda_probe_project"],
            "toolchain": ["python"],
        },
        "product_evidence": {
            "cmd": ["{py}", "scripts/check_product_evidence.py"],
            "timeout": 120,
            "description": "选型表/焊盘映射/正式替换/双路径/切片/语音证据一致性",
            "inputs": ["scripts/check_product_evidence.py", f"{B}/eda/selection-table-v2.json",
                       f"{B}/eda/pad-map-v2.json", f"{B}/eda/formal-candidate/",
                       f"{B}/eda/formal-candidate-b6/", f"{B}/eda/physical-netlist.json",
                       f"{B}/eda/dual-path-receipt.json", f"{B}/eda/netlist.json",
                       f"{B}/mech/outputs/print-coupon/sliced/",
                       f"{B}/ai/demo-output/"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "netlist_erc": {
            "cmd": ["{py}", f"{B}/eda/netlist.py"],
            "timeout": 300,
            "description": "网表 ERC（模型层，不等于 EDA 工程 DRC）",
            "inputs": [f"{B}/eda/netlist.py", f"{B}/interfaces/interfaces.json"],
            "outputs": [f"{B}/eda/netlist.json", f"{B}/eda/erc_report.md"],
            "toolchain": ["python"],
        },
        "firmware_smoke": {
            "cmd": ["{py}", f"{B}/firmware/smoke.py"],
            "timeout": 300,
            "description": "软件原型：Lean↔实现穷举比对 + 端到端离线场景",
            "inputs": [f"{B}/firmware/state_machine.py", f"{B}/firmware/pipeline.py",
                       f"{B}/firmware/smoke.py", f"{B}/proof/src/ChristmasBuddy/StateMachine.lean"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "component_selection": {
            "cmd": ["{py}", "scripts/check_component_selection.py"],
            "timeout": 120,
            "description": "BOM 元件身份（C 编号/来源/HOLD）结构校验",
            "inputs": [f"{B}/bom.csv", "scripts/check_component_selection.py"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "eda_schematic": {
            "cmd": ["{py}", "scripts/eda_probe.py"],
            "timeout": 300,
            "description": "真实 EDA 工程只读探针（器件/导线/网表/DRC）",
            "inputs": ["scripts/eda_probe.py", f"{B}/eda/workspace-register.json"],
            "outputs": [f"{B}/eda/eda-project.json", f"{B}/eda/eda-netlist-export.json"],
            "external": ["eda_project"],
            "toolchain": ["python"],
        },
        "task_book": {
            "cmd": ["{py}", "scripts/gen_eng_tasks.py", "christmas-buddy", "v1", "--check"],
            "timeout": 120,
            "description": "任务书 DAG 生成一致性（不写文件）",
            "inputs": [f"{B}/tasks/product-spec.json", "scripts/gen_eng_tasks.py"],
            "outputs": [f"{B}/tasks/christmas-buddy-v1.tasks.json", f"{B}/tasks/traceability.md"],
            "toolchain": ["python"],
        },
        "conformance": {
            "cmd": ["{py}", "workbench/kernel/conformance.py", "--check"],
            "timeout": 300,
            "description": "追溯引用与证据现势性校验（引用存在 ≠ 全代码符合数学模型）",
            "inputs": [f"{B}/proof/traceability.json", f"{B}/proof/verification.json",
                       f"{B}/m5_manifest.json", f"{B}/tasks/product-spec.json",
                       "workbench/kernel/conformance.py", "workbench/kernel/gates.py",
                       f"{B}/receipts/"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "site_check": {
            "cmd": ["{py}", "scripts/check.py"],
            "timeout": 300,
            "description": "教程站点内容与来源校验",
            "inputs": ["content/", "data/", "scripts/check.py", "scripts/render_diy_ir.py",
                       "scripts/prepare_remotion.py", "scripts/video_from_storyboard.py"],
            "outputs": [],
            "toolchain": ["python"],
        },
    },
    "space-buddy-r1": {
        "space_buddy_check": {
            "cmd": ["{py}", "hardware/check_project.py",
                    "--project", "hardware/space-buddy-r1/project.json"],
            "timeout": 300,
            "description": "硬件工程校验器（四元组/证据失效/产品就绪）",
            "inputs": ["hardware/check_project.py", "hardware/space-buddy-r1/"],
            "outputs": [],
            "toolchain": ["python"],
        },
        "site_check": {
            "cmd": ["{py}", "scripts/check.py"],
            "timeout": 300,
            "description": "教程站点内容与来源校验",
            "inputs": ["content/", "data/", "scripts/check.py", "scripts/render_diy_ir.py",
                       "scripts/prepare_remotion.py", "scripts/video_from_storyboard.py"],
            "outputs": [],
            "toolchain": ["python"],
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


def declared_scope(project: str, check: str) -> list:
    """该检查声明的输入范围（回执身份校验：不得复用其他检查的 scope）。"""
    spec = CHECKS.get(project, {}).get(check)
    if not spec:
        return []
    return spec.get("inputs", [])
