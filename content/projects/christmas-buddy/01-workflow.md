# Christmas Buddy｜第 1 步：工程预研（已完成）与架构决策

> **新手提示**：本页是深入参考。官方文档、参数与报价核对由 Agent 在有工具权限时自行完成；你需要做的只有两类事——确认方向（架构/外观）和批准花钱的动作。

## 目标

本章交付 Christmas Buddy V1 的完整预研结论与下一步决策点。预研部分已完成（2026-11-28），当前唯一待办是**你确认电子架构与外观方向**。

## 准备

- 预研报告：`source-data/christmas-buddy/reports/00-preresearch-report.md`
- 架构比较：`source-data/christmas-buddy/architecture/architecture.md`
- 渲染图（盲评用）：`public/media/christmas-buddy/`
- 本步骤无需购买任何物料。

## 操作

1. 读预研报告的「决策摘要」一节（约 5 分钟）。
2. 回复两件事：① 电子架构选 **方案 A**（Pi + ESP32-S3 协处理器，推荐）还是 **方案 B**（Pi 单主控）；② 两张匿名渲染图 V1/V2 你更喜欢哪张。
3. 确认后 Agent 才会开始 EDA 客户端建图（T-SCH）。

### 外观盲评（V1/V2 匿名，答完再翻答案）

|V1|V2|
|---|---|
| ![](../../../media/christmas-buddy/blind-v1.png) | ![](../../../media/christmas-buddy/blind-v2.png) |

按 5 个维度各打 1–5 分：可爱度 / 圣诞氛围 / 做工精致感 / 与 Apple·TE 参考的接近度 / 孩子第一眼吸引力。
（对应关系在盲评完成前不公开；打分后写入下表即可。）

## 验收

- [x] 电源预算门禁 6/6 通过（常规最坏 1.13A，3A 适配器裕量 2.7×）。
- [x] 网表 ERC 0 错误；机械装配检查 20/20；Lean 23 条定理公理审计干净。
- [ ] 架构决策：用户明确选择 A 或 B。
- [ ] 盲评记录：两案各 5 维度打分写入 visual-specs。

## 出问题怎么办

- 若你对方案 A/B 有新约束（比如想先做不带语音的版本）——直接提出，架构比较会按新权重重跑，机械与电源模型参数化程度足以快速适配。
- 若渲染图与你想象差距大——描述具体哪里不对（比例/颜色/风格），参数模型可调。
- 任何「下单/采购」类动作在你确认前不会发生；如果 Agent 报告里出现未经确认的订单，立即终止。

下一关：架构确认 → 嘉立创 EDA 建图（T-SCH）。

## Phase 5 · 真实产物（2026-11-29 起优先展示）

> 本阶段不再增加治理检查器；一切进展以**可打开/可操作/可观看**的真实产物衡量。
> 详细状态与回执见 `source-data/christmas-buddy/reports/07-phase5-t11-t12-eda-workspace.md`。

### 嘉立创 EDA 真实工程（T11 完成）

- 工程位置：`~/Documents/LCEDA-Pro/projects/ChristmasBuddy-V1/ChristmasBuddy-V1.eprj3`
  （本地 `.eprj3` 文件夹化工程，用嘉立创EDA专业版打开即可编辑）。
- 原理图 v0.1：**38 个器件**（真实位号 + 数据手册级引脚名）与 **150 条带网络名的导线**，
  与 M5 模型网表（38 器件/54 网络）同源；符号为自绘矩形（正式库符号与 C 编号锁定在 T12 下一轮）。
- 布局预览（由生成同源数据绘制，非编辑器截图）：

![原理图布局预览](/media/christmas-buddy/eda-sch-crop-mcu.png)

![连接器区预览](/media/christmas-buddy/eda-sch-crop-conn.png)

### AI 语音原型（§7 链路真实跑通）

- 按住说话 → **本地 ASR**（mlx_whisper whisper-large-v3-turbo，离线）→ LLM（可插拔；默认本地角色模板，
  真实服务需家长 GATE 授权，**ChatGPT 订阅不含 API 额度**）→ **本地 TTS**（macOS 中文语音）→ 播放。
- 安全：晚安/静音/停止在 LLM **之前**由本地硬规则裁决；云端输出永不具备硬件控制权限。
- 实测回执：`source-data/christmas-buddy/ai/demo-output/receipt.json`（TTS 合成问句→ASR 回读→回复音频）。

### 试打印入口（待人工打印实测）

- C1/C2/C3 测件 STL + 切片设置 + 材料估算（由 STL 体积计算，合计≈12g）+ 测量说明：
  `source-data/christmas-buddy/mech/outputs/print-coupon/slicing-settings.md`。
- **未实测前不解除打印公差假设（OB-2）**；测量数据只接受人工填写。

### 当前阻塞（需要你）

1. **EDA 路线确认**：本地 `.eprj3` 工程已按推荐路线打通；如需云端团队工程请提供 teamUuid。
2. **架构 A/B 签字（A05）**：A=4.15 vs B=3.43，推荐 A（Pi Zero 2W + ESP32-S3）。
3. **盲评 V1/V2**：答案在 blind-key.md，家长/用户打分后写入 visual-specs。
4. **麦克风权限**：授予后跑 `--talk` 真实录音回执。
5. **打印与实测**：C1-C3 打印后用卡尺填 measurement-record.csv。
