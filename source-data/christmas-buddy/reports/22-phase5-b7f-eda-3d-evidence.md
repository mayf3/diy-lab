# Phase 5 B7-F：真实 EDA 画布与真实 PCB STEP 的联合复核

日期：2026-12-02｜基线：`0fdd0ad`（B7-E 复核之后）｜候选：`CB-Formal-B6-20261129-083233`
制造授权：**HOLD 不变**（不采购、不下单、不通电、不代签、不合并 main）

本轮只做两件此前没有真实证据的事：

1. 从嘉立创 EDA 画布导出**实际布局截图**（不是 `pcb-floorplan.svg` 的参数化规划图）；
2. 从同一候选导出**真实 PCB 3D STEP**，与 `scheme_a` / `scheme_b` 壳体做布尔求交，并导出联合装配预览。

结论先说：**真实 STEP 抓到一个简化包络没覆盖的模型级接触——scheme_a 内壁与 ESP32 天线端
0.146mm³；scheme_b 为 0。** 这不推翻 B7 的 61 件布局，但把“26/26 PASS”的适用范围说清楚了：
它验证的是简化包络，不是真实器件的全部悬出。布线/冻结前必须先处理这个接触。

---

## 1. 真实 EDA 画布截图

| 项 | 值 |
|---|---|
| 候选工程 | `/Users/yanfenma/Documents/LCEDA-Pro/projects/CB-Formal-B6-20261129-083233` |
| 会话 | `3e995b90-463f-4f40-a5c9-f4dad9952f93`（headless，只读导出） |
| PCB 文档 | `PCB1` / `2397a69efa01f6e9` |
| 原始图 | `eda/formal-candidate-b6/render/pcb-top-full.png`，1474×804，sha256 `55c29aac…` |
| 板框裁切 | `eda/formal-candidate-b6/render/pcb-top.png`，850×804，sha256 `96af97ad…` |
| 方法 | `getCurrentRenderedAreaImage` → `sys_FileSystem.saveFileToFileSystem`；裁切用 `sips` |
| 板状态 | 61 器件 / 57 网络 / **234 No Connection** / 2 条 U5 slot 伪冲突 / `PLACED_UNROUTED` |

图中可直接看到：58×66mm 板框、顶边 2×Ø2.2mm 安装孔、右缘 J5–J8/J10、左下 J1 USB-C、
U3 ESP32 模块及其天线端，以及大量蓝色飞线。**蓝线是未布线 ratsnest，不是走线**；
DRC 报出的 No Connection 总数是 **234**（未在图上逐条目数）；这是编辑器画布截图，
不是 Gerber/贴片图，也不是 DRC PASS。

> 旧 `mech/outputs/pcb-floorplan.svg` 仍在，但它图内已注明“非 EDA 导出”。
> 本轮没有把规划图冒充实际截图；两者并存，用途不同。

![真实 EDA 画布裁切（850×804，蓝线为未布线 ratsnest）](../eda/formal-candidate-b6/render/pcb-top.png)

## 2. 真实 PCB 3D STEP

同一会话调用 `pcb_ManufactureData.get3DFile(..., "step", ["Component Model"], "Outfit", true)`：

| 项 | 值 |
|---|---|
| 文件 | `/tmp/cb_formal_b6_pcb.step`（**不入 Git**，32,075,337 bytes） |
| sha256 | `19526b21…`（本次导出；STEP 导出不保证逐字节可复现） |
| 实体 | 269 个 solids；体积 >0.05mm³ 的 108 个参与检查 |
| 板体 | 变换后 58.0×1.6×66.0mm，z 10.0–76.0 |
| 器件前向最高 | **y=+11.64mm**（U1 排母 3D 模型） |
| 器件背向最深 | **y=−7.70mm**（J1 USB-C） |
| X 向悬出 | −35.20 … +33.00mm（板边 ±29） |
| Z 向范围 | 10.90 … 74.60mm（板 10–76，无上下悬出） |

坐标映射与 `pcb-placement.json` / `mech_params.json` 对齐：

```
x_mech = x_eda − 58/2
y_mech = z_eda − 1.6/2      # EDA 顶面 z>0 → 机器人正面 y>0
z_mech = y_eda + 10
```

该映射线性部分行列式为 −1（EDA 的 Y 轴与机械 Z 轴交换），用 OCCT `gp_Trsf.SetMirror`
实现，不是普通旋转。用 U3（EDA 10.2,48.6 → 机械 −18.8,58.6）、J1（12,3.75 → −17,13.75）、
U5（53,60 → 24,70）三点核对，和 `mech_params` 的 ESP32/Pi/麦位置一致。

## 3. 新发现：scheme_a 内壁 × ESP32 天线端 0.146mm³

| 方案 | 干涉体积 | 位置（机械坐标） | 判定 |
|---|---|---|---|
| `scheme_a` | **0.146mm³** | x −35.20…−34.93，y 0.81…1.61，z 66.07…67.60 | **CONTACT_REVIEW** |
| `scheme_b` | **0.0mm³** | — | PASS |

原因：U3 的 ESP32-S3-WROOM-1 3D 实体在 X 向到 **−35.20mm**（比板左缘 −29 多 6.2mm），
而 `scheme_a` 在 z=66.1/67.6 的内半径是 **35.23/34.97mm**；天线端的薄 PCB 舌片
（y 0.8–1.6，即板面以上 0.8mm）在最上角切入内壁约 **0.23mm**。`scheme_b` 内半径
大 0.7mm 左右，因此 0。

这为什么没被 B7 的 26/26 抓到：`build_common_core()` 里的 ESP32 是 **18(X)×25.5(Z) 的盒**
（机械 x −29…−11，z 46…71.5），但实际 U3 的 `rot=90`，真实模块是 **25.5(X)×18(Z)**，
真实体中心约 x=−22.45、z=58.6。也就是说，简化盒不仅少了 6.2mm 天线悬出，**方向和中心
也对不上**：26/26 只证明了这个错向盒在壳内，不能推出真实模块在壳内。

> **模型修正义务**：`mech_params.esp32` 的 `w/d` 与 `x` 需要按 rot=90 的真实包络重定
> （约 25.5×18，中心 x≈−22.45），再重跑 `build_mech.py` / `mech_pcb_assembly.py`。
> 这是模型修正，不是 PCB/壳改动；用该修正盒复算会报约 **0.95mm³** 接触（盒是实心包络，
> 真实 STEP 的薄天线舌片是 0.146mm³），两者都足以让检查拒绝 PASS。
> 本轮没有改 `build_mech.py` 或 `mech_params.json`，避免把“发现”混进“修复”。

### 3.1 最小修正量

只平移 U3 实体（不动其它件）再与 `scheme_a` 求交：

| U3 向右平移 | 干涉 |
|---|---|
| 0.0mm | 0.146mm³ |
| 0.5mm | 0.0mm³ |
| 1.0mm | 0.0mm³ |
| 1.5mm | 0.0mm³ |
| 2.0mm | 0.0mm³ |

0.5mm 就能“算出来不碰”，但只剩约 0.27mm 名义间隙，不够 FDM 公差。**建议 +1.0mm**
（最紧点约 0.77mm 名义间隙），或 `scheme_a` 在 z 65.5–68.0、x≈−35.5…−33.5 做 ≥0.5mm
局部让位。两者都未在本轮实施：前者改 PCB 布局（要重跑 readback/DRC/布线），后者改壳
（要重跑 `build_mech`/装配检查）。**先定方案，再布线；不要先布 234 条线再返工 U3。**

## 4. 联合装配预览（真实 STEP，非示意图）

- `mech/outputs/pcb-assembly/real-pcb-scheme_a-iso.svg`
- `mech/outputs/pcb-assembly/real-pcb-scheme_a-iso.png`

做法：`scheme_a` 的 `body_rear + base` + 真实 PCB STEP（只保留板体与体积 ≥50mm³ 的 10 个器件，
避免焊盘细线糊成一片），前壳移除，`showHidden=False` 等轴测线框。图里能看到真实板体、
U1 40P 排母、U3 模块、J1 USB-C、右缘连接器与壳体内壁的相对位置。

**这是 CAD 几何预览，不是实物照片，也不是“装配验收通过”。** 它恰好把 0.146mm³ 的接触
暴露出来；没有这张图，简化包络仍会显示 26/26 PASS。

![真实 PCB STEP + scheme_a 后壳（前壳移除，线框）](../mech/outputs/pcb-assembly/real-pcb-scheme_a-iso.png)

## 5. 模型/BOM 一致性：两个必须核对的差异

真实 STEP 还暴露了两处“3D 模型 vs 机械假设”差异，本轮只登记，不据此改布局：

1. **U1 排母**：STEP 实体 y −4.2…+11.64（总高 15.84mm；从板面 +0.8 起前伸 10.84mm），
   而机械模型假设的是 **背向 8.5mm** 排母（y −9.3…−0.8，Pi 在背面）。这可能是 3D 模型用了
   公头/通用 40P 模型，或排母朝向与装配方向不一致。下单前必须核对 **C5124634 的实际 3D
   模型与插件方向**；若模型正确，当前排母层面/方向需要修正；若模型不对，联合预览的排母
   区域不能当装配证据。
2. **J1 USB-C**：STEP 实体从板背面 −0.8 起向后 3.25mm（y −4.05…0.05），机械包络取
   7.35mm（y −8.15…−0.8）。包络更保守，所以没有碰撞；但后壳 USB 开口的对位仍应按真实
   模型复核，不能只用包络。

这两条不影响第 3 节的 ESP32 结论（U3 的 25.5×18×3.1 与 WROOM-1 规格一致），但决定了
“真实 STEP 能否直接当最终装配证据”。在核对前，本报告只把它当作**发现问题的模型级检查**。

## 6. 当前制造阻塞（更新后）

1. **修正 ESP32 简化包络**：`mech_params.esp32` 按 rot=90 改为约 25.5(X)×18(Z)、中心
   x≈−22.45；重跑 `build_mech.py` / `mech_pcb_assembly.py`。这是模型 bug，不是 PCB/壳改动。
2. **ESP32 天线端 × scheme_a 内壁 0.146mm³**：在修正包络后，选 U3 +1.0mm 或壳局部让位；未实施。
3. 234 No Connection 未布线；5V 主轨 ≥2mm 等效铺铜、5V_LED ≥1.2mm、3V3 ≥0.8mm。
4. C_EN `ATTRMATCHCODE` 唯一 GUI 门禁（`reports/16`）。
5. U1 排母 3D 模型/朝向与 C5124634 的核对；J1 USB 开口按真实模型复核。
6. 电源：固件帽 60%/1W/扩展关 + WiFi TX 串行化；T11 Pi 输入阈值实测；线缆压降/浪涌/
   热实测（`reports/21`）。
7. U5 slot-region 2 条 DRC 伪冲突（库/GUI 例外）；声学密封/漏气率实测。
8. C1–C3 试打印与测量；K4 硬件静音/3V3 监督器仍是 B8 决策，未动电路。

制造状态仍是 **PLACED_UNROUTED**，不是可制造状态；不采购、不下单、不通电、不代签、不合并 main。

## 7. 本轮改了哪些文件

- `scripts/pcb_eda_render.py`：EDA 画布/STEP 只读导出 + 裁切 + 回执；
- `scripts/pcb_step_shell_check.py`：真实 STEP 坐标变换、壳体/件-件干涉、U3 平移敏感性、
  联合预览；
- `eda/formal-candidate-b6/render/pcb-top-full.png`、`pcb-top.png`、`pcb-eda-render.json`；
- `mech/outputs/pcb-assembly/real-pcb-scheme_a-iso.svg`、`.png`、`real-step-check.json`；
- 本报告；`reports/17`、`reports/21` 各加一条指向本报告的复核注。

没有改：网表、电源模型、PCB 布局、板框、壳体 CAD、BOM、固件、工作台/M5 清单。
没有跑：真实 ERC/DRC 修复、上电、示波器/毫欧计/热像/声学/卡尺测量。

## 8. 复现命令

```bash
# 1) 候选工程需已有 headless 会话（不自动开第二个编辑器）
lceda-pro session list
python3 scripts/pcb_eda_render.py --session <sessionId>
#   → render/pcb-top-full.png、render/pcb-top.png、render/pcb-eda-render.json
#   → /tmp/cb_formal_b6_pcb.step（32MB，不入 Git）

# 2) 真实 STEP × 壳体
python3.14 scripts/pcb_step_shell_check.py --step /tmp/cb_formal_b6_pcb.step
#   → mech/outputs/pcb-assembly/real-step-check.json
#   → real-pcb-scheme_a-iso.svg/.png
```

## 9. 明确没有做的事

- 没有把画布截图写成“DRC PASS”或“可制造”；
- 没有把 234 条飞线说成走线；
- 没有因为 0.146mm³ 就擅自移动 U3 或改壳；
- 没有把联合预览写成实物装配验收；
- 没有用真实 STEP 的 U1/J1 模型差异去改 BOM 或布局；
- 没有采购、下单、通电、代签、合并 main。
