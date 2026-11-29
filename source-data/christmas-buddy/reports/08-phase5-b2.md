# Phase 5 Batch 2 交付报告：真实原理图深化 + 工作台采用

日期：2026-11-29 · 三条 Review 修复 + M5 漂移闭环 + 8135 工作台最小闭环

## 1. 三条 Review Findings

| ID | 问题 | 修复 | 复验 |
|---|---|---|---|
| #4729502007 | EDA 工程只在作者 home 目录，checkout 读者无法打开 | 仓库新增：**工程快照**（剥账号 zip）+ **可复现生成器**（eda_adapter.py）+ 恢复说明（01-workflow §从仓库复现） | 快照→独立目录→编辑器重开→回读 **38 器件**；生成器全新构建→回读 38；回执 `eda/snapshot-verify-receipt.json` |
| #4729502011 | parental.json 从未被读取，音量/就寝时段不生效 | voice v0.2：加载+校验 parental（非法拒绝运行）；跨午夜就寝窗口；播放统一 `afplay -v 0.6`；静音态禁止普通播放；回执记录实际系数 | `voice_tests.py` 19 项（含 6 项 parental 校验、跨午夜 5 边界）；真实 selftest 回执 `volume_factor_applied: 0.6` |
| #4729502012 | ASR/TTS 失败时录音残留 | TemporaryDirectory + try/finally 全路径统一清理；启动清扫 >15min 历史残留（异常退出恢复） | 故障注入：ASR 抛错→临时目录已删；TTS 抛错同样；stale 清扫实测 |

## 2. 电子线

- **T12 真实网表逐引脚一致性**：编辑器导出网表（91328 字符，`eda/exports/`）↔ 模型网表：
  **150/150 全等**（0 不一致/0 缺失/0 多余）。方法明确排除"API ok 或导线数"这类弱证据。
- **选型表 v0.1**（`eda/selection-table.json/md`）：38 行，区分模块（无单一贴片 C 号）/
  板载芯片/无源连接器；**C 编号如实『待核』**（本机无联网核对渠道时不虚构）。
- 快照：4 项文件（eprj3/ecfg/esch2/epcb2）+ 剥离 owner/creator/nickname 字段，
  566KB zip 入仓。
- 边界：符号仍为自绘（封装空）；库符号/C 号/3D/库存核对与真实封装替换为下一轮主工作。

## 3. 软件线（voice v0.2）

- Provider 接口：TemplateProvider（默认）/ OpenAICompatibleProvider（需 OPENAI_API_KEY，
  **ChatGPT 订阅不含 API 额度**，未授权不发起网络请求）。
- 明确未实现（不冒充）：内容过滤（占位）、云端隐私控制（声明）、硬件静音（PCB 阶段）。
- `--talk` 为切换式录音（回车开始/结束），**非真 PTT**（真 PTT 需键盘按住事件驱动，标注待办）。
- 成年人测试数据验收；不开展儿童真实使用。

## 4. 机械线

- C1/C2/C3 测量位置示意图：`public/media/christmas-buddy/measure-c{1,2,3}.png`。
- 切片：参数与材料/时间估算在 `slicing-settings.md`；本机 BambuStudio 02.08.02.61（GUI 可用；
  脚本化切片需完整 printer profile，留人工/GUI）。OB-2 未解除。

## 5. 工作台（8135 最小闭环）

- 采纳 PR #28 工作台（serve.py 567 行 + catalog + 两套测试 30 项全绿）到本集成分支。
- christmas-buddy 条目**由回执生成**（组件数/一致性/ASR 转写/未处理 findings 均读文件，无硬编码）。
- 页面实测（headless Chrome 截图 `public/media/christmas-buddy/workbench-8136.png`）：
  阶段轨迹、网表一致性、三项决策（待你签字）、Review Findings、12 项交付物、5 项待办。
- 决策回执 API：`POST /api/decisions`（严格校验三 id×枚举值，写绑定时间/候选证据/授权范围
  —— 明确"设计候选确认，不构成制造授权"）；验证后测试记录已清除，全部保持待决。
- 动作白名单：open_eda / open_project / **open_cbu_eda**（固定登记路径）；仅 127.0.0.1 绑定（lsof 实测）。
- **端口说明**：8135 被并行会话 `diy-lab-integration/workbench/serve.py` 占用（其已有 gates 结构），
  本分支验收于 **8136**，未触碰他人工作树/进程。

## 6. M5 治理

- 漂移实测：`print-coupon/` 目录哈希漂移 + 清单 8→9 项 + release_hash 变化 → 按既有流程
  重建 → 收敛（`52bc0044ff0d… / 66dedc98564a…`）；对抗矩阵回归全绿。
- 分层登记：预研源文件（快照/Adapter/回执）入阶段快照，不标记为制造完成；正式制造包仍 NOT_YET。
- 环境固定：`tool-versions.json`（Python 3.14.7 / cadquery 2.8 / Lean 4.19 / LCEDA V4.1.105 …）。

## 7. 下一轮

T12 续（C 号/封装/库符号/3D）→ T13 58×66 候选布局 + DRC → T14 联合验证与制造包；
麦克风权限后 `--talk` 真实录音；C1-C3 打印实测（OB-2）。
