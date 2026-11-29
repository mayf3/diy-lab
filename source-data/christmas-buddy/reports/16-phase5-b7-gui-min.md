# Phase 5 B7：最小 GUI 操作单（约 5 分钟，4 步）

日期：2026-11-29｜这是本轮**唯一**需要人做的事；其余全部由 Agent 完成。

## 你要打开的工程（只有一个）

```
~/Documents/LCEDA-Pro/projects/CB-Formal-B6-20261129-083233
```

（以 `eda/formal-candidate-b6/receipt.json` 的 `candidate` 字段为准。旧候选 073149/082851 不用管——电路 B7 修订后已重建。）

---

## 第 1 步 · ERC（约 1 分钟）

菜单 `设计 → 检查 DRC/ERC`。预期 **0 error / 15 warning**：

- SHOWDANDLING ×12、CHECKFLOATPIN ×2 组：与 B6 相同的单引脚保留网络/显式 NC，不用处理。
- **ATTRMATCHCODE ×1：点名 C_EN**。这不是连通性问题，是云库元数据漂移
  （C49210445 的 Datasheet 属性在云库里从 PDF 变成了 HTML；工程里存的还是旧身份）。
  **解决：选中 C_EN → 右键 `从库更新器件`（或属性面板里的“更新/重置为库器件”）→ 保存。**
  再跑一次 ERC，确认 ATTRMATCHCODE 归零。Agent 试过纯 API 重放，仍绑定旧库快照——
  这一步必须 GUI，是“出制造回执前 ATTRMATCHCODE=0”的门禁，不能跳过。

## 第 2 步 · 从原理图更新 PCB（约 2 分钟）

菜单 `设计 → 更新/转换 PCB`：

- 确认出现 **61 个器件**（B7 修订后是 61，不是 62）；
- 无“空封装/未匹配”器件；
- 新器件里能看到 **U8=TPS22965DSGR（UDFN-8）**、**F2=SL1206200（1206）**；
- 点确定并**保存**。

不要用脚本/`importChanges`——B5 已实测无 GUI 返回 false。

## 第 3 步 · 保存并关闭

完事。保存一次即可（`Ctrl/Cmd+S`），然后可以关掉工程。

## 第 4 步 · 通知 Agent（一句话）

回一句“PCB 更新完了”。Agent 会自动：

- `scripts/pcb_readback.py` 解析 `.epcb2` 读回器件/网络并与物理网表比对；
- 尝试**有界自动布局**：把布局坐标写入工程文件并重开验证（一次尝试，失败即回退）；
- 失败则回退到“按区块摆放”：你只需要按 `mech/outputs/pcb-floorplan.svg` 把 12 个区块
  的器件拖到对应区域（每块一次框选+拖动，不是 61 个逐个摆）。

---

## Agent 已完成、不需要你做的

| 事项 | 证据 |
|---|---|
| 电源预算 v2 + 压降链 + 浪涌（TPS22965 官方斜率） | `power/budget.json` v2、报告 15 |
| 静音失效安全合同（含 B6 错误结论修正） | 报告 15 §3 |
| F2→SL1206200、U8→TPS22965、R_G 默认静音、S3 方案桥 | `netlist.py` v0.5（61 器件/202 引脚，两次生成同哈希） |
| 选型/BOM/焊盘/物理网表全链再生 | selection 61 ready+dnp、pad-map 61/61、physical 0 错误 |
| 正式候选重建 + 逐焊盘比对 | `formal-candidate-b6/verify-state.json`（0 差异） |
| 机械安装契约统一（槽+2 柱，四角螺丝作废） | `mech_params.pcb.mount_holes`、layout-prep v2 |
| 参数化布局规划图 | `mech/outputs/pcb-floorplan.svg/.md` |
| PCB+包络 vs 真实壳 STEP 的 3D 装配校验 | `mech/outputs/pcb-assembly/`（11 项全 PASS + iso/剖视 SVG） |

## 制造阻塞清单（本轮后仍 HOLD）

1. 制造授权 HOLD（不采购/不下单/不通电/不代签/不合并 main）。
2. ATTRMATCHCODE 归零（第 1 步 GUI 刷新）。
3. PCB 实际摆放 + 板框（第 2 步后 Agent 自动布局 → 失败则区块摆放）。
4. 首板实测义务：3A 最低线压降、浪涌/tR 示波器、QOD 放电、conn_trace 毫欧、C_OUT DC-bias。
5. 固件义务：IO17 放行协议、Pi 心跳超时→静音、ESP32 任务看门狗、亮度/音量帽（M2 验收）。
6. C1/C2/C3 打印测量（表已备好，待实物）；壳体螺丝柱建模（T-MEC UNKNOWN → 本轮已给孔位契约）。
7. USB-C 3A 适配器 + 3A 线材（CC 透明头实测）。
