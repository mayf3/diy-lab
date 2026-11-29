"""人工门禁与决策回执。

规则（不得放宽）：
- 普通方案选择（A/B、外观、路线）只记录为 ``decision``，**永不**自动变成制造授权。
- 制造授权需要独立回执，且候选必须完整、Manifest 无漂移；否则回执记录但门禁保持开启。
- 首次通电只能在制造授权关闭后。
- 回执保存在仓库之外的本人目录（默认 ``~/Documents/DIY/eda-toolchain/workbench-decisions.json``），
  不写入公开站点，不进 Git。
"""
from __future__ import annotations

import json
import secrets
from pathlib import Path

from .util import atomic_write_json, read_json, utc_now

SCHEMA = "decision-receipt/1.0"
DEFAULT_PATH = Path.home() / "Documents/DIY/eda-toolchain/workbench-decisions.json"

GATES = {
    "architecture": {
        "project": "christmas-buddy",
        "title": "电子架构 A/B 选择",
        "why": "A（Pi Zero 2 W + ESP32-S3）与 B（单 ESP32-S3）改变电源、音频与固件路径；选定后不再反复。",
        "options": [
            {"id": "A", "label": "A：Pi + ESP32 双处理器", "recommended": True,
             "detail": "云端链路成熟、音频由 Pi 负责；成本与功耗高，PCB 更大。"},
            {"id": "B", "label": "B：单 ESP32-S3", "recommended": False,
             "detail": "成本低、板小；ASR/TTS 全部上云，时延与内存风险高。"},
        ],
        "scope": "design-candidate",
        "impact": ["T-ELEC-2", "T-ELEC-3", "T-SW-1", "T-SW-2"],
        "reversible": "本地 EDA 按候选 A 准备属可逆设计，不视为签字。",
    },
    "visual_blind": {
        "project": "christmas-buddy",
        "title": "外观盲评选择",
        "why": "两套外观方案需在不知道答案的情况下选择；选择结果决定渲染与外壳细节。",
        "options": [
            {"id": "X", "label": "方案 X", "recommended": False, "detail": "盲评页方案 X。"},
            {"id": "Y", "label": "方案 Y", "recommended": False, "detail": "盲评页方案 Y。"},
        ],
        "scope": "design-candidate",
        "impact": ["T-VIS-1", "T-MEC-1"],
        "reversible": "未选择不阻塞共用电子准备与现有外壳原型。",
    },
    "eda_route": {
        "project": "christmas-buddy",
        "title": "EDA 工程路线",
        "why": "云端团队工程与本地 .eprj3 影响工程归属、协作与入库方式。",
        "options": [
            {"id": "local", "label": "本地 .eprj3（推荐）", "recommended": True,
             "detail": "工程在本人磁盘，双向同步；仓库只存导出证据与哈希。"},
            {"id": "cloud", "label": "云端团队工程", "recommended": False,
             "detail": "官方推荐流；需要 teamUuid/folderUuid，工程主体在云端。"},
        ],
        "scope": "design-candidate",
        "impact": ["T-ELEC-2"],
        "reversible": "本地工程已建立，可随时改为云端；本选择不等于制造授权。",
    },
    "print_measure": {
        "project": "christmas-buddy",
        "title": "试打印与公差实测",
        "why": "打印公差与装配间隙必须由实物测量确认，模型不能替人观察。",
        "options": [
            {"id": "measured", "label": "已打印并回填实测", "recommended": False,
             "detail": "把实测值写入 measurement-record.csv 后关闭。"},
        ],
        "scope": "physical-evidence",
        "impact": ["T-MEC-3", "T-MFG-1"],
        "reversible": "测量记录可更正，但不得填写未测数据。",
    },
    "eda_erc": {
        "project": "christmas-buddy",
        "title": "真实 ERC 执行",
        "why": "API 的 SourceDrc 在本版本未实现；ERC 必须由人在编辑器中执行并留存报告，不能用“网表一致”代替。",
        "options": [
            {"id": "executed", "label": "已在编辑器执行 ERC 并留存报告", "recommended": False,
             "detail": "在嘉立创 EDA 打开工程 → 设计 → 检查 DRC/ERC → 导出报告文件。"},
            {"id": "not_run", "label": "暂不执行", "recommended": True, "detail": "保持 HOLD。"},
        ],
        "closing_options": ["executed"],
        "scope": "physical-evidence",
        "impact": ["T-ELEC-2"],
        "reversible": "ERC 可重复执行，不产生制造后果。",
    },
    "u1_pi_interface": {
        "project": "christmas-buddy",
        "title": "Pi 载板接口建模方式（U1）",
        "why": "U1 当前是 21 脚 BCM 逻辑名符号，不能当物理焊盘；要么拆成 B16 2×20 排母 + 官方 40P 映射，要么保留模块符号但禁止进入 PCB。",
        "options": [
            {"id": "split_header", "label": "拆成 2×20 排母 + 40P 官方映射（推荐）", "recommended": True,
             "detail": "PCB 上只出现排母焊盘；Pi 引脚按官方 40-pin 表映射。"},
            {"id": "keep_module", "label": "保留模块符号（不进入 PCB）", "recommended": False,
             "detail": "继续用逻辑名，仅作系统框图；PCB 阶段仍需拆分。"},
        ],
        "scope": "design-candidate",
        "impact": ["T-ELEC-2", "T-ELEC-3"],
        "reversible": "设计选择；不构成制造授权。",
    },
    "eda_pcb_outline": {
        "project": "christmas-buddy",
        "title": "最小 PCB 板框实验（GUI）",
        "why": "本版本 pcb_PrimitiveLine.create 内部报错；板框必须由人在编辑器画并保存，Agent 负责回读验收。",
        "options": [
            {"id": "drawn", "label": "已在 CB-Connectivity-Probe 画好 58×66 板框并保存", "recommended": False,
             "detail": "Board Outline 层，四角 (-29,-33)(29,-33)(29,33)(-29,33)，保存并重开。"},
            {"id": "pending", "label": "尚未执行", "recommended": True, "detail": "保持 HOLD。"},
        ],
        "closing_options": ["drawn"],
        "scope": "physical-evidence",
        "impact": ["T-ELEC-3"],
        "reversible": "板框可重画，不产生制造后果。",
    },
    "board_arrival": {
        "project": "christmas-buddy",
        "title": "实物板卡到货确认",
        "why": "通电前必须确认实物已到货且与订单一致；Agent 不代替开箱核对。",
        "options": [
            {"id": "arrived", "label": "已到货并核对数量/型号", "recommended": False,
             "detail": "记录到货时间、板卡版本号、外观检查结果。"},
            {"id": "not_arrived", "label": "未到货", "recommended": True, "detail": "保持 HOLD。"},
        ],
        "closing_options": ["arrived"],
        "scope": "physical-evidence",
        "impact": ["T-BLD-1"],
        "reversible": "到货事实不可伪造。",
    },
    "version_match": {
        "project": "christmas-buddy",
        "title": "实物版本与批准版本一致",
        "why": "丝印/版本号必须对应已批准的 release 候选，否则批准不覆盖这块板。",
        "options": [
            {"id": "matched", "label": "实物版本 = 已批准候选", "recommended": False,
             "detail": "回执绑定当前 release_hash；候选变化后旧回执自动失效。"},
            {"id": "mismatch", "label": "不一致/无法确认", "recommended": True, "detail": "保持 HOLD。"},
        ],
        "closing_options": ["matched"],
        "scope": "physical-evidence",
        "impact": ["T-BLD-1"],
        "reversible": "版本事实不可伪造。",
    },
    "pre_power_check": {
        "project": "christmas-buddy",
        "title": "通电前电气检查",
        "why": "短路、极性、保险与限流设置必须在通电前由人检查并记录。",
        "options": [
            {"id": "passed", "label": "检查通过（记录项目）", "recommended": False,
             "detail": "万用表通断/极性/保险位/限流电源设定。"},
            {"id": "failed", "label": "未通过或未检查", "recommended": True, "detail": "保持 HOLD。"},
        ],
        "closing_options": ["passed"],
        "scope": "physical-evidence",
        "impact": ["T-BLD-1"],
        "reversible": "检查可重复。",
    },
    "fabrication": {
        "project": "christmas-buddy",
        "title": "制造授权（不可逆）",
        "why": "打样、贴片与付款不可撤销；必须绑定当前候选身份与完整制造包。",
        "options": [
            {"id": "authorize", "label": "授权当前候选制造", "recommended": False,
             "detail": "确认 SKU/数量/运费/风险；回执绑定 release_hash。"},
            {"id": "hold", "label": "继续 HOLD", "recommended": True, "detail": "维持不下单。"},
        ],
        "scope": "manufacturing",
        "impact": ["T-BLD-1"],
        "reversible": "签名后不可撤销；方案选择不构成授权。",
    },
    "first_power": {
        "project": "christmas-buddy",
        "title": "首次通电",
        "why": "短路、过热与儿童安全风险；必须由人按限流步骤执行并记录。",
        "options": [
            {"id": "powered", "label": "已按限流步骤首次通电", "recommended": False,
             "detail": "记录电压/电流/异常现象。"},
        ],
        "scope": "physical-evidence",
        "impact": ["T-TST-1"],
        "reversible": "通电不可逆，异常须立即断电。",
    },
}


def power_on_preconditions(project: str, receipts: list[dict], root, state: dict | None = None) -> list[dict]:
    """A4 首次通电的 5 项非授权前置条件（第 6 项=本人授权由 first_power 门禁承担）。

    每项给 met/evidence；版本一致性要求回执 candidate.release_hash 等于当前候选。
    """
    if project != "christmas-buddy":
        return []
    current_hash = (((state or {}).get("release") or {}).get("release_hash"))
    by_gate: dict[str, dict] = {}
    for r in receipts:
        by_gate.setdefault(r.get("gate"), r)

    def evidence(gate: str, want: str) -> tuple[bool, str]:
        r = by_gate.get(gate)
        if not r:
            return False, f"无 {gate} 回执"
        ok = r.get("choice") == want
        detail = f"回执 {r.get('id')} → {r.get('choice')}"
        if ok and gate == "version_match":
            bound = (r.get("candidate") or {}).get("release_hash")
            if not current_hash or bound != current_hash:
                return False, f"回执绑定 {str(bound)[:12]}… ≠ 当前候选 {str(current_hash)[:12]}…"
            detail += "（绑定当前候选）"
        return ok, detail

    board_ok, board_ev = evidence("board_arrival", "arrived")
    version_ok, version_ev = evidence("version_match", "matched")
    power_ok, power_ev = evidence("pre_power_check", "passed")
    plan = root / "source-data/christmas-buddy/power/current-limit-plan.md"
    plan_ok = plan.is_file()
    plan_ev = str(plan.relative_to(root)) if plan_ok else "缺少限流方案文档"
    return [
        {"id": "board_arrived", "label": "实物板卡已到货", "met": board_ok, "evidence": board_ev},
        {"id": "version_match", "label": "实物版本=已批准版本", "met": version_ok, "evidence": version_ev},
        {"id": "assembly_check", "label": "装配检查通过", "met": False,
         "evidence": "T-MEC-3 联合装配未完成（无回执）"},
        {"id": "pre_power_check", "label": "通电前电气检查通过", "met": power_ok, "evidence": power_ev},
        {"id": "current_limit_plan", "label": "限流测试方案存在", "met": plan_ok, "evidence": plan_ev},
    ]


class DecisionStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path).expanduser() if path else DEFAULT_PATH

    def load(self) -> dict:
        try:
            data = read_json(self.path)
            if isinstance(data, dict) and data.get("schema") == SCHEMA:
                return data
        except (OSError, ValueError):
            pass
        return {"schema": SCHEMA, "receipts": []}

    def add(self, receipt: dict) -> dict:
        data = self.load()
        data.setdefault("receipts", []).append(receipt)
        atomic_write_json(self.path, data)
        return data

    def for_project(self, project: str) -> list[dict]:
        return [r for r in self.load().get("receipts", []) if r.get("project") == project]


def candidate_identity(state: dict) -> dict:
    release = (state or {}).get("release") or {}
    return {
        "release_hash": release.get("release_hash"),
        "tuple": release.get("tuple"),
        "source_commit": release.get("source_commit"),
        "approval_state": (release.get("approval_state") or {}).get("value"),
    }


def make_receipt(project: str, gate: str, choice: str, *, note: str = "",
                 state: dict | None = None, authorization_kind: str = "decision") -> dict:
    definition = GATES.get(gate)
    if not definition or definition["project"] != project:
        raise KeyError(f"unknown gate: {gate}")
    allowed = {option["id"] for option in definition["options"]}
    if choice not in allowed:
        raise ValueError(f"choice {choice!r} not in {sorted(allowed)}")
    authorized = False
    if authorization_kind == "manufacturing" and choice == "authorize" and state:
        authorized = bool(((state.get("release") or {}).get("manufacturing") or {}).get("authorized"))
    return {
        "schema": "decision-receipt/1.0",
        # 秒级时间戳会让同秒同门禁的两张回执撞 ID；加短随机后缀保证唯一
        "id": f"dr-{utc_now().replace(':', '').replace('-', '')}-{gate}-{secrets.token_hex(3)}",
        "project": project,
        "gate": gate,
        "choice": choice,
        "note": (note or "").strip()[:2000],
        "decided_at": utc_now(),
        "scope": definition["scope"],
        "candidate": candidate_identity(state),
        "authorization_kind": authorization_kind,
        "requested_authorization": authorization_kind == "manufacturing" and choice == "authorize",
        # 回执只记录“是否真的构成授权”：候选不完整时即使请求授权也为 false
        "authorizes_manufacturing": authorized,
    }


def evaluate_gates(project: str, receipts: list[dict], state: dict) -> dict:
    """推导门禁状态。返回 gate_id → {closed, reason, receipt_id, ...}。"""
    result = {}
    candidate = candidate_identity(state)
    manufacturing = ((state or {}).get("release") or {}).get("manufacturing") or {}
    for gate_id, definition in GATES.items():
        if definition["project"] != project:
            continue
        relevant = [r for r in receipts if r.get("gate") == gate_id]
        latest = relevant[-1] if relevant else None
        closed = False
        reason = "尚无回执"
        # 首次通电不再由制造授权单点决定：由 A4 前置条件 + 本人授权共同判定（见下方分支）
        if latest:
            if gate_id == "fabrication":
                same_candidate = (latest.get("candidate") or {}).get("release_hash") == candidate.get("release_hash")
                if latest.get("authorization_kind") != "manufacturing":
                    reason = "该回执是普通选择，不构成制造授权"
                elif not manufacturing.get("authorized"):
                    # 门禁关闭 = 结构批准成立 + 人工授权回执绑定当前候选；
                    # 是否“允许下单”还要看七态阶梯的制造包条件（derive.ladder），
                    # 两者不得混用——授权记录不自动等于可下单。
                    reason = "候选未获发布批准：" + "；".join(
                        manufacturing.get("reasons") or [])[:400]
                elif not same_candidate:
                    reason = "回执绑定的候选与当前候选不一致（旧授权失效）"
                else:
                    closed = latest.get("choice") == "authorize"
                    reason = "已授权当前候选" if closed else "人工选择继续 HOLD"
            elif gate_id == "first_power":
                pre_ok = bool(manufacturing.get("power_on_preconditions_met"))
                authorized = latest.get("id") and latest.get("choice") in {"authorize", "powered"}
                closed = authorized and pre_ok
                if not authorized:
                    reason = "本人尚未明确授权通电"
                elif not pre_ok:
                    missing = [p["id"] for p in (manufacturing.get("power_on_preconditions") or [])
                               if not p.get("met")]
                    reason = "通电前置条件未满足: " + ", ".join(missing)
                else:
                    reason = "授权与前置条件齐备（实际通电观察仍另记 RUNTIME 证据）"
            elif gate_id in {"print_measure", "eda_erc", "board_arrival", "version_match", "pre_power_check"}:
                closing = set(definition.get("closing_options") or [o["id"] for o in definition["options"]])
                closed = latest.get("choice") in closing
                reason = "已记录人工证据" if closed else "未记录/未通过"
            else:
                closed = latest.get("choice") in {o["id"] for o in definition["options"]}
                if closed and definition.get("scope") == "design-candidate":
                    bound = (latest.get("candidate") or {}).get("release_hash")
                    current = candidate.get("release_hash")
                    if bound and current and bound != current:
                        closed = False
                        reason = "候选已变化（回执绑定旧 release_hash），需重新确认"
                    else:
                        reason = f"已选择 {latest.get('choice')}"
                else:
                    reason = f"已选择 {latest.get('choice')}" if closed else "未选择"
        result[gate_id] = {
            **definition,
            "closed": closed,
            "reason": reason,
            "receipt_id": latest.get("id") if latest else None,
            "decided_at": latest.get("decided_at") if latest else None,
            "choice": latest.get("choice") if latest else None,
        }
    return result
