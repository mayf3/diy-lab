# 原理图连接机制与 PCB 板框写入研究（工作台 V2 · B3/B4 轮）

日期：2026-11-29 ｜ 会话：workbench-v2 集成工作树 ｜ 全部结论附可复核证据。

## 1. 为什么「38 器件 / 150 导线」导出网表是 0 net

解析磁盘文件 `P1.esch2`（508KB→530KB）的文档结构：

| 事实 | 证据 |
|---|---|
| 文件含 **81 个嵌套文档**（38 个自绘符号 SYMBOL doc + 图页 SCH_PAGE + 其它） | DOCHEAD 计数 81 |
| 150 根 WIRE、150 个 PIN、150 根 LINE 全部在**符号文档内部**（矩形→引脚的示意线） | 逐文档归类统计 |
| 页面级（SCH_PAGE）在 2026-11-29 16:00 前没有任何器件间连接 | 页 doc 记录遍历 |
| `sch_Netlist.getNetlist` 导出 `nets = {}` | eda-project.json → schematic.nets=0 |

**结论**：PR #44 的“150 网络导线”是符号内部示意线，不是器件间电气连接；0 net 是真实状态。

## 2. 页面级真实连接机制（已验证可写入）

`eda.sch_SourcePrimitiveComponent.addNetFlag`（源级 API）在页面级放置网络符号：

```
addNetFlag({projectId, schematicName: "Schematic1", pageName: "P1",
            type: "Ground"|"Power", net: "GND"|"3V3_MCU", x, y, rotation})
→ ok:true（两次）
```

按模型网表放置（`proof/../../../eda/netlist.json`）：
- `GND` @ J1.GND 引脚端点 (670,-1680) ✓
- `3V3_MCU` @ J9.1 引脚端点 (670,-2935) ✓

落盘验证：P1.esch2 SCH_PAGE 文档新增 COMPONENT 记录 ticket 5345/5348，
坐标与 NET 名逐字匹配；`sch_PrimitiveComponent.getAll` 器件数 38→40（两个网络符号可见）。

## 3. 阻断：本版本（4.1.105）无法通过 API 产出机器可读网表

| API | 结果 |
|---|---|
| `sch_Netlist.getNetlist` | 一直 `{nets:{}}`（放置前后、closeDocument→openDocument 之后均如此） |
| `sch_SourceNetlist.getNetlistInRegion` | 抛 `UNSUPPORTED 尚未实现` |
| `sch_SourceNet.getConnections` | 抛 `UNSUPPORTED 尚未实现` |
| `sch_SourceDrc.check` | 抛 `UNSUPPORTED 尚未实现` |

即：**源级“写”可用，源级“分析/网表编译”全部未实现**；网表文档由 GUI 的
“更新网表/ERC/转 PCB”动作构建。验收所需的“真实编辑器导出网表”当前只能由
人在 GUI 执行该动作后取得——不得用 `setNetlist` 把模型 JSON 写进去冒充导出。

## 4. 阻断：PCB `pcb_PrimitiveLine.create` 本版本不可用（B4）

在 `beginCommandGroup` 内外、8 参数/6 参数/对象/层名/层对象/null-net 全变体：
- 宽度校验错误证明参数序为 `(layer, net, x1, y1, x2, y2, width, lock)`；
- 参数合法时内部抛 `Cannot read properties of undefined (reading 'primitiveId')`，无图元落盘；
- 每次探测后 `getAllPrimitiveId().length === 0` 复核，**工程零污染**；失败变体全部回滚。
- `pcb_PrimitivePolyline.create` 亦抛内部错误（`this.polygon.getSource is not a function`）。

58×66 板框候选参数已备好（中心原点，X±29 / Y±33，Board Outline Layer id=11，线宽 0.15），
等待：官方 SDK 补充该签名文档 / 客户端升级 / 人工在 GUI 画 4 条线（参数同上）。

## 5. 事故：检测到并行会话同时写本工程（B1 红线）

页 doc 的 ticket 序列出现**交错**：另一会话在 5295–5302 写入了 J9/J10 的页级导线
（UART_ESP_TX / GND / BTN_K1–K4 / KEY_NC）与 5342 的 5V_MAIN 网络名，
插入在本会话 5345/5348 之前。期间双方均无锁。

处置：本会话即刻停止写入并关闭；未回退、未覆盖他人记录。已在
`eda/workspace-register.json` 增加 `writer_lock` 协议——后续任何写工程的动作
必须先登记持锁者与时间窗。

## 6. 下一步（按优先级）

1. 与并行会话对齐 writer_lock；确认对方 J9.4=GND 等标注与模型网表一致后合并。
2. 请负责人在 GUI 打开工程执行一次“更新网表/ERC”，把导出网表文件交给 Agent 入库——
   这是当前唯一合规的“真实编辑器导出网表”取得方式；升级客户端后若
   SourceNetlist 实现了再自动化。
3. 页级连线按模型网表推进（电源链优先：J1→F1→SW5→D1→U4→3V3）；每批连线后
   用 GUI 导出网表做 pin 级一致性比对（`check_eda_netlist.py`，待网表可得后实现）。
4. B4 板框：等 API 修复或由人按 §4 参数手画；落盘后用 getAll/关闭重开验证。
