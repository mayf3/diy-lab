# Phase 5 B7-D：真实 PCB 更新、板框与首板布局

日期：2026-11-30｜基线：B7 `235cf77`（B6 `7a83b98` 后的电路修订轮）
候选工程：`~/Documents/LCEDA-Pro/projects/CB-Formal-B6-20261129-083233`
制造授权：**HOLD 不变**（不采购、不下单、不通电、不代签、不合并 main）

> **B7-D2 复核注（2026-12-02）**：本报告初版的 3 个采纳阻塞已修复，数据已重算：
> ① 安装孔初版实际写入 **8.661mil=0.22mm**，已修为 **86.614mil=2.2mm**；
> ② 补 `scripts/pcb_layout_apply.py`（可重放 import/outline/holes/place + 读回）；
> ③ PAD_NET 298 = 物理网表 **287 逻辑焊盘**（235 有网+52 NC）+ **11 条同网重复图元**
> （U3 散热焊盘 41×9、U5 GND 焊盘 3×4），按位号/脚号对账 0 差异。
> 快照已刷新为 sha256 `8132461b…`（250203 bytes）。详见 §8。
>
> **B7-D3 复核注（2026-12-02，`reports/19-phase5-b7d3-mech.md`）**：§5 的“喇叭×按键板 232.27mm³”
> 是检查脚本复制坐标漂移后的**少报**；真实 CAD 为 **461.91mm³**（喇叭×按键板 116.14、喇叭×星星灯 220.69、
> 喇叭×下排按键帽 2×62.54）。已用真实 `build_common_core()` 重算并参数化修正：喇叭/按键/星星灯三处
> 干涉归零；新暴露 `pcb×mic 10.88mm³`（ICS-43434 底部拾音孔 vs 正面放置），未修，登记为 B8 阻塞。
>
> **B7-E 复核注（2026-12-02，`reports/21-phase5-b7e-independent-review.md`）**：电源预算加入
> 45mΩ 线缆后，全白/3A 不再是可工作点；这是**电源/固件约束**，不推翻本报告的 61 件布局、
> 58×66mm 板框、0 碰撞/0 偏差。没有因 B7-E 改布局；若 B8 加 K4 硬件静音/3V3 监督器，才需重排。
>
> **B7-F 追加（2026-12-02，`reports/22-phase5-b7f-eda-3d-evidence.md`）**：真实 PCB STEP ×
> `scheme_a` 壳发现 ESP32 天线端 **0.146mm³ 模型级接触**（`scheme_b` 为 0）；B7-D 的 61 件布局/
> 0 偏差不变，但简化 ESP32 盒未按 rot=90 旋转（18×25.5 → 25.5×18）；先修包络，再定 U3 +1.0mm
> 或壳局部让位，否则会把 234 条线布在待返工的布局上。

---

## 1. 本轮推翻的 B7 结论

B7 写“`pcb_Document.importChanges` 无 GUI 返回 false（B5 实测），本轮交付参数化布局，EDA 内放置按 16 号操作单执行”。本轮用官方文档路径复现成功：

```js
await eda.dmt_EditorControl.openDocument("<pcb_uuid>");
const imported = await eda.pcb_Document.importChanges(undefined, true); // force=true
// → true
```

`force=true` 是官方为 CLI 非交互场景提供的“跳过确认弹窗、自动全量导入、等待完成”参数（`doc api --class-name PCB_Document --method-name importChanges`）。B5 的失败不是 API 不可用，而是没有同时满足“原理图与 PCB 已由同一 Board 关联 + force=true”。

**结论：从原理图更新 PCB 不再需要人做 GUI。** 16 号操作单只剩 ATTRMATCHCODE 一项。

---

## 2. 真实 PCB 结果

| 项 | 结果 | 证据 |
|---|---|---|
| 器件 | **61/61** 导入 | `pcb-readback.json` |
| 网络 | **57**，关键网 8/8 命中 | `pcb-readback.json` |
| 焊盘连线 | 物理网表 **287 逻辑焊盘 = 235 wired + 52 NC**；PCB 文件 **298 条 PAD_NET**（+11 条同网重复图元，见 §8） | `pcb-readback.json` |
| 板框 | **58.00×66.00mm**，层 11 Board Outline，线宽 0.1mm | `pcb-applied.json` |
| 安装孔 | **2× NPTH 孔径 2.2mm（86.614mil）/ pad 4.5mm**，局部 (23,63)、(48,63)；B7-D2 修正后文件级读回 2.2mm | `pcb-applied.json`、`pcb-readback.json` |
| 布局 | 61/61 写回，逐器件坐标偏差 **0.0 mil**；B7-D2 `--holes --place` 重放仍 0.0 mil | `pcb-applied.json` |
| 碰撞 | 同面 AABB **0 碰撞**；硬 keepout **0**；软警告 2（U3/U5 与 M2.5 柱 3mm 偏好间距） | `mech/outputs/pcb-placement.json` |
| DRC | **234 No Connection（未布线：SMD 199 + TH 35）**；B7-D4 另有 **2 条 U5 封装 slot-region 伪冲突**（见 §5 注） | `pcb-drc.json` |

DRC 的 `state=failed` 主要表示 234 个焊盘尚未走线，不是布局间距失败。B7-D4 的 2 条 `copperThickness1oz` 是 U5 封装 package-port slot region 与 0.5mm 板孔的有意重叠（DS-000069 要求板孔大于端口），已登记 `known_false_positives`，制造前需封装库/GUI 例外。**没有宣称 DRC PASS**；出制造回执前必须完成布线并把 No Connection 清零。`pcb_Drc.check(true,false,true)` 返回的是“Connection Error → 网络 → 焊盘”分组树，B7-D2 在 `scripts/pcb_layout_apply.py` 中递归展平后计数；不要把顶层数组长度 1 当成 1 个错误。

---

## 3. 布局契约 v3：修掉的三个真实契约错误

1. **`C_VBUS` 已不存在**：B7 的 `usb_c_power` zone 仍引用它，而 v0.5 网表 61 器件中没有该位号。v3 删除，并新增“每个网表位号必须且只能出现在一个 zone”的强制校验（`scripts/pcb_layout_plan.py`）。
2. **Pi 方向矛盾**：B7 `mech_params.pi` 写 `w=65, d=30`（长边沿 X），但 PCB 的 2×20 排母 51mm 沿 Z。Pi Zero 2 W 的 40P 排母沿 65mm 长边，因此长边必须沿 Z。v3 改为 **30(X)×65(Z)**，Pi 局部 x 10–40、z 4–69；装配脚本同步更正。
3. **ESP32 区与排母区重叠**：B7 `esp32` x0–18 与 `pi_header` x15–25 在 x15–18 重叠。v3 把排母区移到 x20–30（体 x22.45–27.55），ESP32 保持 x0–18，净空 4.45mm。

另外补全了 B7 未分区的 15 个位号：F2/F3/J8/U6/Q1/S1–S3/R_G/R_MODE/R_CC1/R_CC2/C_U6A/C_U6B/C_LED4；C_LED1–4 归入 `led_buffer_power` 统一去耦。

---

## 4. 布局方法

- `scripts/pcb_layout_plan.py`：读网表 + 契约 + 导入后真实焊盘包络（`eda/pcb-bbox.json`），大件/边缘连接器手工坐标，其余按 zone 货架装箱（0.7mm 间距，允许 90°），输出 `mech/outputs/pcb-placement.json`。
- 碰撞：同面 AABB；THT（U1）与两面都检查；背面件（J1/J8/J9/SW5/C_BST/C_INHF）单独计面。
- keepout：z<2 底槽、安装孔（硬 1mm / 软 3mm）、ESP32 天线区、mic 声孔区（排除自身）。
- 写回：`scripts/pcb_layout_apply.py`（B7-D2 补齐）——`importChanges`（可选）、层 11 板框、层 12 NPTH（孔径按 mil）、`pcb_PrimitiveComponent.modify` 逐位号、`pcb_Document.save()`，随后全量读回并写 `pcb-applied.json`。
- 读回：`scripts/pcb_readback.py` 做文件级焊盘对账（不依赖会话）；`pcb_layout_apply.py --verify-only` 做 API 级读回，偏差 0.0 mil。

---

## 5. 机械侧补检（B7 漏项）

B7 的 `assembly_check` 只做“每个包络 vs 壳体”，没有做件-件碰撞。本轮在 `scripts/mech_pcb_assembly.py` 增加两两大件布尔求交：

| 件对 | 干涉 | 结论 |
|---|---|---|
| speaker Ø28 @ z_g=38 | **232.27 mm³** vs key_sat（B7-D3 真实 CAD 复算为 461.91mm³，含星星灯/按键帽） | **FAIL**（B7-D3 已修） |
| Pi / 排母 | 0（Pi 底面贴排母顶面） | PASS |
| 其余大件 | 0 | PASS |

**新阻塞项（机械轮）**：Ø28 喇叭（z_g=38，半径 14 → 顶到 z_g=52）与按键卫星板（26×16 @ z_g=52，z_g 44–60）在 Z 向重叠 8mm。B7 的“11 项全 PASS”只覆盖壳体干涉，不能推出“装配无碰撞”。可选修正：卫星板上移/侧移、喇叭下移或缩小、或改卫星板为柔性出线；需机械轮定，不在本轮擅自改壳。

> **B7-D3 已定（2026-12-02）**：喇叭 z=39、按键卫星板 26×14 @ z=17.5、星星灯 16×16 @ z=61.5；
> 真实 CAD 三处干涉归零，`mech/assembly_check` 26/26 PASS。新暴露 `pcb×mic 10.88mm³`，
> 见 `reports/19-phase5-b7d3-mech.md` §3；未改 PCB 布局。
>
> **B7-D4 已修（2026-12-02）**：U5/C_MIC/R_MIC_SD 翻背面，板下 Ø0.5mm NPTH 声孔 +
> 正面 Ø2.0mm 声管；`pcb×mic` 与 `mic_tube×壳` 均 0mm³。PCB 读回 61/61、0 偏差，
> 声孔 0.5mm 通过；DRC 234 NC + 2 条 U5 封装 slot-region 伪冲突（制造前库/GUI 例外）。
> 详见 `reports/20-phase5-b7d4-mic.md`。

---

## 6. 证据与操作单

- 布局计划：`mech/outputs/pcb-placement.json`（61 件坐标/旋转/面/碰撞报告）
- 写回回执：`eda/formal-candidate-b6/pcb-applied.json`
- 读回：`eda/formal-candidate-b6/pcb-readback.json`
- DRC：`eda/formal-candidate-b6/pcb-drc.json`
- 候选快照：`eda/formal-candidate-b6/project-snapshot.zip`（sha256 `8132461b…`，250203 bytes）
- 最小 GUI 单：`reports/16-phase5-b7-gui-min.md`（只剩 C_EN 一步）

## 7. 仍未证义务

1. 布线：234 No Connection 清零；5V 主轨 ≥2mm 等效铺铜、5V_LED ≥1.2mm、3V3 ≥0.8mm。
2. J5–J8/J10 右缘出边量与 J1 USB-C 对后壳开口对位——首板/GUI 目检。
3. U3/U5 与 M2.5 螺柱的 3mm 偏好间距（4.14/3.64mm）——机械冻结轮复核。
4. 喇叭/按键卫星板 232mm³ 干涉——机械轮修正。
5. Pi 真实 STEP 与排母配合（当前为盒体包络；Pi 孔位未取得官方坐标）。
6. ATTRMATCHCODE C_EN 仍需 GUI『从库更新器件』。

---

## 8. B7-D2 采纳阻塞修复（2026-12-02）

### 8.1 安装孔：8.661mil → 86.614mil

初版 `pcb-applied.json` 的 `mount_holes[].hole` 是 `["ROUND", 8.661]`，而 pad 是 177.2mil（4.5mm）。
8.661 = 2.2 / 0.254，是把 1mil=0.0254mm 误写成 0.254 的十进制错误；按此文件打样 M2.5 螺钉穿不过。

修复用官方 API（不是直接改文件）：

```js
await eda.pcb_PrimitivePad.modify("4391e91d3cd21c0d", {hole: ["ROUND", 86.614173]});
await eda.pcb_PrimitivePad.modify("3ec60d2679af9439", {hole: ["ROUND", 86.614173]});
await eda.pcb_Document.save();
```

读回：两个 NPTH 孔径 **86.614mil = 2.2mm**，pad 177.2mil = 4.5mm，位置 (905.5, 2480.3)/(1889.8, 2480.3)mil = (23,63)/(48,63)mm，非金属化不变。

### 8.2 写回脚本：`scripts/pcb_layout_apply.py`

支持 `--import / --outline / --holes / --place / --verify-only / --drc / --fresh`；单位强制 mil（`2.2mm=86.614mil`），
每次执行后从画布逐项 `get` 读回并写 `pcb-applied.json`。实测：

- `--verify-only`：61/61 位号、板框 58×66mm、2 孔 2.2mm、坐标偏差 0.0mil；
- `--holes --place`：重放 61 件布局，仍 61/61、偏差 **0.0mil**、无 rotation/layer 不匹配。

### 8.3 焊盘计数：298 不是 287 的电气差异

| 计数口径 | 数值 | 说明 |
|---|---|---|
| 物理网表逻辑焊盘 | **287** | 235 有网 + 52 NC |
| PCB `PAD_NET` 记录 | **298** | 每个焊盘图元一条 |
| 同脚同网重复图元 | **11** | U3 散热焊盘 41 ×9（全 GND）、U5 焊盘 3 ×4（全 GND） |
| 缺失 / 多余 / 网络差异 | **0 / 0 / 0** | 按 (ref, pad) 聚合后逐脚比对 |

`scripts/pcb_readback.py` 已改为位号/脚号级对账，并把 `multi_primitive_pads` 写入回执；
298 与 287 的差异是封装内多图元，不是重复赋网或导入多出焊盘。

### 8.4 DRC 返回结构

`pcb_Drc.check(true, false, true)` 返回的是分组树（顶层 1 个 `Connection Error`，
下面按网络分组，再下面才是焊盘），不是平铺列表；初版把顶层长度 1 当成 1 个错误。
D2 在脚本里递归展平并取 `explanation.errData`：

- **234 No Connection**：SMD 203 + TH 31；
- **间距 0**；
- `state=failed` 仅表示未布线，**不宣称 DRC PASS**。

### 8.5 ATTRMATCHCODE：只剩 C_EN，且是制造前 GUI 门禁

B6 点名 C_EN/U8/C_LOAD_SS；B7 已把 U8 换为 TPS22965、C_LOAD_SS 换为 C_CT，当前 ERC 只剩 **C_EN**。
根因是工程内 C_EN 的 `Device/Symbol/Footprint` UUID 仍指向旧库快照（工程 `3e36ea04…/5e5a89ee…/36855763…`
vs 云库 `a9d1be60…/4743290c…/14a08379…`）。本轮在 `/tmp` 工程副本上实测三条 API 路径：

| 尝试 | 结果 |
|---|---|
| `update({properties:{Name:"={Value}"}})` | 返回 ok，属性已变，但 `ATTRMATCHCODE` 保留 |
| `update({properties:{Device:...}})` | `PARAM_INVALID: 属性 Device 不允许通过 properties 修改` |
| `replace({libraryUuid, name})` | `INTERNAL_ERROR: 获取来源库器件失败: 数据未找到` |

所以这不是“忽略警告”，而是**明确的 GUI 门禁**：制造前在 GUI 对 C_EN 执行『从库更新器件』并重跑 ERC，
`ATTRMATCHCODE` 必须为 0。API 侧没有已验证的等价路径；不再重复失败的 replace/add 试探。

### 8.6 采纳结论

B7-D 的 PCB 主体（61 器件、57 网络、58×66 板框、0 碰撞、0 偏差）可用；上述 3 个阻塞修复后，
状态是 **PLACED_UNROUTED（已布局、未布线）**，不是可制造状态。仍 HOLD：不采购、不下单、不通电、不代签、不合并 main。

### 8.7 机械侧联动修正

Pi 改为 30(X)×65(Z) 后，`build_mech.py` 的“功能内核 ⊂ 体部内腔”检查在 **scheme_b** 抓到
`126.000mm³` 内腔外体积：scheme_b 体部顶在 z=78，而 Pi 顶到 z=79，正好 1mm 切片（30×4.2×1）。
这是 B7-D 改 Pi 方向后没有重跑 `build_mech.py` 的漏检，不是新电路问题。

修正（最小改动）：scheme_b `body_profile` 顶 78→80、`neck_ring.z` 78→80；两方案 `build_mech` 检查均 0 FAIL，
`mech_assembly` 回执重跑 **PASS**（25/26 → 26/26 的失败项消除）。同时把 `mech/params.py`、
`mech_params.json`、`architecture/*` 的 INMP441 文本同步为 **ICS-43434**。
scheme_b 是备选外观，不是 V1 出货外壳；此修改只保证备选方案与 65mm Pi 不冲突。
