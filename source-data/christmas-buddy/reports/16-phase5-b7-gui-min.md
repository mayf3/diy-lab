# Phase 5 B7-D：最小 GUI 操作单（只剩 1 步，约 1 分钟）

日期：2026-11-30（2026-12-02 B7-D2 复核）｜基线：B7 `235cf77` + 本轮 PCB 写回
制造授权 HOLD 不变：不采购、不下单、不通电、不代签、不合并 main。

> **B7-D2 注**：初版安装孔实际是 0.22mm，已在真实工程修为 **2.2mm** 并读回；
> 61 件布局与板框已用新脚本 `scripts/pcb_layout_apply.py` 重放，仍 0 偏差。
> 本单不变：你只需做 C_EN『从库更新器件』这一步。
>
> **B7-E 注（2026-12-02）**：电源线缆压降、全白工作点、K4/3V3 失效安全边界已修正，
> 但它们**不是 GUI 步骤**；不要在本单里改电路/布局。C_EN 仍是唯一人工门禁，
> 其余是固件帽、采购线材与首板实测门禁（见 `reports/21-phase5-b7e-independent-review.md`）。

## 先说结论

**“从原理图更新 PCB”已经由 Agent 完成，不需要你做。**
官方 `pcb_Document.importChanges(undefined, true)`（`force=true`）已把 61 器件导入候选工程，
板框 58×66mm、2×M2.5 安装孔、61 件初始布局均已写回并读回验证（0 偏差）。

你只剩 **1 个电路门禁**：把 C_EN 从云库刷新，清掉 ERC 的 `ATTRMATCHCODE`。

---

## 唯一要打开的工程

```
~/Documents/LCEDA-Pro/projects/CB-Formal-B6-20261129-083233
```

（以 `eda/formal-candidate-b6/receipt.json` 的 `candidate` 字段为准；旧候选 073149/082851 不用管。）

## 第 1 步 · ERC + C_EN 从库更新（约 1 分钟）

1. 菜单 `设计 → 检查 DRC/ERC`。
2. 预期 **0 error / 15 warning**：
   - `SHOWDANDLING ×12`、`CHECKFLOATPIN ×2`：单引脚保留网络/显式 NC，不用处理。
   - **`ATTRMATCHCODE ×1`：点名 `C_EN`**。这是云库元数据漂移（C49210445 的 Datasheet 属性 PDF→HTML），不是连通性问题。
3. 选中 `C_EN` → 右键 **`从库更新器件`**（或属性面板“更新/重置为库器件”）→ `Ctrl/Cmd+S` 保存。
4. 再跑一次 ERC，确认 `ATTRMATCHCODE` 归零。

> 这一步必须 GUI：B7-D2 又实测了三条 API 路径——`update({properties:{Name}})` 返回 ok 但警告保留；`update` 改 `Device` 被 `PARAM_INVALID` 拒绝；`replace({libraryUuid,name})` 返回 `INTERNAL_ERROR: 数据未找到`。API 侧没有把实例升级到云库当前版本的已验证路径；不再重复失败的 replace/add 试探。

## 第 2 步 · 可选目检（约 1 分钟，不是门禁）

打开 `PCB1`，确认：

- 板框 **58×66mm**，顶边 2 个 M2.5 孔（局部 23,63 / 48,63）；
- 器件 **61 个**，无空封装；
- 右缘 J5/J6/J7/J8/J10 出线方向朝外；J1 USB-C 在背面底边；
- DRC 底部窗口：**234 个 No Connection（未布线）**、**0 个间距**——这是首板正常状态，不是布局失败。

**不要**再点“从原理图更新 PCB”：本轮已用 `importChanges(force=true)` 全量导入并完成布局；
除非原理图再改，否则重复导入没有收益。

## 第 3 步 · 回一句话

回“C_EN 更新完了，ATTRMATCHCODE=0”即可。Agent 会：

- 重跑 ERC/DRC 并把 `ATTRMATCHCODE` 状态写入 `eda/formal-candidate-b6/verify-state.json`；
- 更新 `pcb-drc.json` 与 17 号报告；
- 继续保持制造 HOLD，直到布线 + 首板实测义务完成。

---

## Agent 已完成、不需要你做的

| 事项 | 证据 |
|---|---|
| 从原理图更新 PCB（61 器件/57 网络） | `pcb-applied.json`、`pcb-readback.json` |
| 58×66 板框 + 2×NPTH Ø2.2 安装孔 | `pcb-applied.json` |
| 61 件初始布局（0 碰撞/0 硬 keepout/0 偏差） | `mech/outputs/pcb-placement.json` |
| 真实 DRC（234 未布线 / 2 条封装 slot 伪冲突） | `pcb-drc.json` |
| 布局契约 v3.1（61 位号全覆盖、Pi 方向更正、ESP32/排母重叠消除、mic 背面） | `mech/pcb-layout-prep.json` |
| 机械件-件碰撞补检（B7-D3 真实 CAD 复算 461.91mm³，已修正为 0；B7-D4 `pcb×mic` 已归零） | `mech/outputs/pcb-assembly/assembly.json`、`reports/20-phase5-b7d4-mic.md` |

## 仍 HOLD 的制造阻塞

1. 布线未开始（234 No Connection）。
2. ATTRMATCHCODE C_EN 归零（本单第 1 步）。
3. 麦克风 **B7-D4 已修几何**：U5 背面 + 板下 Ø0.5mm 声孔 + Ø2.0mm 声管，`pcb×mic` 0mm³；**未证** 声学密封/漏气率（首板实测）。DRC 2 条 U5 封装 slot-region 伪冲突：制造前在封装库删除/放大该 slot region，或在 GUI DRC 加例外——不是本单第 1 步，但下单前必须清零。
4. 首板实测：3A 最低线压降、浪涌/tR、QOD 放电、conn_trace 毫欧、C_OUT DC-bias。
5. 固件：IO17 放行协议、Pi 心跳超时→静音、ESP32 任务看门狗、亮度/音量帽。
6. USB-C 3A 适配器 + 3A 线材（CC 透明头实测）。
