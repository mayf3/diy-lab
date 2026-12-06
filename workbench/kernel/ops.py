"""操作分级：只读 / 重新生成 / 正式冻结。

工作台 HTTP 层永远只做 **只读** 与 **记录人工决策**；重新生成与冻结必须由本机
CLI 显式发起（防止页面变成任意命令执行入口）。

| 级别 | 典型动作 | 是否改工件 | 入口 |
|---|---|---|---|
| readonly | 看状态/环境/追溯/打开文档 | 否 | HTTP + CLI |
| regenerate | 跑检查、重建 workbench.json、重建候选 | 是（生成物） | CLI `run_check.py` / `build_data.py` |
| freeze | 写 release-spec 四元组/批准元数据 | 是（候选身份） | CLI `freeze.py`，需人工回执 |
"""
from __future__ import annotations

TIERS = {
    "readonly": {
        "label": "只读验证",
        "description": "读取工件、运行只读探针、展示追溯；不修改任何工件或候选身份。",
        "changes_artifacts": False,
        "http_allowed": True,
        "examples": ["GET /api/workbench", "GET /api/status", "环境探针", "打开文档（白名单）"],
    },
    "regenerate": {
        "label": "重新生成工件",
        "description": "运行检查器、写回执、重建派生视图；不改变已冻结候选的身份字段。",
        "changes_artifacts": True,
        "http_allowed": False,
        "cli": "python3 workbench/run_check.py <project> <check|all>",
        "examples": ["lean_proof", "m5_check", "adversarial", "mech_assembly", "build_data"],
    },
    "freeze": {
        "label": "正式冻结",
        "description": "写入 release-spec 的四元组/批准记录，产生新候选身份；必须有人工授权回执。",
        "changes_artifacts": True,
        "http_allowed": False,
        "cli": "python3 workbench/freeze.py <project> --tuple ... --approve <approver> --decision <receipt-id>",
        "examples": ["冻结 PCB 段版本", "登记批准人", "生成新候选"],
    },
}


def describe() -> dict:
    return {
        "schema": "operation-tiers/1.0",
        "note": "HTTP 不提供任意命令执行；重新生成与冻结只能由本机 CLI 发起。",
        "manufacturing_approval_http": {
            "enabled": False,
            "reason": "A 轨收口期间制造批准禁用；隔离全链验收通过后由本人在本机以 freeze.py --approve 执行",
        },
        "tiers": TIERS,
        "http_endpoints": {
            "readonly": ["/api/workbench", "/api/status", "/api/decisions", "/api/operations", "/api/notes"],
            "write": ["/api/notes（本人备注）", "/api/decisions（人工决策回执）", "/api/actions（仅打开已登记应用/目录）"],
        },
    }
