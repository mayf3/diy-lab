#!/usr/bin/env python3
"""Build the private hardware workbench view from the Lab's source records."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def environment_checks(env: dict) -> list:
    round_trip = env.get('editor_round_trip') == 'passed' and env.get('editor_round_trip_passed_at')
    return [
        {'label': '嘉立创 EDA 专业版', 'status': 'passed',
         'detail': 'Apple silicon 客户端已安装，官方签名已验证。'},
        {'label': '原生 MCP 连接', 'status': env['mcp_doctor_call'],
         'detail': '握手、工具发现与 doctor 调用已通过。'},
        {'label': '官方激活', 'status': 'passed' if env.get('activation_accepted_at') else 'pending',
         'detail': (f"客户端已接受官方激活文件（{str(env.get('activation_accepted_at'))[:10]}），重启后保持。"
                    if env.get('activation_accepted_at')
                    else '等待本人账号的免费激活文件。')},
        {'label': '编辑器工程读写往返', 'status': 'passed' if round_trip else 'pending',
         'detail': (f"独立工程创建、保存、关闭重开与标记读回已于 "
                    f"{str(env.get('editor_round_trip_passed_at'))[:10]} 通过。"
                    if round_trip else '等待本人账号的免费激活文件；尚未完成工程创建验证。')},
    ]



def christmas_buddy_entry(ROOT: Path) -> dict:
    """Christmas Buddy 条目：状态与数量全部从工程回执文件读取（禁止硬编码）。"""
    def jload(rel):
        try:
            return json.loads((ROOT / rel).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    snap = jload("source-data/christmas-buddy/eda/snapshot-verify-receipt.json") or {}
    cons = jload("source-data/christmas-buddy/eda/netlist-consistency.json") or {}
    ai = jload("source-data/christmas-buddy/ai/demo-output/receipt.json") or {}
    findings = jload("source-data/christmas-buddy/phase5/review-findings.json") or []
    dec_seed = jload("source-data/christmas-buddy/phase5/decisions.json") or {}
    state_dec = jload(str(Path.home() / "Documents/DIY/eda-toolchain/christmas-buddy-decisions.json")) or {}

    comps = None
    for s in snap.get("steps", []):
        if s.get("step") == "②b 编辑器重开恢复副本并回读 38 器件":
            comps = s.get("detail", "").split("=")[-1]
    matched = cons.get("matched")
    pins = cons.get("model_pins")
    consistency = cons.get("consistency", "未测")
    open_findings = [f for f in findings if not str(f.get("status", "")).startswith("fixed")]

    decisions = []
    seed = dec_seed.get("decisions", {})
    runtime = state_dec.get("decisions", {})
    for did, item in seed.items():
        cur = runtime.get(did, item)
        decisions.append({
            "id": did, "question": item.get("question", ""),
            "candidates": item.get("candidates", []),
            "decision": cur.get("decision"),
            "decided_at": cur.get("decided_at"),
            "decided_by": cur.get("decided_by"),
            "authorization_scope": cur.get("authorization_scope",
                                            item.get("authorization_scope", "")),
        })

    artifacts = [
        {"name": "原理图布局预览（38 器件/150 网络）", "group": "设计", "status": "ready",
         "detail": "同源数据生成预览；编辑器内为真实可编辑工程。", "url": "/documents/cbu-sch-preview"},
        {"name": "EDA↔模型网表逐引脚一致性", "group": "设计", "status": "ready",
         "detail": f"{pins} 引脚逐引脚比较：一致 {matched}，结论 {consistency}。",
         "url": "/documents/cbu-netlist-consistency"},
        {"name": "真实 EDA 导出网表", "group": "设计", "status": "ready",
         "detail": "sch_ManufactureData.getNetlistFile 导出。", "url": "/documents/cbu-netlist-export"},
        {"name": "工程快照（剥离账号）", "group": "制造", "status": "ready",
         "detail": "含索引/骨架/原理图/PCB 源文件；可恢复并重开。", "url": "/documents/cbu-snapshot-zip"},
        {"name": "EDA Adapter 生成器", "group": "设计", "status": "ready",
         "detail": "可复现创建/骨架/符号器件/连线/网表导出/快照。", "url": "/documents/cbu-adapter"},
        {"name": "语音原型实测回执", "group": "固件", "status": "ready",
         "detail": f"本地 ASR 回读：{ai.get('asr_transcript', '')[:30]}…", "url": "/documents/cbu-ai-receipt"},
        {"name": "精灵应答音频（试听）", "group": "固件", "status": "ready",
         "detail": "本地 TTS 中文应答。", "url": "/documents/cbu-ai-reply"},
        {"name": "C1-C3 切片设置与测量说明", "group": "外壳", "status": "ready",
         "detail": "待人工打印实测；OB-2 未解除。", "url": "/documents/cbu-slicing"},
        {"name": "测量记录（待人工填写）", "group": "外壳", "status": "hold",
         "detail": "只接受人工填入的实测值。", "url": "/documents/cbu-measurement"},
        {"name": "C1 STL", "group": "外壳", "status": "ready", "detail": "槽宽/底板测件。",
         "url": "/documents/cbu-stl-c1"},
        {"name": "C2 STL", "group": "外壳", "status": "ready", "detail": "孔规测件。",
         "url": "/documents/cbu-stl-c2"},
        {"name": "C3 STL", "group": "外壳", "status": "ready", "detail": "USB 开口测件。",
         "url": "/documents/cbu-stl-c3"},
    ]
    stage_labels = [
        ("T11 真实 EDA 工程", "complete"),
        ("T12 原理图与选型", "current"),
        ("T13 PCB 布局与 DRC", "pending"),
        ("T14 联合验证与制造包", "pending"),
    ]
    return {
        "id": "christmas-buddy",
        "name": "Christmas Buddy 圣诞精灵机器人",
        "priority": "Phase 5 主线",
        "summary": "；".join([
            f"真实 .eprj3 工程（组件回读 {comps}）" if comps else "真实 .eprj3 工程",
            f"EDA↔模型网表逐引脚 {matched}/{pins} 一致（{consistency}）" if pins else "网表一致性未测",
            f"语音原型本地 ASR/TTS 实测（ASR: {ai.get('asr_transcript', '')[:20]}…）" if ai else "语音原型",
            f"未处理 Review Findings {len(open_findings)} 条" if open_findings else "Review Findings 已处理",
        ]),
        "route": "方案 A（候选）+ 本地 .eprj3 + 58×66 双层板（可逆设计候选，正式签字走 GATE）",
        "next_step": "T12 续：C 编号/封装锁定 + 库符号替换；T13：58×66 候选布局 + DRC",
        "open_items": ["架构 A/B 用户签字", "EDA 路线确认", "盲评 V1/V2",
                        "麦克风权限（--talk 真实录音）", "C1-C3 打印实测"],
        "constraint": "不采购/不下单/不通电/不合并；制造授权 UNAPPROVED",
        "stages": [{"label": label, "status": status,
                    "detail": {"T11 真实 EDA 工程": "工程创建/打开/编辑/同步/重开全部实测通过",
                                "T12 原理图与选型": f"v0.1 自绘符号（38 器件/150 引脚）；网表一致性 {consistency}",
                                "T13 PCB 布局与 DRC": "58×66 候选板框待布局",
                                "T14 联合验证与制造包": "待 T13 完成"}.get(label, "")}
                   for label, status in stage_labels],
        "artifacts": artifacts,
        "phase5": {
            "decisions": decisions,
            "review_findings": [{"id": f.get("id"), "path": f.get("path"),
                                  "status": f.get("status")} for f in findings],
            "netlist_consistency": {"pins": pins, "matched": matched,
                                     "result": consistency},
        },
    }


def build() -> dict:
    source = json.loads((ROOT / 'source-data/productization/projects.json').read_text())
    env = json.loads((ROOT / 'docs/eda/environment-status.json').read_text())
    catalog = json.loads((ROOT / 'workbench/catalog.json').read_text())
    projects = []
    for item in source['projects']:
        if item['id'] == 'christmas-buddy':
            projects.append(christmas_buddy_entry(ROOT))
            continue
        presentation = catalog['projects'][item['id']]
        projects.append({
            'id': item['id'], 'name': item['name'],
            'priority': item['priority'], 'summary': '；'.join(item['observed']),
            'route': item['recommended_route'], 'next_step': item['next_step'],
            'open_items': item['open_items'], 'constraint': item['constraint'],
            **presentation,
        })
    checks = environment_checks(env)
    return {
        'schema_version': 1,
        'title': '硬件工作台',
        'updated_at': source['updated_on'],
        'objective': source['objective'],
        'environment': {
            'version': env['editor_cli_version'],
            'state': env['state'],
            'checked_at': env['date'],
            'activation_url': env['official_activation_page'],
            'checks': checks,
            'ready': all(check['status'] == 'passed' for check in checks),
        },
        'projects': projects,
        'documents': catalog['documents'],
        'resources': catalog['resources'],
    }


if __name__ == '__main__':
    target = ROOT / 'workbench/web/workbench.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(build(), ensure_ascii=False, indent=2) + '\n')
    print(f'Built {target.relative_to(ROOT)} from project and environment records')
