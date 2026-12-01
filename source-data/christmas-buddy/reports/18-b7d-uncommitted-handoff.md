# B7-D 未提交成果交接记录（共享工作区）

日期：2026-12-01｜核验人：本会话（未参与 B7-D 产出）｜基线：B7 `235cf77`

本文件只做**记录与核验**，不构成对 B7-D 成果的提交、验收或制造授权。
制造授权 HOLD 不变：不采购、不下单、不通电、不代签、不合并 main。

> **2026-12-02 更新（B7-D2）**：§6 的 3 个采纳阻塞已修复——
> 孔径 8.661→86.614mil（2.2mm）真实工程读回；补 `scripts/pcb_layout_apply.py` 并重放 0 偏差；
> PAD_NET 298 对账为 287 逻辑焊盘 + 11 条同网重复图元（U3×9、U5×4），0 缺失/0 多余/0 网络差异。
> 快照刷新为 sha256 `8132461b…`。详见 `17-phase5-b7-pcb-layout.md` §8 与 CHANGELOG B7-D2。
> 以下 §1–§6 保留 2026-12-01 的原始记录，便于审计。

---

## 1. 工作区事实

- 分支：`feat/workbench-v2-integration`；HEAD：`235cf77`（B7，已推送）。
- 工作树中存在**另一会话**的未提交改动（文件 mtime 2026-11-30 21:55–22:06），
  自称 "Phase 5 B7-D：真实 PCB 更新 + 板框/首板布局 + 契约 v3"。
- 本会话未修改、未回退、未提交这些文件；EDA 租约状态 `released`（无活跃写者）。

未提交文件（`git status`）：

```
M  CHANGELOG.md
M  scripts/mech_pcb_assembly.py
M  formal-candidate-b6/{project-snapshot.zip,receipt.json,verify-state.json}
M  mech/mech_params.json
M  mech/outputs/pcb-assembly/{assembly.json,front-section.svg,iso.svg}
M  mech/pcb-layout-prep.json
M  reports/{15-phase5-b7-power-failsafe.md,16-phase5-b7-gui-min.md}
M  workbench/web/workbench.json
?? scripts/pcb_layout_plan.py
?? formal-candidate-b6/{pcb-applied.json,pcb-drc.json,pcb-readback.json}
?? eda/pcb-bbox.json
?? mech/outputs/pcb-placement.json
?? reports/17-phase5-b7-pcb-layout.md
?? hardware/tmpchmj_8h7.json   ← 与本题无关：内容是 Space Buddy Deck R1 的临时 JSON
```

## 2. B7-D 声称的关键结果（本会话只读核对，未复跑）

| 声称 | 只读证据 | 核对 |
|---|---|---|
| `pcb_Document.importChanges(undefined, true)` 可用，推翻 B7 "无 GUI 返回 false" | `pcb-applied.json` method 字段 | 记录在案；未独立复跑 |
| PCB 61 器件 / 57 网络 | `pcb-readback.json`：COMPONENT 61、NET 57、refs_found 61、refs_missing []、nets_seen 8/8 | 与文件一致 |
| 板框 58.00×66.00mm，层 11 | `pcb-applied.json`：size_mm [58.0,66.0] | 与文件一致 |
| 2×NPTH Ø2.2 / pad Ø4.5，局部 (23,63)/(48,63) | `pcb-applied.json` holes | 与文件一致 |
| 61/61 布局写回，坐标偏差 0.0 mil | `pcb-placement.json` coverage ok、placed 61 | 与文件一致 |
| DRC 间距 0；234 No Connection（未布线） | `pcb-drc.json` totalCount 234、byRule Common 234、failedItems 0 | 与文件一致；**未布线≠PASS** |
| 机械新发现：Ø28 喇叭 @z38 与按键板 26×16 @z52 干涉 232.27mm³ | CHANGELOG B7-D 段（未提交） | 记录在案；未独立复算 |

## 3. 远程审查（B6 基线）三条 vs 当前

1. **电源**：B7 已交付 budget v2（10/10 PASS；F2 SL1206200 50°C 1.5A；TPS22965 16mΩ；
   3A 点 4.507V；浪涌 1049mA 计算；唯一超限组合 3562mA 登记不支持）。
   **B7-E 更正**：4.507V 未含线缆；v2.1 加 45mΩ 后 3A 4.372V、全白 4.463V，均不支持。
2. **失效安全**：B7 已改为“3V3_MCU 正常时的硬件默认静音”（R_G 上拉 + S3），并修正 B6 的
   "Pi 死机→shutdown"错误结论（实际 0.458V 使能态；静音靠停钟 standby）。
   **B7-E 更正**：R_G 上拉参考 3V3_MCU，3V3 掉电时不成立；K4 只到 GPIO，不是硬件静音。
3. **机械/PCB**：B7 已统一安装契约（底槽 + 2 沉头柱）并做 3D 装配校验；
   B7-D 未提交成果进一步完成真实 PCB 导入/板框/布局，但**尚未进入 git/PR**。

## 4. 仍未闭合（审查点名项在列）

- **INMP441 残留**：`mech/params.py`、`mech/mech_params.json`、
  `architecture/architecture.py/.json/.md` 仍写 INMP441（应为 ICS-43434）。
  因 `mech_params.json` 属他人未提交改动，本会话未动。
- **报告 14 旧安装指令**：仍写"四角 M2.5 孔"；报告 16/17 已取代，但缺"已作废"横幅。
- **ATTRMATCHCODE C_EN**：仍需 1 次 GUI"从库更新器件"（报告 16/17 唯一人工步）。
- **PCB 未布线**：234 No Connection；未冻结、未出制造回执。
- **机械干涉**：喇叭↔按键板 232.27mm³（B7-D 发现）。
- **实物/AI**：C1–C3 未打印测量；首板实测全未执行；GPT 未接入；家长控制待确认。
- **诚实 FAIL**：`eda_netlist_consistency` 旧注册工程 150 vs 模型 202。

## 5. 待本人决定（三选一）

- **A（推荐）**：授权本会话复核并提交 B7-D（逐项核对证据/隐私/无生产动作），
  随后做 INMP441 + architecture + 报告 14 的文档同步，并刷新 m5/回执/测试。
- **B**：由产出 B7-D 的会话自行提交；本会话只做文档同步。
- **C**：只改干净文件（architecture、报告 14），mech 的 INMP441 留给原会话；
  注意这会造成机械参数与架构文档暂时不一致。

在决定前，本会话不写任何共享/生成文件。

---

## 6. 2026-12-01 只读复核新增发现（B7-D 采纳前必须修）

对候选工程 `CB-Formal-B6-20261129-083233` 的 `.epcb2` 与 B7-D 回执做了逐字段核对，发现 3 个
**采纳阻塞项**（不是“再确认一下”，是记录与实物不一致）：

1. **安装孔实际只有 0.22mm，不是声称的 2.2mm（10× 错误）**  
   文件内 2 个 NPTH 记录：`centerX 905.51 / 1889.76 mil`（=23.0/48.0mm，位置正确）、
   `defaultPad 177.17 mil`（=4.5mm，正确）、但 `hole.width = 8.661 mil`（=**0.22mm**）。
   2.2mm 应为 86.61 mil。`8.661 = 2.2 / 0.254`，是把 1mil=0.0254mm 误写成 0.254 的十进制错误。
   报告 17/CHANGELOG 均写“Ø2.2mm”，与工程文件不一致。**按当前文件打样，M2.5 螺钉穿不过。**
2. **写回脚本缺失，不可复现**  
   `scripts/pcb_layout_plan.py` 文档写“写回由 `scripts/pcb_layout_apply.py` 执行”，
   但仓库中没有 `pcb_layout_apply.py`；`pcb-applied.json` 只有结果与方法字符串，
   没有可重放的写回代码。采纳前必须补脚本或用 CLI 记录重放。
3. **焊盘网络计数对不上**  
   物理网表 287 行 = 235 有网 + 52 NC；PCB 文件 `PAD_NET` 记录 298 条 = **246 有网 + 52 NC**。
   NC 数一致，但有网多 11 条（可能重复赋值或导入多出焊盘）。报告 17 写“235 wired + 52 NC”，
   与文件不符，需逐焊盘对账后才能声称一致。

已知但非新发现：234 No Connection（未布线）、喇叭↔按键板 232.27mm³ 干涉、
U3/U5 与螺柱 3mm 偏好间距未满足、右缘连接器焊盘跨板框出边需目检。

**结论：B7-D 方向正确、主体可用，但不能原样提交为“板框/安装孔已完成”。**
建议采纳顺序：修孔径（8.661→86.61 mil）→ 补 apply 脚本 → 对账 11 条多余 PAD_NET →
重跑读回/DRC → 再提交。

---

## 7. 2026-12-02 复核更新：2 项已修，第 3 项系我误报（撤回）

后续会话已用 `7372e60`（B7-D2）、`4191838`（D3）、`f14b78f`（D4）、`b0b4ef6`/`3088f36`（E）
继续推进。逐项复核：

1. **孔径：已修**。当前 `.epcb2` 两个 NPTH `hole=86.6142 mil=2.2mm`；
   `pcb-applied.json` 逐孔记录 expected/actual；`pcb-readback.json` 独立读回 2.2mm。位置 (23,63)/(48,63) 不变。
2. **apply 脚本：已补**。`scripts/pcb_layout_apply.py`（445 行，`MM_PER_MIL=0.0254`，
   `--holes --place` 可重放；含“孔不符则 modify”逻辑）。
3. **焊盘计数：我误报，正式撤回**。235 vs 246 的 11 条差异不是错误，是同一 padNumber 对应多个
   物理焊盘（U3 pad41=9、U5 pad3=4，共 +11）。改进后的 `pcb-readback.json` 已显式输出：
   `logical 287 / pad_net_records 298 / wired 235 / nc 52 / multi_primitive_extra 11`，
   `missing/extra/mismatch` 均为空。我此前把“逻辑焊盘行”与“物理焊盘实例”混为一谈，特此更正。

同时确认后续轮的新事实：

- **机械干涉已归零**：`4191838` 修正后 `assembly.json` 的 pcb/pi/esp32/speaker/button_board
  等 items 干涉 0（B7-D 发现的 232.27mm³ 已解决）。
- **麦克风**：`f14b78f` 改背面安装 + 板下 Ø0.5mm 声孔；readback 记录 `acoustic_hole` 0.5mm。
- **B7-E 修正了我 B7 的 4 处过度声明**（我接受并记录）：
  ① 电源 v2 漏了 USB-C 线缆压降（+45mΩ 后全白+1W VIN=4.463V，不支持；正常点须 60%+1W+扩展关）；
  ② K4 晚安键不是纯硬件静音路径（只到 Pi BCM7/ESP32 IO16，需固件）；
  ③ 3V3_MCU 轨掉电时 R_G 上拉消失，不是“默认静音”；
  ④ Pi 进程死 ≠ 数据静音（停钟才是拓扑保证；DMA 循环旧缓冲需 T10 实测）。

## 8. 当前 HEAD 独立验证（2026-12-02）

- HEAD `3088f36`；工作树仅剩无关的 `hardware/tmpchmj_8h7.json`（Space Buddy 临时文件）。
- `python3 -m unittest discover -s workbench`：**139 OK**；`python3 scripts/check.py`：通过。
- 模型：61 器件 / 202 引脚 / 56 网络（schema 0.5）；budget v2.1 **16/16 PASS**（含 cable 45mΩ）。
- 候选：readback PASS（61/61、57 网、287 逻辑/298 记录、58×66、2×Ø2.2 + 1×Ø0.5）；
  DRC 0 error / 15 warning，ATTRMATCHCODE 仅 C_EN；布局 61/61、偏差 0.0 mil。
- **发现并修复 M5 漂移**：B7-E 改了 netlist/architecture 等 10 个工件但未重建 manifest；
  `m5_manifest.py check` 原报 10 项 hash 不符。已 build：release_hash `c7f409d852df…`，
  m5_check/conformance 回执 PASS，**UNAPPROVED 不变**。

剩余真阻塞（未变）：234 No Connection 未布线、C_EN 唯一 GUI 门禁、T10 等失效实测、
线缆压降/浪涌/热实测、C1–C3 打印测量。制造授权 HOLD 不变。
