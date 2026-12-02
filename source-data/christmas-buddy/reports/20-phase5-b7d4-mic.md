# Phase 5 B7-D4：ICS-43434 背面安装、板下声孔与声管

日期：2026-12-02｜基线：B7-D3 `4191838`｜制造授权：**HOLD 不变**（不采购、不下单、不通电、不代签、不合并 main）

B7-D3 留下的唯一几何阻塞是 `pcb×mic = 10.88mm³`：ICS-43434 是**底部拾音孔**，
却把 U5 放在 PCB 正面，端口被板子挡住。本轮把它改成**背面安装 + 板下 Ø0.5mm NPTH 声孔 +
正面 Ø2.0mm 声管**，并用真实 EDA 工程和 CadQuery 布尔求交复核。结论先说：
**几何冲突已消除，声学密封/漏气率仍未实测；DRC 新增 2 条封装 slot-region 伪冲突，已定位，不冒充 PASS。**

---

## 1. 数据手册硬事实

来源：TDK InvenSense **DS-000069 Rev 1.2**（LCSC C5656610 数据手册 PDF，2026-12-02 下载）：
`https://datasheet.lcsc.com/datasheet/pdf/71ad5077f354aad3d252d8bdaf2401d5.pdf?productCode=C5656610`

| 项 | 值 | 出处 |
|---|---|---|
| 封装 | 3.50 × 2.65 × 0.98mm，6-terminal LGA_CAV | Figure 15 |
| 拾音孔 | **Bottom port**，Ø0.375mm | Figure 15；TDK 产品页 Port Location=Bottom |
| 密封环 | Ø1.025 / Ø1.625mm | Figure 15 |
| 板下声孔 | **最小 Ø0.5mm**，且大于封装端口 | §“Recommendations for Mounting…” |
| 端口位置 | 短轴居中（1.325 = 2.65/2）；长轴距底边 1.040mm，半长 1.75 → **偏离封装中心 0.710mm** | Figure 15 |
| 状态 | TDK 产品页标记 **EOL**；LCSC 现货只够原型 | 产品页，2026-12-02 查看 |

> 注意：真实嘉立创封装把端口画成 GND 环四段，读回端口中心偏离封装原点 **+0.781mm**，
> 与数据手册 0.710mm 差 **0.071mm**。本轮按**真实封装读回值**落板孔，避免“按图纸算、按封装打”错位。

---

## 2. 真实封装读回：端口中心与翻面方向

U5 在候选工程中的原始位置：`(2086.61, 2362.2) mil = (53.0, 60.0) mm`，rot 0，front。
GND 环四段（e18–e21）的外弧中心读回：

```
(2085.6,2366.09) … (2149.13,2358.31)  → 环心 (2117.365, 2362.2) mil
```

端口中心 = 环心；相对 U5 原点 **+30.755mil = +0.781mm（+X）**。

把 U5 改到 `layer=2` 后再次读回：EDA 该封装翻面镜像的是 **Y 轴**，X 不变；
端口绝对坐标仍是 `(2117.4, 2362.2) mil = (53.781, 60.0) mm`。
因此：

- **U5 原点保持 `(53.0, 60.0)`**，不需要为了镜像再平移；
- 板下声孔打在同一点 `(53.781, 60.0)`；
- C_MIC / R_MIC_SD 一并放背面，正面只留声管法兰（Ø6）。

---

## 3. PCB 写回与读回

### 3.1 写回

`scripts/pcb_layout_plan.py` 把 mic 区改为 `side=back`；`scripts/pcb_layout_apply.py`：

- U5：`(53.0,60.0)`、rot 0、**layer 2（bottom）**；
- C_MIC：`(50.8,57.4)`、layer 2；R_MIC_SD：`(55.5,58.0)`、layer 2；
- 板下声孔：`pcb_PrimitivePad.create`，层 12、非金属化、**hole 19.685mil=0.5mm**、
  pad 31.5mil=0.8mm，位置 `(2117.362,2362.205)mil`；
- 61 件布局重放，逐器件坐标偏差 **0.0mil**。

### 3.2 文件级读回

`python3 scripts/pcb_readback.py` → `eda/formal-candidate-b6/pcb-readback.json`：

| 项 | 结果 |
|---|---|
| 器件 | 61/61，位移偏差 **0.0mil** |
| 焊盘 | 287 逻辑焊盘 = 235 wired + 52 NC；PCB 298 条 PAD_NET；**0 缺失/0 多余/0 网络差异** |
| 板框 | 58.00 × 66.00mm |
| 安装孔 | 2 × NPTH Ø2.2mm / pad Ø4.5mm |
| 声孔 | **1 × NPTH Ø0.5mm / pad Ø0.8mm，位置 (53.781,60.0)** |
| 状态 | **PASS** |

### 3.3 真实 DRC

`pcb_Drc.check(true,false,true)` → `pcb-drc.json`：

- **234 No Connection**（未布线；SMD 199 + TH 35）；
- **2 条 `copperThickness1oz` Safe Spacing**：`Slot Region to TH Pad` + `Hole to Slot Region`，
  对象是 U5 封装自带的 **package port slot region**（`5d84feeb889a6b2ae27`）与 0.5mm 板孔。
- 根因：数据手册要求**板孔大于封装端口**（0.375mm），重叠是设计意图；slot region 是封装端口
  的几何表示，不是板铜。EDA 把它按铜特征查 6mil，DRC 无法区分。
- **处理**：不缩小板孔；`pcb-drc.json` 的 `known_false_positives` 已登记两条，制造前需在
  封装库删除/放大该 slot region，或在 GUI DRC 中对该对象加例外。**没有宣称 DRC PASS。**

---

## 4. 机械模型：背面麦克风 + 声管

`mech/params.py` 的 mic 参数改为：

| 参数 | 值 | 说明 |
|---|---|---|
| 前壳声孔 | Ø2.2 @ `x_g=24.781, z_g=70` | 与板孔/端口同轴 |
| 板下声孔 | Ø0.5 | DS-000069 最小值 |
| 端口偏置 | 0.781mm（封装 +X） | 真实封装读回 |
| 封装 | 3.5 × 0.98 × 2.65 | 背面，y=−1.78…−0.8 |
| 声管 | ID Ø2.0 / OD Ø3.0 / 法兰 Ø6×1 | PCB 正面到壳内壁 |
| 声管裁切 | 与各方案 `cavity` 求交 | 端面随壳内壁曲面 |

真实 CadQuery 结果：

| 检查 | 结果 |
|---|---|
| `build_mech.py` 两方案 | **26/26 PASS** |
| `pcb × mic` | **0mm³**（原 10.88） |
| `mic_tube` vs 壳体 | **0mm³** |
| 件-件 120 对 | **全部 <0.01mm³** |
| 声管包络（含法兰） | scheme_a y=0.8–25.574（24.774mm）；scheme_b y=0.8–26.757（25.957mm） |
| 声学路径中心线 | scheme_a ≈23.28mm；scheme_b ≈24.55mm |

> scheme_b 内壁比 scheme_a 远约 1.3mm；同一根按 scheme_a 裁切的管在 scheme_b 会短 1.3mm，
> 由软垫圈压缩补偿。**这是未证义务，不是已通过。**

---

## 5. 仍未证 / 仍 HOLD

1. **声学密封与漏气率**：声管前端与壳内壁、PCB 法兰与板面的密封未实测；不能据此判定频响/灵敏度。
2. **scheme_b 声管长度**：需 +1.3mm 或软垫圈压缩；首板装配时确认。
3. **端口偏置差 0.071mm**：按真实封装 0.781mm 使用；若换封装/库版本需重读。
4. **DRC slot-region 伪冲突**：制造前必须在封装库/GUI 例外；不把 2 条当已清。
5. **234 No Connection**：布线未开始，出制造回执前必须清零。
6. **C_EN ATTRMATCHCODE**：仍需 GUI『从库更新器件』一次。
7. **首板实测**：3A 最低线压降、浪涌/tR、QOD 放电、conn_trace 毫欧、C_OUT DC-bias。
8. **采购**：ICS-43434 EOL；长期复刻需替代料/最后订购。
9. 制造授权 HOLD 不变：不采购、不下单、不通电、不代签、不合并 main。

---

## 6. 证据入口

- 布局契约：`mech/pcb-layout-prep.json`（schema 3.1，mic side=back）
- 布局计划：`mech/outputs/pcb-placement.json`（61 件 + `mic_port`）
- 写回/读回：`eda/formal-candidate-b6/pcb-applied.json`、`pcb-readback.json`
- DRC：`eda/formal-candidate-b6/pcb-drc.json`（含 `known_false_positives`）
- 机械：`mech/mech_params.json`、`mech/assembly_check.json`、
  `mech/outputs/pcb-assembly/assembly.json`、`front-section.svg`、`iso.svg`
- 本报告：`reports/20-phase5-b7d4-mic.md`
