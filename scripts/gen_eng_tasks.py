#!/usr/bin/env python3
"""工程任务书生成器 v2：从串行阶段模板升级为可并行任务 DAG。

输入：source-data/<slug>/tasks/product-spec.json（需求与验收）
输出：source-data/<slug>/tasks/<slug>-v1.tasks.json + traceability.md

设计约束（Batch C）：
- 每条任务必须声明 task_id / 输入 / 输出 / 依赖 / 负责人 / 执行环境 /
  验收规则（可机器求值的 check 或 artifact）/ 风险 / 授权级别 / 失效传播。
- 电气、机械、软件、视觉四条线在需求冻结后并行，不互相阻塞。
- 未完成外观选择不阻塞共用电子准备；制造未授权不阻塞原理图/PCB 草案/软件原型。
- 任务**状态不在此写入**：状态由工作台从工件与检查回执推导（单一权威来源）。
- 门禁任务负责人必须是人；agent 不得代替签字。

用法：
  python3 scripts/gen_eng_tasks.py christmas-buddy v1          # 生成
  python3 scripts/gen_eng_tasks.py christmas-buddy v1 --check  # 只校验，不写
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent.parent

SCHEMA = "tasks-dag/2.0"


def _task(tid, lane, title, *, owner="agent", env="local", depends=(), inputs=(), outputs=(),
          acceptance, check=None, artifacts=(), authorization="none", gate=None,
          risk="", invalidation=(), reqs=(), note=""):
    return {
        "id": tid,
        "lane": lane,
        "title": title,
        "owner": owner,
        "environment": env,
        "inputs": list(inputs),
        "outputs": list(outputs),
        "depends_on": list(depends),
        "acceptance": acceptance,
        "acceptance_check": check,
        "acceptance_artifacts": list(artifacts),
        "authorization": authorization,
        "gate": gate,
        "risk": risk,
        "invalidation_on": list(invalidation),
        "reqs": list(reqs),
        "note": note,
    }


def build_tasks(slug: str) -> list[dict]:
    spec_in = f"source-data/{slug}/tasks/product-spec.json"
    b = f"source-data/{slug}"
    return [
        _task("T-ADT-1", "DOC", "仓库与能力审计", env="readonly",
              inputs=[spec_in, "AGENTS.md"],
              outputs=["reports/00-preresearch-report.md"],
              acceptance="审计覆盖 PR 谱系与工具链实测；可复用/缺失/修复清单齐备",
              artifacts=["reports/00-preresearch-report.md"],
              risk="审计遗漏并行会话改动——只记录不处理他人未提交文件",
              invalidation=["reports/00-preresearch-report.md"]),
        _task("T-REQ-1", "ARC", "需求与验收冻结", env="readonly",
              inputs=[spec_in], outputs=[f"{b}/tasks/product-spec.json"],
              acceptance="REQ-001..REQ-014 均有验收规则且可被任务覆盖（悬空=0）",
              artifacts=["tasks/product-spec.json"],
              risk="需求漂移导致返工——变更须同步任务书与工作台",
              invalidation=[spec_in]),
        _task("T-ARC-1", "ARC", "电子架构 A/B 人工决策", owner="human", env="human",
              depends=["T-REQ-1"], inputs=[spec_in, f"{b}/architecture/architecture.md"],
              outputs=["架构决策回执（工作台 GATE）"],
              acceptance="用户在 A/B 比较上明确选择其一（可逆候选不代替签字）",
              authorization="human-decision", gate="architecture",
              risk="架构选择错误导致返工；门禁未关闭时只允许可逆准备",
              invalidation=[f"{b}/architecture/architecture.json"],
              reqs=["REQ-002", "REQ-007"]),
        _task("T-ELEC-1", "ELEC", "元件选型与立创编号核实", env="local-eda",
              depends=["T-REQ-1"], inputs=[f"{b}/bom.csv", spec_in],
              outputs=["eda/component-selection.json（含 C 编号与核验日期）"],
              acceptance="关键器件有立创 C 编号与官方数据手册；未核实项标 HOLD",
              check="component_selection", artifacts=["eda/component-selection.json"],
              risk="凭概率下单 → 封装/极性错误；不确定即 HOLD",
              invalidation=[f"{b}/bom.csv"], reqs=["REQ-007", "REQ-009"]),
        _task("T-ELEC-2", "ELEC", "原理图与 EDA 工程（可逆候选）", env="local-eda",
              depends=["T-ELEC-1"],
              inputs=[f"{b}/eda/netlist.json", f"{b}/interfaces/interfaces.json"],
              outputs=["本地 .eprj3 工程 + 真实导出网表 + ERC 报告"],
              acceptance="真实导出（.enet）与设计模型逐引脚一致；真实 ERC 已由人执行并留存报告",
              check="eda_netlist_consistency", artifacts=["eda/eda-project.json"],
              authorization="human-evidence", gate="eda_erc",
              note="不依赖 T-ARC-1；DRC/ERC 无法由 API 执行（SourceDrc 未实现），由人在编辑器执行",
              risk="无账号/元件库不可用时不得伪造工程",
              invalidation=[f"{b}/eda/netlist.json", f"{b}/interfaces/interfaces.json"],
              reqs=["REQ-002", "REQ-005", "REQ-006", "REQ-009", "REQ-011", "REQ-012"]),
        _task("T-ELEC-3", "ELEC", "PCB 布局与 DRC/DFM", env="local-eda",
              depends=["T-ELEC-2"], inputs=["EDA 工程"],
              outputs=["PCB 布局 + DRC 报告 + 板框冻结候选"],
              acceptance="pcb DRC 通过；板框与机械接口一致；未冻结不下单",
              check="pcb_drc", artifacts=["manufacturing/drc-report.json"],
              risk="走线/间距错误；板框与外壳冲突 → 联合装配复检",
              invalidation=[f"{b}/manufacturing/drc-report.json"],
              reqs=["REQ-007", "REQ-012"]),
        _task("T-ELEC-4", "ELEC", "制造包（Gerber/BOM/CPL/STEP）", env="local-eda",
              depends=["T-ELEC-3"], inputs=["PCB 工程"],
              outputs=["manufacturing/gerber/", "manufacturing/bom.xlsx",
                       "manufacturing/cpl.xlsx", "manufacturing/pcb.step"],
              acceptance="六必需 Gerber 角色齐备；BOM/CPL 与网表一致；哈希绑定 manifest",
              check="manufacturing_package",
              artifacts=["manufacturing/gerber/", "manufacturing/bom.xlsx",
                         "manufacturing/cpl.xlsx", "manufacturing/pcb.step"],
              risk="制造包与设计不一致 → 报废；导出后必须重跑 m5 check",
              invalidation=["manufacturing/"],
              reqs=["REQ-007"]),
        _task("T-MEC-1", "MECH", "机械细化与可打印性", env="python314",
              depends=["T-REQ-1"], inputs=[f"{b}/mech/mech_params.json"],
              outputs=["mech/outputs/scheme_a/", "mech/outputs/scheme_b/", "装配检查回执"],
              acceptance="装配检查门禁全过；STEP 重导入几何复核；参数三分法标注",
              check="mech_assembly", artifacts=["mech/outputs/scheme_a/"],
              note="与电子线并行：不等待原理图/PCB",
              risk="占位尺寸冻结 → 实物装不进；UNKNOWN 不得升级",
              invalidation=[f"{b}/mech/mech_params.json"],
              reqs=["REQ-001", "REQ-003", "REQ-004", "REQ-008"]),
        _task("T-MEC-2", "MECH", "试打印与公差实测", owner="human", env="hardware-bench",
              depends=["T-MEC-1"], inputs=["mech/outputs/print-coupon/"],
              outputs=["measurement-record.csv（实测填写）"],
              acceptance="C1–C3 测件打印并测量；实测值回填，未测项保持空白",
              authorization="human-measurement", gate="print_measure",
              artifacts=["mech/outputs/print-coupon/measurement-record.csv"],
              risk="打印公差超 0.2mm 假设 → 冻结前必须实测",
              invalidation=["mech/outputs/print-coupon/measurement-record.csv"],
              reqs=["REQ-008"]),
        _task("T-MEC-3", "MECH", "板壳联合装配", env="python314",
              depends=["T-ELEC-3", "T-MEC-1", "T-MEC-2"], inputs=["PCB STEP", "外壳 STEP"],
              outputs=["联合干涉报告"],
              acceptance="PCB×外壳布尔干涉 0；接插件净空与开孔一致",
              check="joint_assembly", artifacts=["mech/assembly_check.json"],
              risk="先冻结后联合 → 返工；必须等真实 PCB STEP",
              invalidation=["mech/assembly_check.json"],
              reqs=["REQ-001", "REQ-007", "REQ-008"]),
        _task("T-VIS-1", "VIS", "视觉约束与渲染", env="blender",
              depends=["T-REQ-1"], inputs=[f"{b}/visual/visual-specs.json"],
              outputs=["visual-specs 检查回执 + 盲评渲染"],
              acceptance="四色锁定 HEX；渲染来源与披露登记；不得冒充实物",
              check="visual_specs", artifacts=[f"{b}/visual/visual-specs.json"],
              risk="渲染被当作实物 → 必须标注数字模拟",
              invalidation=[f"{b}/visual/visual-specs.json"], reqs=["REQ-004"]),
        _task("T-VIS-2", "VIS", "外观盲评与选择", owner="human", env="human",
              depends=["T-VIS-1"], inputs=["盲评页", "blind-key.md"],
              outputs=["外观选择回执"],
              acceptance="用户在盲评中明确选择；未选择不阻塞共用电子准备",
              authorization="human-decision", gate="visual_blind",
              risk="评审泄漏答案 → blind-key 不公开",
              invalidation=[f"{b}/visual/visual-specs.json"], reqs=["REQ-004", "REQ-013"]),
        _task("T-MDL-1", "MODEL", "数学模型（电源/接口/架构/机械）", env="python314",
              depends=["T-REQ-1"], inputs=[spec_in],
              outputs=["power/budget.json", "interfaces/interfaces.json",
                       "architecture/architecture.json", "mech/mech_params.json"],
              acceptance="各模型脚本门禁全过；参数来源三分法登记",
              check="models", artifacts=["power/budget.json", "interfaces/interfaces.json"],
              risk="模型与实现漂移 → conformance 检查",
              invalidation=["power/", "interfaces/", "architecture/", "mech/"],
              reqs=["REQ-009", "REQ-010", "REQ-014"]),
        _task("T-MDL-2", "MODEL", "Lean 合同与证明", env="lean",
              depends=["T-MDL-1"], inputs=["proof/src/"],
              outputs=["proof/verification.json（公理审计回执）"],
              acceptance="lake build 通过；公理在白名单内；违规数 0",
              check="lean_proof", artifacts=["proof/verification.json"],
              risk="证明通过 ≠ 制造通过（三层分工）",
              invalidation=["proof/src/"], reqs=["REQ-005", "REQ-009", "REQ-014"]),
        _task("T-MDL-3", "MODEL", "模型↔实现↔工件一致性（MAP）", env="python314",
              depends=["T-MDL-2"], inputs=["proof/traceability.json"],
              outputs=["conformance 回执"],
              acceptance="每条映射的定理/源码/工件都能解析；抽掉任一项负向测试必须失败",
              check="conformance", artifacts=["proof/traceability.json"],
              risk="只改一侧语义 → conformance 抓住",
              invalidation=["proof/traceability.json", "workbench/kernel/"],
              reqs=["REQ-014"]),
        _task("T-SW-1", "SW", "软件原型（按键/ASR/GPT/TTS/LED/静音）", env="python314",
              depends=["T-REQ-1"], inputs=[f"{b}/interfaces/interfaces.json"],
              outputs=["可运行原型 + 适配器测试"],
              acceptance="状态机适配器合法/非法轨迹 fixtures 全过；静音与优先级实测",
              check="firmware_smoke", artifacts=["firmware/"],
              note="不等待 PCB：开发板/主机原型先行",
              risk="云端依赖不可用 → 离线状态机仍可验证",
              invalidation=["firmware/"], reqs=["REQ-005", "REQ-006", "REQ-012"]),
        _task("T-SW-2", "SW", "端到端联调", owner="shared", env="hardware-bench",
              depends=["T-SW-1", "T-ELEC-2"], inputs=["原型 + 真实板"],
              outputs=["联调记录"],
              acceptance="真实按键→ASR→GPT→TTS→LED 全链；时延 p50/p95 如实记录",
              check="end_to_end", risk="不得用模拟替代真机证据",
              invalidation=["firmware/"], reqs=["REQ-006"]),
        _task("T-MFG-1", "VERIFY", "制造授权（人工）", owner="human", env="human",
              depends=["T-ELEC-4", "T-MEC-3", "T-MEC-2", "T-SW-2"],
              inputs=["制造包", "联合装配报告", "实测记录"],
              outputs=["制造授权回执（绑定候选哈希）"],
              acceptance="用户确认 SKU/数量/运费/风险；回执绑定当前候选身份",
              authorization="human-manufacturing", gate="fabrication",
              risk="未授权下单不可撤销；方案选择不等于制造授权",
              reqs=["REQ-007"]),
        _task("T-BLD-1", "VERIFY", "装配与首次通电", owner="human", env="hardware-bench",
              depends=["T-MFG-1"], inputs=["到货物料"],
              outputs=["装配记录 + 首通电观察"],
              acceptance="人执行并记录；Agent 不得代替或伪造观察",
              authorization="human-power", gate="first_power",
              risk="短路/过热；按官方保护与限流步骤",
              reqs=["REQ-009", "REQ-012"]),
        _task("T-TST-1", "VERIFY", "实物测试与验收", owner="shared", env="hardware-bench",
              depends=["T-BLD-1"], inputs=["装配完成整机"],
              outputs=["电源/音频/时延/安全实测报告"],
              acceptance="实测达标或如实记录未达标；模拟证据不得替代实物",
              check="physical_acceptance", risk="未实测不得标 verified",
              reqs=["REQ-006", "REQ-010", "REQ-012"]),
        _task("T-DOC-1", "DOC", "教程与工作台归档", env="python314",
              depends=["T-TST-1"], inputs=["全部证据"], outputs=["项目页 + 视图"],
              acceptance="check.py/build.py 通过；桌面+手机目检",
              check="site_check", risk="文档与证据漂移 → check.py 拦截",
              reqs=["REQ-014"]),
    ]


def build(slug: str, rev: str) -> dict:
    spec = json.loads((ROOT / f"source-data/{slug}/tasks/product-spec.json").read_text(encoding="utf-8"))
    tasks = build_tasks(slug)
    ids = [t["id"] for t in tasks]
    downstream = {tid: [] for tid in ids}
    for task in tasks:
        for dep in task["depends_on"]:
            if dep in downstream:
                downstream[dep].append(task["id"])
    for task in tasks:
        task["invalidates_downstream"] = downstream[task["id"]]
    lanes = []
    for task in tasks:
        if task["lane"] not in lanes:
            lanes.append(task["lane"])
    return {
        "schema": SCHEMA,
        "product": spec.get("product", slug),
        "rev": rev,
        "date": spec.get("date") or "",  # 固定为需求基线日期；避免每天生成新任务书
        "goal": spec.get("goal", ""),
        "non_goals": spec.get("non_goals", []),
        "lanes": lanes,
        "requirements": spec.get("requirements", []),
        "tasks": tasks,
        "checks": validate(tasks, spec),
        "status_source": "工作台从 acceptance_check 回执与 acceptance_artifacts 推导；本文件不含状态字段",
    }


def validate(tasks: list[dict], spec: dict) -> dict:
    issues: list[str] = []
    ids = {t["id"] for t in tasks}
    if len(ids) != len(tasks):
        issues.append("duplicate task id")
    for task in tasks:
        for dep in task["depends_on"]:
            if dep not in ids:
                issues.append(f"{task['id']}: unknown dependency {dep}")
        # 门禁任务=由人签字/执行 → 必须 human；human-evidence 是“Agent 工作 + 人提供证据”，允许 agent 持有
        if task["gate"] and not task["acceptance_check"] and task["owner"] != "human":
            issues.append(f"{task['id']}: gate-only task must be owned by human")
        if task["authorization"] in {"human-decision", "human-manufacturing", "human-power"}                 and task["owner"] != "human":
            issues.append(f"{task['id']}: authorization task must be owned by human")
        if not task["acceptance_check"] and not task["acceptance_artifacts"] and not task["gate"]:
            issues.append(f"{task['id']}: no machine-checkable acceptance")
    covered = {req for task in tasks for req in task["reqs"]}
    dangling = [r["id"] for r in spec.get("requirements", []) if r["id"] not in covered]
    if dangling:
        issues.append("dangling requirements: " + ", ".join(dangling))
    state: dict[str, int] = {}

    def visit(node: str) -> bool:
        if state.get(node) == 1:
            return False
        if state.get(node) == 2:
            return True
        state[node] = 1
        task = next(t for t in tasks if t["id"] == node)
        for dep in task["depends_on"]:
            if not visit(dep):
                return False
        state[node] = 2
        return True

    if not all(visit(tid) for tid in ids):
        issues.append("dependency cycle detected")
    roots = [t["id"] for t in tasks if not t["depends_on"]]
    parallel_after_req = [t["id"] for t in tasks if t["depends_on"] == ["T-REQ-1"]]
    if len(parallel_after_req) < 3:
        issues.append("expected at least 3 parallel lanes after requirements freeze")
    return {
        "ok": not issues,
        "issues": issues,
        "dangling_requirements": dangling,
        "root_tasks": roots,
        "parallel_after_requirements": parallel_after_req,
    }


def render_markdown(book: dict) -> str:
    tasks = book["tasks"]
    lines = [
        f"# {book['product']} {book['rev']} 工程任务书（DAG，生成于 {book['date']}）",
        "",
        f"目标：{book['goal']}",
        "",
        f"任务数：{len(tasks)}；通道：{' / '.join(book['lanes'])}；"
        f"需求覆盖缺少：{len(book['checks']['dangling_requirements'])}。",
        "",
        "> 本文件由 `scripts/gen_eng_tasks.py` 生成。任务**状态不在此维护**："
        "工作台从验收检查回执与工件推导，避免手改数字与视图漂移。",
        "",
        "## 依赖图",
        "",
        "```",
    ]
    for task in tasks:
        deps = ", ".join(task["depends_on"]) or "（无，可立即开始）"
        lines.append(f"{task['id']:<10} [{task['lane']:<5}] {task['title']}")
        lines.append(f"{'':<10} ← {deps}")
    lines += ["```", "", "## 任务明细", ""]
    for task in tasks:
        lines += [
            f"### {task['id']} [{task['lane']}] {task['title']}",
            "",
            f"- 负责人：{task['owner']}｜执行环境：{task['environment']}"
            f"｜授权：{task['authorization']}" + (f"（门禁 {task['gate']}）" if task["gate"] else ""),
            f"- 依赖：{', '.join(task['depends_on']) or '—'}",
            f"- 输入：{'; '.join(task['inputs']) or '—'}",
            f"- 输出：{'; '.join(task['outputs']) or '—'}",
            f"- 验收：{task['acceptance']}",
            f"- 机器判据：{task['acceptance_check'] or '—'}"
            f"｜工件：{', '.join(task['acceptance_artifacts']) or '—'}",
            f"- 风险：{task['risk'] or '—'}",
            f"- 失效传播：{', '.join(task['invalidates_downstream']) or '（末端）'}",
            f"- 覆盖需求：{', '.join(task['reqs']) or '—'}",
        ]
        if task.get("note"):
            lines.append(f"- 并行说明：{task['note']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    slug, rev = argv[1], argv[2]
    check_only = "--check" in argv[3:]
    book = build(slug, rev)
    target = ROOT / f"source-data/{slug}/tasks/{slug}-{rev}.tasks.json"
    md_target = ROOT / f"source-data/{slug}/tasks/traceability.md"
    if check_only:
        fresh = target.is_file() and json.loads(target.read_text(encoding="utf-8")) == book
        print(("PASS" if fresh and book["checks"]["ok"] else "FAIL")
              + f" tasks-dag: {len(book['tasks'])} tasks, issues={book['checks']['issues']}")
        if not fresh:
            print(f"  {target.relative_to(ROOT)} is out of date; rerun without --check")
        return 0 if fresh and book["checks"]["ok"] else 1
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    md_target.write_text(render_markdown(book), encoding="utf-8")
    print(f"{'PASS' if book['checks']['ok'] else 'FAIL'} generated {target.relative_to(ROOT)}: "
          f"{len(book['tasks'])} tasks, {len(book['lanes'])} lanes, "
          f"dangling={len(book['checks']['dangling_requirements'])}")
    for issue in book["checks"]["issues"]:
        print("  -", issue)
    return 0 if book["checks"]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
