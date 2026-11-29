# 最小 EDA 连接实验（B 段）：真实库器件 + 导线 + 网络符号

工程：`~/Documents/LCEDA-Pro/projects/CB-Connectivity-Probe/CB-Connectivity-Probe.eprj3`
（由 MakerLab-EDA-Check 模板复制并改名；独立于 ChristmasBuddy-V1，不进入产品制造）

## 1. 实验步骤（真实执行）

1. 云库检索 `0402 10k 1%` → 选中真实库器件 **0402 ±1% 10K（C2889342，封装 R0402）**；
2. `sch_SourcePrimitiveComponent.add` 放置 R1（x=0,y=0）、R2（x=400,y=0）——
   **真实库符号**（含 Symbol/Footprint 关联），不是自绘占位；
3. 读取真实引脚连接点：R1.1=(-20,0)、R1.2=(20,0)、R2.1=(380,0)、R2.2=(420,0)；
4. `sch_SourcePrimitiveWire.add` 画页面级导线 `[[20,0],[380,0]]`（R1.2↔R2.1）；
5. 从 R1.1 与 R2.2 各引一段短线，`sch_SourcePrimitiveComponent.addNetFlag` 在**导线末端**
   放 `Ground:GND` 与 `Power:3V3_MCU`；
6. 关闭会话 → 重新打开 → 激活 P1 → `sch_ManufactureData.getNetlistFile()` + `.text()` 导出。

## 2. 结果（关闭/重开后仍成立）

| 引脚 | 网络 | 机制 |
|---|---|---|
| R1.1 | `GND` | 导线端点 + Ground 网络符号 |
| R1.2 | `$1N1` | 与 R2.1 直连的自动网 |
| R2.1 | `$1N1` | 同上 |
| R2.2 | `3V3_MCU` | 导线端点 + Power 网络符号 |

- 导出文件：`eda/probe/probe-Netlist_Schematic1_2026-11-29.enet`（真实 `.enet`，含
  `components[*].pinInfoMap[*].net`）；
- 结果 JSON：`eda/probe/connectivity-result.json`（含导出 SHA256、页面结构、机制说明）；
- 页面结构：该 `.esch2` 共 11 个嵌套文档（2 个真实符号 + 封装/器件文档 + 页面），
  页面级 3 根导线（LINE 端点见结果 JSON），其余图形在符号文档内部。

## 3. 机制结论（可直接用于正式工程）

1. **引脚↔导线**：页面级导线端点落在两个真实引脚连接点时，编辑器把它们并入同一自动网
   （`$1Nx`）；导线数量不是判据，端点与引脚的连接关系才是。
2. **网络符号**：`addNetFlag` 必须锚定在**导线端点**。直接锚在引脚连接点上是无效的
   （本实验先这样放，导出 net 为空，加了短线后才命名成功）。
3. **真实导出**：`sch_Netlist.getNetlist` 读的是未编译的网表文档，恒为空；
   `sch_ManufactureData.getNetlistFile()` 才是编辑器真实导出（`.enet`），
   其 `pinInfoMap[*].net` 是逐引脚网络。
4. **持久性**：源级写入直接落盘；关闭会话重开后，导出结果与写入一致。

## 4. 正式工程（ChristmasBuddy-V1）对照

`scripts/check_eda_netlist.py` 用同一真实导出通道与 `eda/netlist.json` 逐引脚比较：

```
[PASS] 真实导出 Netlist_Schematic1_2026-11-29.enet (91328B, sha256=4d1a8a58…)
       38 器件 / 150/150 引脚有网
[PASS] pin 级比较: EDA 150 vs 模型 150，差异 0 引脚 / 0 网
```

上一轮“0 net”结论作废：那是 `sch_Netlist` 的错误用法；正式工程的自绘符号内部已带
网络名导线，所以引脚网络完整。**正式工程仍需人工 GUI 执行 ERC**（SourceDrc 未实现），
故 T-ELEC-2 保持 `gated`，不以网表一致冒充 ERC 完成。

## 5. manual-vs-auto 边界（诚实说明）

- 本实验工程由自动化接口创建（模板复制 + add/wire/addNetFlag），未让用户在 GUI 手画对照工程。
- 因此“人工工程 vs 自动化工程 pin 级完全一致”的严格双工程对照**尚未执行**。
- 已有替代证据：正式工程（此前会话产出、编辑器导出）与模型 0 差异；探测工程自动化写入
  经两次重开导出结果一致。
- 如需要严格对照：用户按 `CB-Connectivity-Probe` 的 4 个引脚/1 根导线/2 个网络符号在 GUI
  重画一份 `CB-Connectivity-Probe-Manual`，Agent 用 `check_eda_probe.py --project` 比较两份
  导出；步骤已写入工作台首页“需要你执行”。
