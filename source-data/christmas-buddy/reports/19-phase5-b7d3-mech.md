# Phase 5 B7-D3：真实 CAD 干涉复核与前端布局修正

日期：2026-12-02｜基线：B7-D2 `7372e60`｜制造授权：**HOLD 不变**（不采购、不下单、不通电、不代签、不合并 main）

本轮只做机械/证据层，不改原理图、不改 EDA 候选工程、不改 PCB 布局。结论先说：
**旧报告里的 232.27mm³ 是检查脚本复制坐标漂移后的少报；真实 CAD 是 462mm³。**
喇叭/按键/星星灯三处干涉已用参数化布局清零；暴露出的麦克风安装方向问题**未修**，登记为 B8 阻塞。

---

## 1. 发现：检查脚本与真实 CAD 不是同一份几何

`scripts/mech_pcb_assembly.py` 原先把喇叭、按键板硬编码成另一套坐标：

| 件 | 旧检查脚本 | 真实 `build_mech.build_common_core()` |
|---|---|---|
| 喇叭 | y=30.0–35.2 | **y=27.0–32.2** |
| 按键板 | y=30.0–31.6，z=44–60 | y=29.6–30.4，z=44–60 |
| 星星灯 | 未纳入 | y=30.7–32.3，z=18–34 |
| 按键帽 | 未纳入 | 4×6×4.3×6，y=30.4–34.7 |

因此旧 `assembly.json` 只报了 `speaker × key_sat = 232.27mm³`。用真实实体重算：

| 件对 | 真实干涉 |
|---|---|
| speaker × button_board | 116.14 mm³ |
| speaker × star_module | **220.69 mm³** |
| speaker × btn_00 | 62.54 mm³ |
| speaker × btn_10 | 62.54 mm³ |
| **合计** | **461.91 mm³** |

星星灯和两个下排按键帽此前完全没有进入件-件检查。B7-D 的“喇叭↔按键板 232mm³”不能作为完整结论。

---

## 2. 修正：前端三段式布局

约束（真实壳体，方案 A/B 共同）：

- 方案 B 体腔从 z=10 开始，方案 A 从 z=8；按键板底不能低于 10.5（留 0.5mm）。
- 喇叭 Ø28：顶边在 z=53 时，方案 B 内半径 36.2，喇叭角点半径 35.11，剩 1.09mm。
- 按键帽 6×6、pitch 8：14mm 板高即可容纳两排，帽顶到板边齐平。
- 星星灯 16×16：放到喇叭上方，顶部角点半径 33.28；z=69.5 时方案 A 内半径 34.64，剩 1.36mm。

`mech/params.py` 的新值：

| 参数 | 旧 | 新 | 说明 |
|---|---|---|---|
| speaker.z | 38.0 | **39.0** | 给星星灯留 0.5mm；栅格行由 `openings.py` 按 z±6 派生（33/45） |
| buttons.z | 52.0 | **17.5** | 移到喇叭下方；避开喇叭与体腔起点 |
| buttons.board_h | 16.0 | **14.0** | 两排 6mm 帽 + pitch 8 的最小板高 |
| buttons.y | 硬编码 30.0 | **29.5** | 参数化；方案 B 帽角点距内壁 1.19mm |
| star.z | 26.0 | **61.5** | 移到喇叭上方；原位置与喇叭 220.69mm³ 相交 |
| star.y | 硬编码 31.5 | **30.5** | 顶部角点距方案 A 内壁 ≥2.3mm |

`build_mech.py` 不再硬编码按键/星星的 y；`openings.py` 的格栅行不再写死 32/44。
`scripts/mech_pcb_assembly.py` 改为直接复用 `build_common_core()`，机械侧只保留一份几何。

### 2.1 修正后结果

`python3.14 source-data/christmas-buddy/mech/build_mech.py`：

- 方案 A/B 均 **26/26 PASS**；功能内核全部在内腔，前后壳/头/帽干涉 0。
- 格栅 16 槽贯穿、开孔面积 400mm² ≥ 369mm²、USB-C/麦克风声孔贯穿均 PASS。

`python3.14 scripts/mech_pcb_assembly.py`：

- 15 个包络/实体 vs 壳体：**全部 0mm³**。
- 件-件 120 对：喇叭、按键板、4 个按键帽、星星灯、Pi、排母、ESP32、C_BULK、L1、USB-C 之间
  **全部 <0.01mm³**。
- 唯一 FAIL：`pcb × mic = 10.88mm³`（见 §3）。

---

## 3. 新暴露的阻塞：ICS-43434 底部拾音孔与 PCB 正面放置矛盾

> **B7-D4 已修（2026-12-02，`reports/20-phase5-b7d4-mic.md`）**：U5 已翻到 PCB 背面，
> 板下 Ø0.5mm NPTH 声孔在 `(53.781,60.0)`，正面 Ø2.0mm 声管按壳内壁裁切；
> `pcb×mic` 与 `mic_tube×壳` 均 **0mm³**。声学密封/漏气率仍未实测；DRC 的 2 条
> U5 封装 slot-region 伪冲突已登记，制造前需库/GUI 例外。以下为当时的阻塞记录，保留不改写。

真实 CAD 量到 `pcb × mic = 10.88mm³`。这不是公差，是麦克风安装方向错误：

- TDK 产品页（2026-12-02 查看）明确：**ICS-43434 是 bottom port microphone，Port Location=Bottom**；
  `https://invensense.tdk.com/products/digital/ics-43434/`
- 数据手册 DS-000069 Rev1.2 的库存快照也写“底部拾音孔”（`eda/netlist.json` 的 `ics43434` 备注）。
- 当前机械模型把 U5 放在 PCB 正面 y=0–1.8；PCB 实体 y=±0.8，实体相交 10.88mm³。
- 当前 PCB 布局契约 `mic` 区也写 `side: front`（`mech/pcb-layout-prep.json`）。
- 底部端口麦在正面时，拾音孔朝 PCB，无法朝向前壳 Ø2.2 声孔；正确方向应是
  **U5 放背面 + PCB 下 NPTH 声孔 + 从前壳到板面的声管/密封**（当前约 33mm），
  或改用 top-port 器件/柔性板方案。

本轮**没有**改 PCB 布局，也没有把 U5 模型挪到背面来“做绿”检查。原因：
两种改法都需要声学通道/PCB 声孔一起定，单独挪器件会制造“机械 PASS、PCB 仍正面”的新漂移。
该项已写入 `assembly.json` 的 `blockers` 和 `unknowns`，留给 B8 声学/PCB 轮。

另一个采购事实：TDK 产品页把 ICS-43434 标为 **EOL**。LCSC 现货只够原型；
长期复刻需要替代料或最后订购，不能把“当前有库存”当成可持续选型。

---

## 4. 未做 / 仍 HOLD

- PCB 布线：234 No Connection 不变。
- C_EN `ATTRMATCHCODE`：仍需 GUI『从库更新器件』一次；API 路径 B7-D2 已证伪，本轮未重试。
- 麦克风：U5 背面/板下声孔/33mm 声管未做；PCB 布局 `side=front` 未改。
- 首板实测：3A 最低线压降、浪涌/tR、QOD 放电、conn_trace 毫欧、C_OUT DC-bias 全部未执行。
- 实物：C1–C3 未打印测量；新按键/星星位置未做手板。
- 制造授权 HOLD 不变。

---

## 5. 证据入口

- 真实装配：`mech/outputs/pcb-assembly/assembly.json`（含 `blockers`/`unknowns`）
- 剖视/等轴测：`mech/outputs/pcb-assembly/front-section.svg`、`iso.svg`
- 机械参数：`mech/mech_params.json`、`mech/params.py`
- 机械装配回执：`mech/assembly_check.json`（26/26 PASS）
- 布局契约：`mech/pcb-layout-prep.json`（喇叭 z=39、按键 26×14@17.5、mic HOLD 注记）
- 本报告：`reports/19-phase5-b7d3-mech.md`
