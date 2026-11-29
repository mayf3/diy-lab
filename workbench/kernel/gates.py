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
        "candidate_sources": ['source-data/christmas-buddy/architecture/architecture.json'],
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
        "candidate_sources": ['source-data/christmas-buddy/visual/visual-specs.json'],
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
        "candidate_sources": ['source-data/christmas-buddy/eda/workspace-register.json', 'source-data/christmas-buddy/eda/project-snapshot/ChristmasBuddy-V1-snapshot.zip'],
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


def _derive_project_options() -> None:
    """产品决策语义（PR #47 Review 修复）：
    - 架构 A/B 选项从权威 architecture.json 派生（B = Pi Zero 2 W 单主控，非 ESP32 单主控）；
    - 外观盲评使用真实 V1/V2 编号，绑定实际匿名渲染图及其内容哈希。"""
    import hashlib
    root = Path(__file__).resolve().parents[2]
    arch = root / "source-data/christmas-buddy/architecture/architecture.json"
    try:
        data = __import__("json").loads(arch.read_text(encoding="utf-8"))
        pa, pb = data["plan_a"], data["plan_b"]
        scores = {}
        try:
            for row in data.get("weighted_scores", []):
                if isinstance(row, dict) and "name" in row:
                    scores[row["name"]] = row
        except Exception:
            pass
        verdict = str(data.get("verdict") or "")
        GATES["architecture"]["options"] = [
            {"id": "A", "label": f"A：{pa.get('name', '')}",
             "recommended": "A" in verdict,
             "detail": "Pi 负责云端/音频；ESP32 负责 LED/按键/看护 —— " +
                       str(pa.get("esp_role", ""))[:80]},
            {"id": "B", "label": f"B：{pb.get('name', '')}",
             "recommended": "B" in verdict and "A" not in verdict,
             "detail": "Pi 单主控（" + str(pb.get("esp_role", ""))[:60] + "）；无第二 MCU"},
        ]
    except (OSError, ValueError, KeyError):
        pass  # 模型缺失时保留静态占位（不得伪造）
    media = root / "public/media/christmas-buddy"
    def sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "MISSING"
    v1, v2 = media / "blind-v1.png", media / "blind-v2.png"
    GATES["visual_blind"]["options"] = [
        {"id": "V1", "label": "V1（匿名渲染 01）", "recommended": False,
         "detail": f"blind-v1.png · sha256 {sha(v1)[:16]}"},
        {"id": "V2", "label": "V2（匿名渲染 02）", "recommended": False,
         "detail": f"blind-v2.png · sha256 {sha(v2)[:16]}"},
    ]
    GATES["visual_blind"]["candidate_sources"] = [
        "public/media/christmas-buddy/blind-v1.png",
        "public/media/christmas-buddy/blind-v2.png",
        "source-data/christmas-buddy/visual/visual-specs.json",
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


def candidate_digest(root: Path, gate: str) -> str | None:
    """门禁候选内容身份：对其 ``candidate_sources`` 文件做 (rel, sha256) 规范序哈希。
    决策回执记录该摘要；候选文件实质变更 → 摘要变化 → 旧决策显示 STALE（Task F）。"""
    import hashlib
    definition = GATES.get(gate) or {}
    sources = definition.get("candidate_sources") or []
    if not sources or root is None:
        return None
    h = hashlib.sha256()
    for rel in sorted(sources):
        f = Path(root) / rel
        sha = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else "MISSING"
        h.update(rel.encode())
        h.update(sha.encode())
    return h.hexdigest()


def candidate_identity(state: dict) -> dict:
    release = (state or {}).get("release") or {}
    return {
        "release_hash": release.get("release_hash"),
        "tuple": release.get("tuple"),
        "source_commit": release.get("source_commit"),
        "approval_state": (release.get("approval_state") or {}).get("value"),
    }


def make_receipt(project: str, gate: str, choice: str, *, note: str = "",
                 state: dict | None = None, authorization_kind: str = "decision",
                 root: Path | None = None) -> dict:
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
        "id": f"dr-{utc_now().replace(':', '').replace('-', '')}-{gate}",
        "project": project,
        "gate": gate,
        "choice": choice,
        "note": (note or "").strip()[:2000],
        "decided_at": utc_now(),
        "scope": definition["scope"],
        "candidate": candidate_identity(state),
        "candidate_digest": candidate_digest(root, gate) if root else None,
        "authorization_kind": authorization_kind,
        "requested_authorization": authorization_kind == "manufacturing" and choice == "authorize",
        # 回执只记录“是否真的构成授权”：候选不完整时即使请求授权也为 false
        "authorizes_manufacturing": authorized,
    }


def evaluate_gates(project: str, receipts: list[dict], state: dict,
                   root: Path | None = None) -> dict:
    """推导门禁状态。返回 gate_id → {closed, reason, receipt_id, stale, ...}。
    设计门禁在 root 提供时按候选内容摘要判定 STALE：候选实质变更 → 旧决策不得沿用。"""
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
        if gate_id == "first_power" and not (result.get("fabrication") or {}).get("closed"):
            result[gate_id] = {**definition, "closed": False, "reason": "制造尚未授权：不得先通电",
                               "receipt_id": None, "decided_at": None, "choice": None}
            continue
        if latest:
            if gate_id == "fabrication":
                same_candidate = (latest.get("candidate") or {}).get("release_hash") == candidate.get("release_hash")
                if latest.get("authorization_kind") != "manufacturing":
                    reason = "该回执是普通选择，不构成制造授权"
                elif not manufacturing.get("authorized"):
                    reason = "候选未满足制造条件：" + "；".join(manufacturing.get("reasons") or [])
                elif not same_candidate:
                    reason = "回执绑定的候选与当前候选不一致（旧授权失效）"
                else:
                    closed = latest.get("choice") == "authorize"
                    reason = "已授权当前候选" if closed else "人工选择继续 HOLD"
            elif gate_id == "first_power":
                closed = (latest.get("choice") in {o["id"] for o in definition["options"]}
                          and (result.get("fabrication") or {}).get("closed", False))
                reason = ("已记录首次通电观察" if closed else
                          "制造尚未授权：不得先通电" if not (result.get("fabrication") or {}).get("closed")
                          else "未记录")
            elif gate_id == "print_measure":
                closed = latest.get("choice") in {o["id"] for o in definition["options"]}
                reason = "已记录人工实测证据" if closed else "未记录"
            else:
                closed = latest.get("choice") in {o["id"] for o in definition["options"]}
                reason = f"已选择 {latest.get('choice')}" if closed else "未选择"
                # STALE：候选内容身份与回执不一致 → 请求重新确认（Task F）
                recorded = latest.get("candidate_digest")
                current = candidate_digest(root, gate_id) if root else None
                if closed and recorded and current and recorded != current:
                    closed = False
                    reason = "STALE：候选内容已实质变更，请重新确认"
        current_digest = candidate_digest(root, gate_id) if root else None
        recorded_digest = (latest or {}).get("candidate_digest")
        stale = bool(latest and recorded_digest and current_digest
                     and recorded_digest != current_digest)
        result[gate_id] = {
            **definition,
            "closed": closed,
            "reason": reason,
            "receipt_id": latest.get("id") if latest else None,
            "decided_at": latest.get("decided_at") if latest else None,
            "choice": latest.get("choice") if latest else None,
            "candidate_digest": current_digest,
            "receipt_digest": recorded_digest,
            "stale": stale,
        }
    return result


_derive_project_options()
